"""
Encryption utilities for omega-browser-agent.

AES encryption/decryption, RSA key generation, password hashing (bcrypt),
token generation, JWT support, certificate handling, and secure random
generation.
"""

import os
import time
import hmac
import hashlib
import secrets
import base64
import json
import logging
from typing import Any, Dict, Optional, Tuple, Union
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# AES Encryption / Decryption
# ---------------------------------------------------------------------------

class AESCipher:
    """AES-256-GCM encryption and decryption using the ``cryptography`` library."""

    KEY_LENGTH = 32   # 256 bits
    NONCE_LENGTH = 12  # 96 bits (recommended for GCM)
    TAG_LENGTH = 16    # 128 bits

    def __init__(self, key: Optional[bytes] = None):
        if key is None:
            key = os.urandom(self.KEY_LENGTH)
        if len(key) != self.KEY_LENGTH:
            raise ValueError(f"AES-256 key must be {self.KEY_LENGTH} bytes")
        self._key = key

    @property
    def key(self) -> bytes:
        return self._key

    def encrypt(self, plaintext: Union[str, bytes]) -> bytes:
        """Encrypt *plaintext* and return ``nonce || tag || ciphertext``."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        if isinstance(plaintext, str):
            plaintext = plaintext.encode("utf-8")
        nonce = os.urandom(self.NONCE_LENGTH)
        aesgcm = AESGCM(self._key)
        ct = aesgcm.encrypt(nonce, plaintext, None)  # includes tag
        return nonce + ct

    def decrypt(self, data: bytes) -> bytes:
        """Decrypt data produced by :meth:`encrypt`."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = data[: self.NONCE_LENGTH]
        ct = data[self.NONCE_LENGTH :]
        aesgcm = AESGCM(self._key)
        return aesgcm.decrypt(nonce, ct, None)

    def encrypt_to_base64(self, plaintext: Union[str, bytes]) -> str:
        return base64.b64encode(self.encrypt(plaintext)).decode("ascii")

    def decrypt_from_base64(self, encoded: str) -> bytes:
        return self.decrypt(base64.b64decode(encoded))


# ---------------------------------------------------------------------------
# RSA Key Generation & Encryption
# ---------------------------------------------------------------------------

class RSAKeyManager:
    """RSA key pair generation and hybrid encryption."""

    DEFAULT_KEY_SIZE = 4096

    def __init__(self, key_size: int = DEFAULT_KEY_SIZE):
        self._key_size = key_size
        self._private_key = None
        self._public_key = None

    def generate_keypair(self):
        """Generate a new RSA key pair."""
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.backends import default_backend
        self._private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=self._key_size,
            backend=default_backend(),
        )
        self._public_key = self._private_key.public_key()
        return self._private_key, self._public_key

    @property
    def private_key(self):
        if self._private_key is None:
            self.generate_keypair()
        return self._private_key

    @property
    def public_key(self):
        if self._public_key is None:
            self.generate_keypair()
        return self._public_key

    def export_private_key(self, password: Optional[bytes] = None) -> bytes:
        """Export private key in PEM format."""
        from cryptography.hazmat.primitives import serialization
        encryption = (
            serialization.BestAvailableEncryption(password)
            if password
            else serialization.NoEncryption()
        )
        return self.private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=encryption,
        )

    def export_public_key(self) -> bytes:
        """Export public key in PEM format."""
        from cryptography.hazmat.primitives import serialization
        return self.public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def encrypt(self, plaintext: Union[str, bytes]) -> bytes:
        """Encrypt with OAEP (small payloads only -- use hybrid for large data)."""
        from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
        from cryptography.hazmat.primitives import hashes
        if isinstance(plaintext, str):
            plaintext = plaintext.encode("utf-8")
        return self.public_key.encrypt(
            plaintext,
            asym_padding.OAEP(
                mgf=asym_padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )

    def decrypt(self, ciphertext: bytes) -> bytes:
        """Decrypt an OAEP-encrypted payload."""
        from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
        from cryptography.hazmat.primitives import hashes
        return self.private_key.decrypt(
            ciphertext,
            asym_padding.OAEP(
                mgf=asym_padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )

    def sign(self, data: Union[str, bytes]) -> bytes:
        """Sign data with PSS padding."""
        from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
        from cryptography.hazmat.primitives import hashes
        if isinstance(data, str):
            data = data.encode("utf-8")
        return self.private_key.sign(
            data,
            asym_padding.PSS(
                mgf=asym_padding.MGF1(hashes.SHA256()),
                salt_length=asym_padding.PSS.MAX_LENGTH,
            ),
            hashes.SHA256(),
        )

    def verify(self, data: Union[str, bytes], signature: bytes) -> bool:
        """Verify a PSS signature."""
        from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
        from cryptography.hazmat.primitives import hashes
        from cryptography.exceptions import InvalidSignature
        if isinstance(data, str):
            data = data.encode("utf-8")
        try:
            self.public_key.verify(
                signature,
                data,
                asym_padding.PSS(
                    mgf=asym_padding.MGF1(hashes.SHA256()),
                    salt_length=asym_padding.PSS.MAX_LENGTH,
                ),
                hashes.SHA256(),
            )
            return True
        except InvalidSignature:
            return False


# ---------------------------------------------------------------------------
# Password Hashing (bcrypt)
# ---------------------------------------------------------------------------

class PasswordHasher:
    """Hash and verify passwords with bcrypt (or a pure-Python fallback)."""

    def __init__(self, rounds: int = 12):
        self._rounds = rounds
        self._use_bcrypt = False
        try:
            import bcrypt  # noqa: F401
            self._use_bcrypt = True
        except ImportError:
            logger.warning("bcrypt not installed; falling back to hashlib-based hashing")

    def hash_password(self, password: str) -> str:
        """Hash *password* and return a portable hash string."""
        if self._use_bcrypt:
            import bcrypt
            salt = bcrypt.gensalt(rounds=self._rounds)
            return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")
        # Fallback: PBKDF2-HMAC-SHA256
        salt = os.urandom(32)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations=600_000)
        return f"pbkdf2:sha256:600000${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"

    def verify_password(self, password: str, hashed: str) -> bool:
        """Verify *password* against *hashed*."""
        if self._use_bcrypt:
            import bcrypt
            return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
        # Fallback PBKDF2
        try:
            parts = hashed.split("$")
            salt = base64.b64decode(parts[1])
            expected = base64.b64decode(parts[2])
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations=600_000)
            return hmac.compare_digest(dk, expected)
        except Exception:
            return False


# ---------------------------------------------------------------------------
# Token Generation
# ---------------------------------------------------------------------------

class TokenGenerator:
    """Generate cryptographically secure tokens."""

    @staticmethod
    def generate_token(length: int = 64) -> str:
        """Generate a URL-safe random token."""
        return secrets.token_urlsafe(length)

    @staticmethod
    def generate_hex_token(length: int = 32) -> str:
        """Generate a hex-encoded random token."""
        return secrets.token_hex(length)

    @staticmethod
    def generate_api_key(prefix: str = "omega", length: int = 32) -> str:
        """Generate an API key with a prefix."""
        return f"{prefix}_{secrets.token_urlsafe(length)}"

    @staticmethod
    def generate_otp(length: int = 6) -> str:
        """Generate a numeric OTP."""
        return "".join(secrets.choice("0123456789") for _ in range(length))

    @staticmethod
    def hash_token(token: str) -> str:
        """Produce a SHA-256 hash of a token (for storage)."""
        return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# JWT Support
# ---------------------------------------------------------------------------

@dataclass
class JWTConfig:
    """Configuration for JWT operations."""
    secret_key: str = ""
    algorithm: str = "HS256"
    issuer: str = "omega-browser-agent"
    audience: str = "omega-client"
    access_token_ttl: int = 900        # 15 min
    refresh_token_ttl: int = 86400 * 7  # 7 days


class JWTManager:
    """Create and verify JSON Web Tokens."""

    SUPPORTED_ALGORITHMS = {"HS256", "HS384", "HS512", "RS256", "RS384", "RS512"}

    def __init__(self, config: Optional[JWTConfig] = None):
        self._config = config or JWTConfig()
        if not self._config.secret_key:
            self._config.secret_key = secrets.token_hex(32)

    @property
    def config(self) -> JWTConfig:
        return self._config

    # -- High-level helpers ------------------------------------------------

    def create_access_token(self, payload: Dict[str, Any]) -> str:
        claims = {
            "iss": self._config.issuer,
            "aud": self._config.audience,
            "iat": int(time.time()),
            "exp": int(time.time()) + self._config.access_token_ttl,
            "type": "access",
        }
        claims.update(payload)
        return self._encode(claims)

    def create_refresh_token(self, payload: Dict[str, Any]) -> str:
        claims = {
            "iss": self._config.issuer,
            "aud": self._config.audience,
            "iat": int(time.time()),
            "exp": int(time.time()) + self._config.refresh_token_ttl,
            "type": "refresh",
        }
        claims.update(payload)
        return self._encode(claims)

    def verify_token(self, token: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Verify and decode a JWT.  Returns ``(valid, claims_or_None)``."""
        try:
            claims = self._decode(token)
            # Check expiry
            if claims.get("exp", 0) < time.time():
                return False, None
            # Check issuer
            if claims.get("iss") != self._config.issuer:
                return False, None
            return True, claims
        except Exception as exc:
            logger.debug("JWT verification failed: %s", exc)
            return False, None

    # -- Low-level encode / decode -----------------------------------------

    def _encode(self, claims: Dict[str, Any]) -> str:
        """Encode claims into a JWT string (HS256 default)."""
        header = {"alg": self._config.algorithm, "typ": "JWT"}
        segments = [
            self._b64url_encode(json.dumps(header, separators=(",", ":")).encode()),
            self._b64url_encode(json.dumps(claims, separators=(",", ":")).encode()),
        ]
        signing_input = f"{segments[0]}.{segments[1]}".encode("utf-8")
        if self._config.algorithm.startswith("HS"):
            sig = hmac.new(
                self._config.secret_key.encode("utf-8"),
                signing_input,
                hashlib.sha256 if self._config.algorithm == "HS256" else hashlib.sha384 if self._config.algorithm == "HS384" else hashlib.sha512,
            ).digest()
        else:
            raise ValueError(f"Unsupported algorithm for signing: {self._config.algorithm}")
        segments.append(self._b64url_encode(sig))
        return ".".join(segments)

    def _decode(self, token: str) -> Dict[str, Any]:
        """Decode and verify a JWT."""
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Invalid JWT format")
        header_b64, payload_b64, sig_b64 = parts
        header = json.loads(self._b64url_decode(header_b64))
        alg = header.get("alg", "HS256")
        if alg != self._config.algorithm:
            raise ValueError(f"Algorithm mismatch: {alg} != {self._config.algorithm}")
        # Verify signature
        signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
        if alg.startswith("HS"):
            expected = hmac.new(
                self._config.secret_key.encode("utf-8"),
                signing_input,
                hashlib.sha256 if alg == "HS256" else hashlib.sha384 if alg == "HS384" else hashlib.sha512,
            ).digest()
            actual = self._b64url_decode(sig_b64)
            if not hmac.compare_digest(expected, actual):
                raise ValueError("Invalid JWT signature")
        else:
            raise ValueError(f"Unsupported algorithm: {alg}")
        return json.loads(self._b64url_decode(payload_b64))

    # -- Base64url helpers -------------------------------------------------

    @staticmethod
    def _b64url_encode(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    @staticmethod
    def _b64url_decode(s: str) -> bytes:
        s += "=" * (-len(s) % 4)
        return base64.urlsafe_b64decode(s)


# ---------------------------------------------------------------------------
# Certificate Handling
# ---------------------------------------------------------------------------

class CertificateHandler:
    """Load, validate, and inspect TLS certificates."""

    @staticmethod
    def load_certificate(cert_path: str):
        """Load a PEM certificate from disk."""
        from cryptography import x509
        from cryptography.hazmat.backends import default_backend
        with open(cert_path, "rb") as f:
            return x509.load_pem_x509_certificate(f.read(), default_backend())

    @staticmethod
    def load_private_key(key_path: str, password: Optional[bytes] = None):
        """Load a PEM private key from disk."""
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.backends import default_backend
        with open(key_path, "rb") as f:
            return serialization.load_pem_private_key(f.read(), password=password, backend=default_backend())

    @staticmethod
    def get_certificate_info(cert) -> Dict[str, Any]:
        """Extract useful fields from an x509 certificate."""
        return {
            "subject": dict(attr._asdict() for attr in cert.subject),
            "issuer": dict(attr._asdict() for attr in cert.issuer),
            "not_valid_before": cert.not_valid_before.isoformat(),
            "not_valid_after": cert.not_valid_after.isoformat(),
            "serial_number": str(cert.serial_number),
            "fingerprint": cert.fingerprint(cert.signature_hash_algorithm).hex(),
        }

    @staticmethod
    def is_certificate_valid(cert) -> bool:
        """Check that the certificate is within its validity window."""
        from cryptography.hazmat.primitives import hashes
        now = cert.not_valid_before_utc if hasattr(cert, "not_valid_before_utc") else cert.not_valid_before
        after = cert.not_valid_after_utc if hasattr(cert, "not_valid_after_utc") else cert.not_valid_after
        import datetime
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        return now <= now_utc <= after

    @staticmethod
    def generate_self_signed_cert(common_name: str = "localhost", days_valid: int = 365):
        """Generate a self-signed certificate and key."""
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.backends import default_backend
        import datetime

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
        subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now)
            .not_valid_after(now + datetime.timedelta(days=days_valid))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(common_name)]), critical=False)
            .sign(key, hashes.SHA256(), default_backend())
        )
        cert_pem = cert.public_bytes(serialization.Encoding.PEM)
        key_pem = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        return cert_pem, key_pem


# ---------------------------------------------------------------------------
# Secure Random Generation
# ---------------------------------------------------------------------------

class SecureRandom:
    """Cryptographically secure random data generation."""

    @staticmethod
    def bytes(length: int = 32) -> bytes:
        return os.urandom(length)

    @staticmethod
    def string(length: int = 32, alphabet: str = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") -> str:
        return "".join(secrets.choice(alphabet) for _ in range(length))

    @staticmethod
    def integer(low: int = 0, high: int = 2**32 - 1) -> int:
        return secrets.randbelow(high - low + 1) + low

    @staticmethod
    def uuid() -> str:
        import uuid
        return str(uuid.uuid4())

    @staticmethod
    def shuffle(items: list) -> list:
        """Return a new shuffled list using a CSPRNG."""
        items = list(items)
        for i in range(len(items) - 1, 0, -1):
            j = secrets.randbelow(i + 1)
            items[i], items[j] = items[j], items[i]
        return items


# ---------------------------------------------------------------------------
# Key Derivation
# ---------------------------------------------------------------------------

class KeyDerivation:
    """Derive keys from passwords or other key material."""

    @staticmethod
    def pbkdf2(password: str, salt: Optional[bytes] = None, iterations: int = 600_000,
               dk_length: int = 32, hash_name: str = "sha256") -> Tuple[bytes, bytes]:
        """Derive a key with PBKDF2.  Returns ``(derived_key, salt)``."""
        if salt is None:
            salt = os.urandom(32)
        dk = hashlib.pbkdf2_hmac(hash_name, password.encode("utf-8"), salt, iterations, dklen=dk_length)
        return dk, salt

    @staticmethod
    def hkdf_extract_expand(ikm: bytes, salt: bytes, info: bytes, length: int = 32) -> bytes:
        """HKDF (RFC 5869) using SHA-256."""
        import hmac as _hmac
        prk = _hmac.new(salt, ikm, hashlib.sha256).digest()
        okm = b""
        prev = b""
        counter = 1
        while len(okm) < length:
            prev = _hmac.new(prk, prev + info + bytes([counter]), hashlib.sha256).digest()
            okm += prev
            counter += 1
        return okm[:length]
