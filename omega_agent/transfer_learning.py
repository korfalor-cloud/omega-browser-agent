"""
Transfer Learning Module for Omega Browser Agent.

Provides domain similarity calculation, feature extraction,
knowledge distillation, fine-tuning support, cross-domain
adaptation, and model compression for reusing learned knowledge
across different browser automation tasks.
"""

import hashlib
import json
import logging
import math
import os
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums and Data Structures
# ---------------------------------------------------------------------------

class DomainType(Enum):
    """Types of source/target domains for transfer."""
    WEB_NAVIGATION = auto()
    FORM_FILLING = auto()
    DATA_EXTRACTION = auto()
    E_COMMERCE = auto()
    SOCIAL_MEDIA = auto()
    SEARCH = auto()
    CONTENT_CREATION = auto()
    GENERAL = auto()


class SimilarityMethod(Enum):
    """Methods for calculating domain similarity."""
    COSINE = auto()
    EUCLIDEAN = auto()
    MMD = auto()  # Maximum Mean Discrepancy
    CORAL = auto()  # CORrelation ALignment
    STATISTICAL = auto()


class AdaptationMethod(Enum):
    """Methods for cross-domain adaptation."""
    FEATURE_ALIGNMENT = auto()
    DISTRIBUTION_MATCHING = auto()
    ADVERSARIAL = auto()
    FINE_TUNING = auto()
    FREEZE_LAYERS = auto()


@dataclass
class DomainProfile:
    """Statistical profile of a domain's feature distribution."""
    domain_id: str
    domain_type: DomainType
    feature_dim: int
    mean: np.ndarray = field(default_factory=lambda: np.array([]))
    variance: np.ndarray = field(default_factory=lambda: np.array([]))
    covariance: np.ndarray = field(default_factory=lambda: np.array([]))
    sample_count: int = 0
    feature_names: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


@dataclass
class TransferTask:
    """Describes a transfer learning task."""
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    source_domain: str = ""
    target_domain: str = ""
    adaptation_method: AdaptationMethod = AdaptationMethod.FINE_TUNING
    similarity_score: float = 0.0
    transferred_layers: List[str] = field(default_factory=list)
    frozen_layers: List[str] = field(default_factory=list)
    fine_tuned_layers: List[str] = field(default_factory=list)
    performance_before: float = 0.0
    performance_after: float = 0.0
    training_time: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DistillationConfig:
    """Configuration for knowledge distillation."""
    temperature: float = 3.0
    alpha: float = 0.5  # Weight for soft vs hard loss
    student_lr: float = 0.001
    epochs: int = 50
    batch_size: int = 32
    soft_loss_weight: float = 0.7
    hard_loss_weight: float = 0.3


# ---------------------------------------------------------------------------
# Feature Extractor
# ---------------------------------------------------------------------------

class FeatureExtractor:
    """Extracts and transforms features from raw data for transfer learning."""

    def __init__(self, input_dim: int, output_dim: int, hidden_dim: int = 128):
        self.input_dim = input_dim
        self.output_dim = output_dim
        self.hidden_dim = hidden_dim
        self._fitted = False
        self._pca_components: Optional[np.ndarray] = None
        self._mean: Optional[np.ndarray] = None
        self._std: Optional[np.ndarray] = None

    def fit(self, data: np.ndarray) -> "FeatureExtractor":
        """Fit the extractor to training data (computes normalization stats and PCA)."""
        if data.ndim == 1:
            data = data.reshape(1, -1)

        self._mean = np.mean(data, axis=0)
        self._std = np.std(data, axis=0) + 1e-8
        normalized = (data - self._mean) / self._std

        # PCA via SVD
        centered = normalized - np.mean(normalized, axis=0)
        cov = np.cov(centered, rowvar=False)
        eigenvalues, eigenvectors = np.linalg.eigh(cov)
        # Sort descending
        idx = np.argsort(eigenvalues)[::-1]
        self._pca_components = eigenvectors[:, idx[:self.output_dim]].T
        self._fitted = True
        return self

    def transform(self, data: np.ndarray) -> np.ndarray:
        """Transform data using fitted normalization and PCA."""
        if not self._fitted:
            raise RuntimeError("FeatureExtractor must be fitted before transform")
        if data.ndim == 1:
            data = data.reshape(1, -1)
        normalized = (data - self._mean) / self._std
        return normalized @ self._pca_components.T

    def fit_transform(self, data: np.ndarray) -> np.ndarray:
        return self.fit(data).transform(data)

    def get_feature_importance(self) -> np.ndarray:
        """Return feature importance based on PCA component magnitudes."""
        if self._pca_components is None:
            return np.array([])
        return np.abs(self._pca_components).sum(axis=0)

    def compress(self, data: np.ndarray, keep_ratio: float = 0.5) -> np.ndarray:
        """Compress features by zeroing out least important dimensions."""
        transformed = self.transform(data)
        importance = self.get_feature_importance()
        if len(importance) == 0:
            return transformed
        threshold = np.percentile(importance, (1 - keep_ratio) * 100)
        mask = (importance >= threshold).astype(np.float32)
        return transformed * mask[:transformed.shape[1]]


class AutoFeatureExtractor:
    """Learns feature representations via a shallow autoencoder."""

    def __init__(self, input_dim: int, latent_dim: int = 32, lr: float = 0.001):
        self.input_dim = input_dim
        self.latent_dim = latent_dim

        scale_enc = np.sqrt(2.0 / input_dim)
        self.enc_w1 = np.random.randn(input_dim, 128).astype(np.float32) * scale_enc
        self.enc_b1 = np.zeros(128, dtype=np.float32)
        self.enc_w2 = np.random.randn(128, latent_dim).astype(np.float32) * np.sqrt(2.0 / 128)
        self.enc_b2 = np.zeros(latent_dim, dtype=np.float32)

        self.dec_w1 = np.random.randn(latent_dim, 128).astype(np.float32) * np.sqrt(2.0 / latent_dim)
        self.dec_b1 = np.zeros(128, dtype=np.float32)
        self.dec_w2 = np.random.randn(128, input_dim).astype(np.float32) * np.sqrt(2.0 / 128)
        self.dec_b2 = np.zeros(input_dim, dtype=np.float32)

        self.lr = lr

    def encode(self, x: np.ndarray) -> np.ndarray:
        h1 = np.maximum(0, x @ self.enc_w1 + self.enc_b1)
        return h1 @ self.enc_w2 + self.enc_b2

    def decode(self, z: np.ndarray) -> np.ndarray:
        h1 = np.maximum(0, z @ self.dec_w1 + self.dec_b1)
        return h1 @ self.dec_w2 + self.dec_b2

    def forward(self, x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        z = self.encode(x)
        x_hat = self.decode(z)
        return z, x_hat

    def train_step(self, x: np.ndarray) -> float:
        """Single training step, returns reconstruction loss."""
        batch_size = x.shape[0]

        # Forward
        h1_enc = np.maximum(0, x @ self.enc_w1 + self.enc_b1)
        z = h1_enc @ self.enc_w2 + self.enc_b2
        h1_dec = np.maximum(0, z @ self.dec_w1 + self.dec_b1)
        x_hat = h1_dec @ self.dec_w2 + self.dec_b2

        # Loss
        loss = np.mean((x - x_hat) ** 2)

        # Backward
        d_x_hat = 2.0 * (x_hat - x) / batch_size

        # Decoder backward
        d_dec_w2 = h1_dec.T @ d_x_hat
        d_dec_b2 = np.sum(d_x_hat, axis=0)
        d_h1_dec = d_x_hat @ self.dec_w2.T * (h1_dec > 0)

        d_dec_w1 = z.T @ d_h1_dec
        d_dec_b1 = np.sum(d_h1_dec, axis=0)
        d_z = d_h1_dec @ self.dec_w1.T

        # Encoder backward
        d_enc_w2 = h1_enc.T @ d_z
        d_enc_b2 = np.sum(d_z, axis=0)
        d_h1_enc = d_z @ self.enc_w2.T * (h1_enc > 0)

        d_enc_w1 = x.T @ d_h1_enc
        d_enc_b1 = np.sum(d_h1_enc, axis=0)

        # Update
        self.enc_w1 -= self.lr * d_enc_w1
        self.enc_b1 -= self.lr * d_enc_b1
        self.enc_w2 -= self.lr * d_enc_w2
        self.enc_b2 -= self.lr * d_enc_b2
        self.dec_w1 -= self.lr * d_dec_w1
        self.dec_b1 -= self.lr * d_dec_b1
        self.dec_w2 -= self.lr * d_dec_w2
        self.dec_b2 -= self.lr * d_dec_b2

        return float(loss)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        data = {
            "enc_w1": self.enc_w1.tolist(), "enc_b1": self.enc_b1.tolist(),
            "enc_w2": self.enc_w2.tolist(), "enc_b2": self.enc_b2.tolist(),
            "dec_w1": self.dec_w1.tolist(), "dec_b1": self.dec_b1.tolist(),
            "dec_w2": self.dec_w2.tolist(), "dec_b2": self.dec_b2.tolist(),
            "input_dim": self.input_dim, "latent_dim": self.latent_dim,
        }
        with open(path, "w") as f:
            json.dump(data, f)

    def load(self, path: str) -> None:
        with open(path, "r") as f:
            data = json.load(f)
        for key in ["enc_w1", "enc_b1", "enc_w2", "enc_b2",
                     "dec_w1", "dec_b1", "dec_w2", "dec_b2"]:
            setattr(self, key, np.array(data[key], dtype=np.float32))


# ---------------------------------------------------------------------------
# Domain Similarity Calculator
# ---------------------------------------------------------------------------

class DomainSimilarityCalculator:
    """Computes similarity between source and target domains."""

    def calculate(
        self,
        source_profile: DomainProfile,
        target_profile: DomainProfile,
        source_samples: Optional[np.ndarray] = None,
        target_samples: Optional[np.ndarray] = None,
        method: SimilarityMethod = SimilarityMethod.COSINE,
    ) -> float:
        """Calculate similarity score between two domains (0 = different, 1 = identical)."""
        if method == SimilarityMethod.COSINE:
            return self._cosine_similarity(source_profile, target_profile)
        if method == SimilarityMethod.EUCLIDEAN:
            return self._euclidean_similarity(source_profile, target_profile)
        if method == SimilarityMethod.MMD:
            if source_samples is not None and target_samples is not None:
                return self._mmd_similarity(source_samples, target_samples)
            return self._cosine_similarity(source_profile, target_profile)
        if method == SimilarityMethod.CORAL:
            return self._coral_similarity(source_profile, target_profile)
        if method == SimilarityMethod.STATISTICAL:
            return self._statistical_similarity(source_profile, target_profile)
        return self._cosine_similarity(source_profile, target_profile)

    def _cosine_similarity(self, src: DomainProfile, tgt: DomainProfile) -> float:
        if src.mean.size == 0 or tgt.mean.size == 0:
            return 0.0
        min_dim = min(len(src.mean), len(tgt.mean))
        s, t = src.mean[:min_dim], tgt.mean[:min_dim]
        dot = np.dot(s, t)
        norm = np.linalg.norm(s) * np.linalg.norm(t)
        if norm < 1e-10:
            return 0.0
        return float((dot / norm + 1.0) / 2.0)  # Map [-1,1] to [0,1]

    def _euclidean_similarity(self, src: DomainProfile, tgt: DomainProfile) -> float:
        if src.mean.size == 0 or tgt.mean.size == 0:
            return 0.0
        min_dim = min(len(src.mean), len(tgt.mean))
        dist = np.linalg.norm(src.mean[:min_dim] - tgt.mean[:min_dim])
        return float(1.0 / (1.0 + dist))

    def _mmd_similarity(self, source: np.ndarray, target: np.ndarray, gamma: float = 1.0) -> float:
        """Maximum Mean Discrepancy with RBF kernel."""
        def rbf_kernel(x: np.ndarray, y: np.ndarray) -> np.ndarray:
            xx = np.sum(x ** 2, axis=1, keepdims=True)
            yy = np.sum(y ** 2, axis=1, keepdims=True)
            dist = xx - 2 * x @ y.T + yy.T
            return np.exp(-gamma * dist)

        k_ss = rbf_kernel(source, source)
        k_tt = rbf_kernel(target, target)
        k_st = rbf_kernel(source, target)

        mmd = np.mean(k_ss) + np.mean(k_tt) - 2 * np.mean(k_st)
        return float(1.0 / (1.0 + max(0, mmd)))

    def _coral_similarity(self, src: DomainProfile, tgt: DomainProfile) -> float:
        """CORAL: compare covariance matrices."""
        if src.covariance.size == 0 or tgt.covariance.size == 0:
            return self._cosine_similarity(src, tgt)
        min_dim = min(src.covariance.shape[0], tgt.covariance.shape[0])
        c_src = src.covariance[:min_dim, :min_dim]
        c_tgt = tgt.covariance[:min_dim, :min_dim]
        diff = c_src - c_tgt
        frobenius = np.sqrt(np.sum(diff ** 2))
        return float(1.0 / (1.0 + frobenius))

    def _statistical_similarity(self, src: DomainProfile, tgt: DomainProfile) -> float:
        """Combine mean, variance, and covariance similarities."""
        cos_sim = self._cosine_similarity(src, tgt)

        var_sim = 0.0
        if src.variance.size > 0 and tgt.variance.size > 0:
            min_dim = min(len(src.variance), len(tgt.variance))
            var_diff = np.abs(src.variance[:min_dim] - tgt.variance[:min_dim])
            var_sim = float(1.0 / (1.0 + np.mean(var_diff)))

        cov_sim = self._coral_similarity(src, tgt)

        return 0.4 * cos_sim + 0.3 * var_sim + 0.3 * cov_sim


# ---------------------------------------------------------------------------
# Domain Profiler
# ---------------------------------------------------------------------------

class DomainProfiler:
    """Builds and manages domain profiles from data samples."""

    def __init__(self):
        self._profiles: Dict[str, DomainProfile] = {}

    def create_profile(
        self,
        domain_id: str,
        samples: np.ndarray,
        domain_type: DomainType = DomainType.GENERAL,
        feature_names: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> DomainProfile:
        """Create a domain profile from data samples."""
        if samples.ndim == 1:
            samples = samples.reshape(1, -1)

        n_samples, n_features = samples.shape
        mean = np.mean(samples, axis=0)
        variance = np.var(samples, axis=0)
        covariance = np.cov(samples, rowvar=False) if n_samples > 1 else np.eye(n_features)

        profile = DomainProfile(
            domain_id=domain_id,
            domain_type=domain_type,
            feature_dim=n_features,
            mean=mean,
            variance=variance,
            covariance=covariance,
            sample_count=n_samples,
            feature_names=feature_names or [f"feature_{i}" for i in range(n_features)],
            metadata=metadata or {},
        )
        self._profiles[domain_id] = profile
        logger.info("Created domain profile '%s' with %d samples, %d features",
                     domain_id, n_samples, n_features)
        return profile

    def update_profile(self, domain_id: str, new_samples: np.ndarray) -> Optional[DomainProfile]:
        """Update an existing profile with new samples (online update)."""
        profile = self._profiles.get(domain_id)
        if profile is None:
            return None

        if new_samples.ndim == 1:
            new_samples = new_samples.reshape(1, -1)

        n_old = profile.sample_count
        n_new = new_samples.shape[0]
        n_total = n_old + n_new

        # Update mean incrementally
        old_mean = profile.mean
        new_mean = np.mean(new_samples, axis=0)
        profile.mean = (n_old * old_mean + n_new * new_mean) / n_total

        # Update variance (Welford-like)
        old_var = profile.variance
        new_var = np.var(new_samples, axis=0)
        delta = new_mean - old_mean
        profile.variance = (
            (n_old * old_var + n_new * new_var) +
            n_old * n_new * delta ** 2 / n_total
        ) / n_total

        profile.sample_count = n_total
        logger.info("Updated profile '%s': now %d samples", domain_id, n_total)
        return profile

    def get_profile(self, domain_id: str) -> Optional[DomainProfile]:
        return self._profiles.get(domain_id)

    def list_profiles(self) -> List[str]:
        return list(self._profiles.keys())

    def save_profiles(self, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)
        for domain_id, profile in self._profiles.items():
            path = os.path.join(directory, f"{domain_id}.npz")
            np.savez(
                path,
                mean=profile.mean,
                variance=profile.variance,
                covariance=profile.covariance,
            )
            meta_path = os.path.join(directory, f"{domain_id}.json")
            with open(meta_path, "w") as f:
                json.dump({
                    "domain_id": profile.domain_id,
                    "domain_type": profile.domain_type.name,
                    "feature_dim": profile.feature_dim,
                    "sample_count": profile.sample_count,
                    "feature_names": profile.feature_names,
                    "metadata": profile.metadata,
                }, f)

    def load_profiles(self, directory: str) -> None:
        for filename in os.listdir(directory):
            if filename.endswith(".json"):
                meta_path = os.path.join(directory, filename)
                with open(meta_path, "r") as f:
                    meta = json.load(f)
                npz_path = os.path.join(directory, filename.replace(".json", ".npz"))
                if os.path.exists(npz_path):
                    data = np.load(npz_path)
                    profile = DomainProfile(
                        domain_id=meta["domain_id"],
                        domain_type=DomainType[meta["domain_type"]],
                        feature_dim=meta["feature_dim"],
                        mean=data["mean"],
                        variance=data["variance"],
                        covariance=data["covariance"],
                        sample_count=meta["sample_count"],
                        feature_names=meta.get("feature_names", []),
                        metadata=meta.get("metadata", {}),
                    )
                    self._profiles[profile.domain_id] = profile


# ---------------------------------------------------------------------------
# Knowledge Distiller
# ---------------------------------------------------------------------------

class KnowledgeDistiller:
    """Transfers knowledge from a larger teacher model to a smaller student model."""

    def __init__(self, config: Optional[DistillationConfig] = None):
        self.config = config or DistillationConfig()

    def soft_targets(self, teacher_logits: np.ndarray) -> np.ndarray:
        """Compute soft probability distribution from teacher logits using temperature scaling."""
        t = self.config.temperature
        scaled = teacher_logits / t
        # Numerically stable softmax
        shifted = scaled - np.max(scaled, axis=-1, keepdims=True)
        exp_vals = np.exp(shifted)
        return exp_vals / np.sum(exp_vals, axis=-1, keepdims=True)

    def soft_loss(self, student_logits: np.ndarray, teacher_logits: np.ndarray) -> Tuple[float, np.ndarray]:
        """Cross-entropy between soft teacher targets and student predictions."""
        t = self.config.temperature
        teacher_soft = self.soft_targets(teacher_logits)
        student_scaled = student_logits / t
        student_shifted = student_scaled - np.max(student_scaled, axis=-1, keepdims=True)
        student_exp = np.exp(student_shifted)
        student_soft = student_exp / np.sum(student_exp, axis=-1, keepdims=True)

        loss = -np.mean(np.sum(teacher_soft * np.log(student_soft + 1e-8), axis=-1))
        grad = (student_soft - teacher_soft) / (t * t * student_logits.shape[0])
        return float(loss), grad

    def hard_loss(self, predictions: np.ndarray, targets: np.ndarray) -> Tuple[float, np.ndarray]:
        """Standard cross-entropy loss against ground truth labels."""
        if targets.ndim == 1:
            one_hot = np.zeros_like(predictions)
            one_hot[np.arange(len(targets)), targets] = 1.0
            targets = one_hot

        shifted = predictions - np.max(predictions, axis=-1, keepdims=True)
        exp_vals = np.exp(shifted)
        probs = exp_vals / np.sum(exp_vals, axis=-1, keepdims=True)

        loss = -np.mean(np.sum(targets * np.log(probs + 1e-8), axis=-1))
        grad = (probs - targets) / predictions.shape[0]
        return float(loss), grad

    def combined_loss(
        self,
        student_logits: np.ndarray,
        teacher_logits: np.ndarray,
        true_labels: np.ndarray,
    ) -> Tuple[float, np.ndarray]:
        """Combined distillation loss: weighted sum of soft and hard losses."""
        soft_l, soft_grad = self.soft_loss(student_logits, teacher_logits)
        hard_l, hard_grad = self.hard_loss(student_logits, true_labels)

        alpha = self.config.alpha
        total_loss = alpha * soft_l * self.config.soft_loss_weight + (1 - alpha) * hard_l * self.config.hard_loss_weight
        total_grad = alpha * soft_grad * self.config.soft_loss_weight + (1 - alpha) * hard_grad * self.config.hard_loss_weight
        return total_loss, total_grad

    def distill_features(
        self,
        teacher_features: np.ndarray,
        student_features: np.ndarray,
    ) -> Tuple[float, np.ndarray]:
        """Feature-based distillation: match intermediate representations."""
        # Linear projection if dimensions differ
        if teacher_features.shape[-1] != student_features.shape[-1]:
            # Use simple linear alignment
            min_dim = min(teacher_features.shape[-1], student_features.shape[-1])
            teacher_features = teacher_features[..., :min_dim]
            student_features = student_features[..., :min_dim]

        diff = student_features - teacher_features
        loss = np.mean(diff ** 2)
        grad = 2.0 * diff / diff.size
        return float(loss), grad


# ---------------------------------------------------------------------------
# Model Compressor
# ---------------------------------------------------------------------------

class ModelCompressor:
    """Compresses models via pruning, quantization, and low-rank approximation."""

    def prune_weights(self, weights: np.ndarray, sparsity: float = 0.5) -> Tuple[np.ndarray, np.ndarray]:
        """Magnitude-based weight pruning. Returns (pruned_weights, mask)."""
        flat = np.abs(weights).flatten()
        threshold = np.percentile(flat, sparsity * 100)
        mask = (np.abs(weights) >= threshold).astype(np.float32)
        return weights * mask, mask

    def quantize_weights(self, weights: np.ndarray, bits: int = 8) -> Tuple[np.ndarray, float, float]:
        """Uniform quantization to specified bit width."""
        w_min, w_max = weights.min(), weights.max()
        if w_max - w_min < 1e-10:
            return weights, w_min, w_max

        levels = 2 ** bits
        scale = (w_max - w_min) / (levels - 1)
        quantized = np.round((weights - w_min) / scale) * scale + w_min
        return quantized.astype(np.float32), float(w_min), float(scale)

    def dequantize_weights(self, quantized: np.ndarray, w_min: float, scale: float) -> np.ndarray:
        """Restore original scale from quantized weights."""
        return quantized

    def low_rank_approximation(self, weights: np.ndarray, rank: int) -> Tuple[np.ndarray, np.ndarray]:
        """SVD-based low-rank approximation. Returns (U, V) such that W approx U @ V."""
        if weights.ndim != 2:
            raise ValueError("Low-rank approximation requires 2D weight matrix")
        U, S, Vt = np.linalg.svd(weights, full_matrices=False)
        U_r = U[:, :rank] * np.sqrt(S[:rank])
        V_r = np.sqrt(S[:rank]).reshape(-1, 1) * Vt[:rank, :]
        return U_r.astype(np.float32), V_r.astype(np.float32)

    def compress_model_weights(
        self,
        weights_list: List[np.ndarray],
        prune_sparsity: float = 0.5,
        quantize_bits: int = 8,
        low_rank_ratio: float = 0.5,
    ) -> List[Dict[str, Any]]:
        """Apply all compression techniques to a list of weight matrices."""
        compressed = []
        for weights in weights_list:
            entry: Dict[str, Any] = {"original_shape": weights.shape}

            # Prune
            pruned, mask = self.prune_weights(weights, prune_sparsity)
            entry["pruning_mask"] = mask

            # Quantize
            quantized, q_min, q_scale = self.quantize_weights(pruned, quantize_bits)
            entry["quantized"] = quantized
            entry["quant_min"] = q_min
            entry["quant_scale"] = q_scale

            # Low-rank (only for 2D matrices with sufficient size)
            if weights.ndim == 2 and min(weights.shape) > 10:
                rank = max(1, int(min(weights.shape) * low_rank_ratio))
                U, V = self.low_rank_approximation(pruned, rank)
                entry["low_rank_U"] = U
                entry["low_rank_V"] = V
                entry["rank"] = rank

            compressed.append(entry)
        return compressed

    def compute_compression_ratio(self, original_size: int, compressed_entries: List[Dict[str, Any]]) -> float:
        """Estimate the compression ratio achieved."""
        compressed_size = 0
        for entry in compressed_entries:
            if "low_rank_U" in entry and "low_rank_V" in entry:
                compressed_size += entry["low_rank_U"].size + entry["low_rank_V"].size
            elif "quantized" in entry:
                compressed_size += entry["quantized"].size
        if compressed_size == 0:
            return 1.0
        return original_size / compressed_size


# ---------------------------------------------------------------------------
# Cross-Domain Adapter
# ---------------------------------------------------------------------------

class CrossDomainAdapter:
    """Adapts a model trained on one domain to work in another."""

    def __init__(
        self,
        similarity_calc: Optional[DomainSimilarityCalculator] = None,
        feature_extractor: Optional[FeatureExtractor] = None,
    ):
        self.similarity_calc = similarity_calc or DomainSimilarityCalculator()
        self.feature_extractor = feature_extractor
        self._alignment_matrix: Optional[np.ndarray] = None
        self._source_mean: Optional[np.ndarray] = None
        self._target_mean: Optional[np.ndarray] = None

    def fit_alignment(
        self,
        source_features: np.ndarray,
        target_features: np.ndarray,
        method: AdaptationMethod = AdaptationMethod.FEATURE_ALIGNMENT,
    ) -> None:
        """Learn alignment between source and target feature spaces."""
        self._source_mean = np.mean(source_features, axis=0)
        self._target_mean = np.mean(target_features, axis=0)

        if method == AdaptationMethod.FEATURE_ALIGNMENT:
            self._fit_linear_alignment(source_features, target_features)
        elif method == AdaptationMethod.DISTRIBUTION_MATCHING:
            self._fit_distribution_matching(source_features, target_features)
        else:
            self._fit_linear_alignment(source_features, target_features)

    def _fit_linear_alignment(self, source: np.ndarray, target: np.ndarray) -> None:
        """Learn a linear transformation to align source features to target space."""
        # Center the data
        s_centered = source - self._source_mean
        t_centered = target - self._target_mean

        # Solve for transformation: target = source @ A
        # A = (source^T source)^{-1} source^T target
        s_cov = s_centered.T @ s_centered
        s_cov += np.eye(s_cov.shape[0]) * 1e-6  # Regularization
        self._alignment_matrix = np.linalg.solve(s_cov, s_centered.T @ t_centered)

    def _fit_distribution_matching(self, source: np.ndarray, target: np.ndarray) -> None:
        """Match distributions via whitening and re-coloring."""
        s_centered = source - self._source_mean
        t_centered = target - self._target_mean

        # Source whitening
        s_cov = np.cov(s_centered, rowvar=False) + np.eye(s_centered.shape[1]) * 1e-6
        s_eigvals, s_eigvecs = np.linalg.eigh(s_cov)
        s_whiten = s_eigvecs @ np.diag(1.0 / np.sqrt(s_eigvals + 1e-10)) @ s_eigvecs.T

        # Target coloring
        t_cov = np.cov(t_centered, rowvar=False) + np.eye(t_centered.shape[1]) * 1e-6
        t_eigvals, t_eigvecs = np.linalg.eigh(t_cov)
        t_color = t_eigvecs @ np.diag(np.sqrt(t_eigvals + 1e-10)) @ t_eigvecs.T

        self._alignment_matrix = s_whiten @ t_color

    def adapt_features(self, source_features: np.ndarray) -> np.ndarray:
        """Apply learned alignment to source domain features."""
        if self._alignment_matrix is None:
            return source_features
        centered = source_features - self._source_mean
        adapted = centered @ self._alignment_matrix + self._target_mean
        return adapted

    def adapt_and_predict(
        self,
        source_features: np.ndarray,
        source_model_predict: Callable[[np.ndarray], np.ndarray],
    ) -> np.ndarray:
        """Adapt source features then run through source model."""
        adapted = self.adapt_features(source_features)
        return source_model_predict(adapted)

    def evaluate_adaptation(
        self,
        source_profile: DomainProfile,
        target_profile: DomainProfile,
        source_samples: np.ndarray,
        target_samples: np.ndarray,
    ) -> Dict[str, float]:
        """Evaluate quality of domain adaptation."""
        adapted = self.adapt_features(source_samples)

        # Compute similarity before and after adaptation
        adapted_mean = np.mean(adapted, axis=0)
        min_dim = min(len(adapted_mean), len(target_profile.mean))

        before_sim = float(np.dot(
            source_profile.mean[:min_dim], target_profile.mean[:min_dim]
        ) / (np.linalg.norm(source_profile.mean[:min_dim]) * np.linalg.norm(target_profile.mean[:min_dim]) + 1e-10))

        after_sim = float(np.dot(
            adapted_mean[:min_dim], target_profile.mean[:min_dim]
        ) / (np.linalg.norm(adapted_mean[:min_dim]) * np.linalg.norm(target_profile.mean[:min_dim]) + 1e-10))

        return {
            "similarity_before": before_sim,
            "similarity_after": after_sim,
            "improvement": after_sim - before_sim,
        }


# ---------------------------------------------------------------------------
# Transfer Learning Manager
# ---------------------------------------------------------------------------

class TransferLearningManager:
    """
    High-level manager that orchestrates transfer learning workflows:
    profiling domains, computing similarities, selecting adaptation strategies,
    and executing transfers.
    """

    def __init__(
        self,
        similarity_method: SimilarityMethod = SimilarityMethod.STATISTICAL,
        default_adaptation: AdaptationMethod = AdaptationMethod.FEATURE_ALIGNMENT,
    ):
        self.profiler = DomainProfiler()
        self.similarity_calc = DomainSimilarityCalculator()
        self.distiller = KnowledgeDistiller()
        self.compressor = ModelCompressor()
        self.similarity_method = similarity_method
        self.default_adaptation = default_adaptation
        self._adapters: Dict[str, CrossDomainAdapter] = {}
        self._transfer_history: List[TransferTask] = []
        self._feature_extractors: Dict[str, FeatureExtractor] = {}

    def register_domain(
        self,
        domain_id: str,
        samples: np.ndarray,
        domain_type: DomainType = DomainType.GENERAL,
        feature_names: Optional[List[str]] = None,
    ) -> DomainProfile:
        """Register a new domain with data samples."""
        return self.profiler.create_profile(
            domain_id, samples, domain_type, feature_names
        )

    def compute_similarity(
        self,
        source_id: str,
        target_id: str,
        source_samples: Optional[np.ndarray] = None,
        target_samples: Optional[np.ndarray] = None,
    ) -> float:
        """Compute similarity between two registered domains."""
        src = self.profiler.get_profile(source_id)
        tgt = self.profiler.get_profile(target_id)
        if src is None or tgt is None:
            raise ValueError(f"Domain not found: {source_id if src is None else target_id}")
        return self.similarity_calc.calculate(
            src, tgt, source_samples, target_samples, self.similarity_method
        )

    def recommend_transfer(
        self,
        source_id: str,
        target_id: str,
        source_samples: Optional[np.ndarray] = None,
        target_samples: Optional[np.ndarray] = None,
    ) -> TransferTask:
        """Recommend a transfer learning strategy based on domain similarity."""
        similarity = self.compute_similarity(source_id, target_id, source_samples, target_samples)

        if similarity > 0.8:
            method = AdaptationMethod.FINE_TUNING
        elif similarity > 0.6:
            method = AdaptationMethod.FEATURE_ALIGNMENT
        elif similarity > 0.4:
            method = AdaptationMethod.DISTRIBUTION_MATCHING
        else:
            method = AdaptationMethod.ADVERSARIAL

        task = TransferTask(
            source_domain=source_id,
            target_domain=target_id,
            adaptation_method=method,
            similarity_score=similarity,
        )

        logger.info(
            "Transfer recommendation: %s -> %s (similarity=%.3f, method=%s)",
            source_id, target_id, similarity, method.name,
        )
        return task

    def execute_transfer(
        self,
        task: TransferTask,
        source_samples: np.ndarray,
        target_samples: np.ndarray,
    ) -> TransferTask:
        """Execute a transfer learning task."""
        start_time = time.time()

        adapter = CrossDomainAdapter(self.similarity_calc)
        adapter.fit_alignment(source_samples, target_samples, task.adaptation_method)
        self._adapters[task.task_id] = adapter

        # Evaluate
        src_profile = self.profiler.get_profile(task.source_domain)
        tgt_profile = self.profiler.get_profile(task.target_domain)
        if src_profile and tgt_profile:
            eval_result = adapter.evaluate_adaptation(
                src_profile, tgt_profile, source_samples, target_samples
            )
            task.performance_before = eval_result["similarity_before"]
            task.performance_after = eval_result["similarity_after"]

        task.training_time = time.time() - start_time
        self._transfer_history.append(task)

        logger.info(
            "Transfer %s completed in %.2fs (improvement: %.3f -> %.3f)",
            task.task_id, task.training_time,
            task.performance_before, task.performance_after,
        )
        return task

    def get_adapter(self, task_id: str) -> Optional[CrossDomainAdapter]:
        return self._adapters.get(task_id)

    def create_feature_extractor(
        self,
        name: str,
        input_dim: int,
        output_dim: int,
        data: Optional[np.ndarray] = None,
    ) -> FeatureExtractor:
        """Create and optionally fit a feature extractor."""
        extractor = FeatureExtractor(input_dim, output_dim)
        if data is not None:
            extractor.fit(data)
        self._feature_extractors[name] = extractor
        return extractor

    def get_feature_extractor(self, name: str) -> Optional[FeatureExtractor]:
        return self._feature_extractors.get(name)

    def compress_model(
        self,
        weights: List[np.ndarray],
        prune_sparsity: float = 0.5,
        quantize_bits: int = 8,
    ) -> Tuple[List[Dict[str, Any]], float]:
        """Compress model weights and return compressed data with ratio."""
        compressed = self.compressor.compress_model_weights(
            weights, prune_sparsity, quantize_bits
        )
        original_size = sum(w.size for w in weights)
        ratio = self.compressor.compute_compression_ratio(original_size, compressed)
        return compressed, ratio

    def get_transfer_history(self) -> List[Dict[str, Any]]:
        """Return history of all transfer tasks."""
        return [
            {
                "task_id": t.task_id,
                "source": t.source_domain,
                "target": t.target_domain,
                "similarity": t.similarity_score,
                "method": t.adaptation_method.name,
                "improvement": t.performance_after - t.performance_before,
                "time": t.training_time,
            }
            for t in self._transfer_history
        ]

    def save_state(self, directory: str) -> None:
        """Save all profiles, extractors, and adapter state."""
        os.makedirs(directory, exist_ok=True)
        self.profiler.save_profiles(os.path.join(directory, "profiles"))
        for name, extractor in self._feature_extractors.items():
            # Save PCA components
            path = os.path.join(directory, f"extractor_{name}.npz")
            np.savez(
                path,
                mean=extractor._mean,
                std=extractor._std,
                pca_components=extractor._pca_components,
            )
        # Save transfer history
        history_path = os.path.join(directory, "transfer_history.json")
        with open(history_path, "w") as f:
            json.dump(self.get_transfer_history(), f)

    def load_state(self, directory: str) -> None:
        """Load saved state."""
        self.profiler.load_profiles(os.path.join(directory, "profiles"))
        history_path = os.path.join(directory, "transfer_history.json")
        if os.path.exists(history_path):
            with open(history_path, "r") as f:
                json.load(f)  # Load but don't restore TransferTask objects
