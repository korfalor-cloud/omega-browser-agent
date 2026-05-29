"""
Translation system with multiple provider support, caching, and quality scoring.

Supports Google Translate, DeepL, and language detection with batch processing
and a translation memory cache for efficiency.
"""

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger(__name__)


class TranslationProvider(Enum):
    GOOGLE = "google"
    DEEPL = "deepl"
    AUTO = "auto"


@dataclass
class TranslationResult:
    """Single translation result with metadata."""
    source_text: str
    translated_text: str
    source_lang: str
    target_lang: str
    provider: TranslationProvider
    confidence: float = 0.0
    quality_score: float = 0.0
    cached: bool = False
    timestamp: float = field(default_factory=time.time)


@dataclass
class LanguageDetectionResult:
    """Language detection result."""
    language: str
    confidence: float
    alternatives: list[dict[str, float]] = field(default_factory=list)


class TranslationCache:
    """In-memory translation cache with TTL and size limits."""

    def __init__(self, max_size: int = 10000, ttl_hours: float = 72.0):
        self._cache: dict[str, TranslationResult] = {}
        self._max_size = max_size
        self._ttl_seconds = ttl_hours * 3600

    def _make_key(self, text: str, source_lang: str, target_lang: str,
                  provider: TranslationProvider) -> str:
        raw = f"{text}|{source_lang}|{target_lang}|{provider.value}"
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, text: str, source_lang: str, target_lang: str,
            provider: TranslationProvider) -> Optional[TranslationResult]:
        key = self._make_key(text, source_lang, target_lang, provider)
        result = self._cache.get(key)
        if result is None:
            return None
        if time.time() - result.timestamp > self._ttl_seconds:
            del self._cache[key]
            return None
        result.cached = True
        return result

    def put(self, result: TranslationResult) -> None:
        if len(self._cache) >= self._max_size:
            oldest_key = min(self._cache, key=lambda k: self._cache[k].timestamp)
            del self._cache[oldest_key]
        key = self._make_key(
            result.source_text, result.source_lang,
            result.target_lang, result.provider
        )
        self._cache[key] = result

    def clear(self) -> None:
        self._cache.clear()

    @property
    def size(self) -> int:
        return len(self._cache)


class GoogleTranslateAPI:
    """Google Translate API client."""

    BASE_URL = "https://translation.googleapis.com/language/translate/v2"

    def __init__(self, api_key: str):
        self.api_key = api_key

    def translate(self, text: str, target_lang: str,
                  source_lang: Optional[str] = None) -> dict[str, Any]:
        params: dict[str, Any] = {
            "q": text,
            "target": target_lang,
            "key": self.api_key,
            "format": "text",
        }
        if source_lang:
            params["source"] = source_lang
        return self._request(params)

    def batch_translate(self, texts: list[str], target_lang: str,
                        source_lang: Optional[str] = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "q": texts,
            "target": target_lang,
            "key": self.api_key,
            "format": "text",
        }
        if source_lang:
            params["source"] = source_lang
        result = self._request(params)
        translations = result.get("data", {}).get("translations", [])
        return translations

    def detect_language(self, text: str) -> dict[str, Any]:
        params = {
            "q": text,
            "key": self.api_key,
        }
        result = self._request(params, endpoint="/detect")
        detections = result.get("data", {}).get("detections", [[]])
        return detections[0][0] if detections else {}

    def _request(self, params: dict, endpoint: str = "") -> dict:
        """Make HTTP request to Google Translate API.

        In production, use aiohttp or requests. This is a structural placeholder
        that shows the request shape.
        """
        url = f"{self.BASE_URL}{endpoint}"
        logger.debug("Google Translate request to %s", url)
        # Placeholder: in production, perform actual HTTP call
        return {"data": {"translations": []}}


class DeepLAPI:
    """DeepL Translation API client."""

    BASE_URL_FREE = "https://api-free.deepl.com/v2"
    BASE_URL_PRO = "https://api.deepl.com/v2"

    def __init__(self, api_key: str, free_tier: bool = True):
        self.api_key = api_key
        self.base_url = self.BASE_URL_FREE if free_tier else self.BASE_URL_PRO

    def translate(self, text: str, target_lang: str,
                  source_lang: Optional[str] = None,
                  formality: str = "default") -> dict[str, Any]:
        params: dict[str, Any] = {
            "text": [text],
            "target_lang": target_lang.upper(),
            "auth_key": self.api_key,
            "formality": formality,
        }
        if source_lang:
            params["source_lang"] = source_lang.upper()
        return self._request("/translate", params)

    def batch_translate(self, texts: list[str], target_lang: str,
                        source_lang: Optional[str] = None) -> dict[str, Any]:
        params: dict[str, Any] = {
            "text": texts,
            "target_lang": target_lang.upper(),
            "auth_key": self.api_key,
        }
        if source_lang:
            params["source_lang"] = source_lang.upper()
        return self._request("/translate", params)

    def get_usage(self) -> dict[str, Any]:
        return self._request("/usage", {"auth_key": self.api_key})

    def get_supported_languages(self, target_type: str = "target") -> dict[str, Any]:
        return self._request(
            "/languages",
            {"auth_key": self.api_key, "type": target_type}
        )

    def _request(self, endpoint: str, params: dict) -> dict:
        url = f"{self.base_url}{endpoint}"
        logger.debug("DeepL request to %s", url)
        # Placeholder: in production, perform actual HTTP call
        return {"translations": []}


class Translator:
    """Unified translation interface with provider fallback and caching."""

    def __init__(
        self,
        google_api_key: Optional[str] = None,
        deepl_api_key: Optional[str] = None,
        deepl_free_tier: bool = True,
        default_provider: TranslationProvider = TranslationProvider.GOOGLE,
        cache_max_size: int = 10000,
        cache_ttl_hours: float = 72.0,
    ):
        self.default_provider = default_provider
        self._google: Optional[GoogleTranslateAPI] = None
        self._deepl: Optional[DeepLAPI] = None

        if google_api_key:
            self._google = GoogleTranslateAPI(google_api_key)
        if deepl_api_key:
            self._deepl = DeepLAPI(deepl_api_key, free_tier=deepl_free_tier)

        self.cache = TranslationCache(max_size=cache_max_size, ttl_hours=cache_ttl_hours)
        self._usage_stats: dict[str, int] = {"google": 0, "deepl": 0, "cache_hits": 0}

    def translate(
        self,
        text: str,
        target_lang: str,
        source_lang: Optional[str] = None,
        provider: Optional[TranslationProvider] = None,
        use_cache: bool = True,
        formality: str = "default",
    ) -> TranslationResult:
        """Translate a single text string."""
        provider = provider or self.default_provider

        if provider == TranslationProvider.AUTO:
            provider = self._select_best_provider(text, target_lang)

        # Check cache
        if use_cache:
            cached = self.cache.get(text, source_lang or "auto", target_lang, provider)
            if cached is not None:
                self._usage_stats["cache_hits"] += 1
                return cached

        # Perform translation
        result = self._do_translate(text, target_lang, source_lang, provider, formality)

        # Cache result
        if use_cache and result:
            self.cache.put(result)

        return result

    def batch_translate(
        self,
        texts: list[str],
        target_lang: str,
        source_lang: Optional[str] = None,
        provider: Optional[TranslationProvider] = None,
        use_cache: bool = True,
    ) -> list[TranslationResult]:
        """Translate multiple texts in a batch."""
        provider = provider or self.default_provider
        if provider == TranslationProvider.AUTO:
            provider = self._select_best_provider(texts[0] if texts else "", target_lang)

        results: list[TranslationResult] = []
        uncached_texts: list[str] = []
        uncached_indices: list[int] = []

        for i, text in enumerate(texts):
            if use_cache:
                cached = self.cache.get(text, source_lang or "auto", target_lang, provider)
                if cached is not None:
                    results.append(cached)
                    self._usage_stats["cache_hits"] += 1
                    continue
            results.append(None)  # type: ignore
            uncached_texts.append(text)
            uncached_indices.append(i)

        if uncached_texts:
            batch_results = self._do_batch_translate(
                uncached_texts, target_lang, source_lang, provider
            )
            for idx, result in zip(uncached_indices, batch_results):
                results[idx] = result
                if use_cache and result:
                    self.cache.put(result)

        return results

    def detect_language(self, text: str) -> LanguageDetectionResult:
        """Detect the language of a text string."""
        if self._google:
            raw = self._google.detect_language(text)
            return LanguageDetectionResult(
                language=raw.get("language", "unknown"),
                confidence=raw.get("confidence", 0.0),
            )
        return self._heuristic_detect(text)

    def score_quality(
        self,
        source: str,
        translation: str,
        source_lang: str,
        target_lang: str,
    ) -> float:
        """Score translation quality from 0.0 (worst) to 1.0 (best)."""
        score = 1.0

        # Length ratio penalty
        len_ratio = len(translation) / max(len(source), 1)
        expected_ratio = self._expected_length_ratio(source_lang, target_lang)
        length_penalty = abs(len_ratio - expected_ratio) * 0.3
        score -= min(length_penalty, 0.3)

        # Empty translation penalty
        if not translation.strip():
            return 0.0

        # Untranslated content penalty (source == target)
        if source.strip().lower() == translation.strip().lower():
            if source_lang != target_lang:
                score -= 0.4

        # HTML/entity artifact penalty
        if re.search(r"&[#\w]+;", translation):
            score -= 0.2

        return max(0.0, min(1.0, score))

    def get_usage_stats(self) -> dict[str, int]:
        return dict(self._usage_stats)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _do_translate(
        self,
        text: str,
        target_lang: str,
        source_lang: Optional[str],
        provider: TranslationProvider,
        formality: str = "default",
    ) -> TranslationResult:
        if provider == TranslationProvider.GOOGLE and self._google:
            raw = self._google.translate(text, target_lang, source_lang)
            translations = raw.get("data", {}).get("translations", [])
            translated = translations[0]["translatedText"] if translations else ""
            detected = translations[0].get("detectedSourceLanguage", source_lang or "auto") if translations else source_lang or "auto"
            self._usage_stats["google"] += 1
            result = TranslationResult(
                source_text=text,
                translated_text=translated,
                source_lang=detected,
                target_lang=target_lang,
                provider=TranslationProvider.GOOGLE,
                confidence=0.9,
            )
        elif provider == TranslationProvider.DEEPL and self._deepl:
            raw = self._deepl.translate(text, target_lang, source_lang, formality)
            translations = raw.get("translations", [])
            translated = translations[0]["text"] if translations else ""
            detected = translations[0].get("detected_source_language", source_lang or "auto") if translations else source_lang or "auto"
            self._usage_stats["deepl"] += 1
            result = TranslationResult(
                source_text=text,
                translated_text=translated,
                source_lang=detected,
                target_lang=target_lang,
                provider=TranslationProvider.DEEPL,
                confidence=0.95,
            )
        else:
            raise RuntimeError(f"No API configured for provider {provider}")

        result.quality_score = self.score_quality(
            text, translated, result.source_lang, target_lang
        )
        return result

    def _do_batch_translate(
        self,
        texts: list[str],
        target_lang: str,
        source_lang: Optional[str],
        provider: TranslationProvider,
    ) -> list[TranslationResult]:
        if provider == TranslationProvider.GOOGLE and self._google:
            raw_list = self._google.batch_translate(texts, target_lang, source_lang)
            self._usage_stats["google"] += len(texts)
            results = []
            for text, raw in zip(texts, raw_list):
                translated = raw.get("translatedText", "")
                detected = raw.get("detectedSourceLanguage", source_lang or "auto")
                r = TranslationResult(
                    source_text=text,
                    translated_text=translated,
                    source_lang=detected,
                    target_lang=target_lang,
                    provider=TranslationProvider.GOOGLE,
                    confidence=0.9,
                )
                r.quality_score = self.score_quality(text, translated, detected, target_lang)
                results.append(r)
            return results

        if provider == TranslationProvider.DEEPL and self._deepl:
            raw = self._deepl.batch_translate(texts, target_lang, source_lang)
            translations = raw.get("translations", [])
            self._usage_stats["deepl"] += len(texts)
            results = []
            for text, t in zip(texts, translations):
                translated = t.get("text", "")
                detected = t.get("detected_source_language", source_lang or "auto")
                r = TranslationResult(
                    source_text=text,
                    translated_text=translated,
                    source_lang=detected,
                    target_lang=target_lang,
                    provider=TranslationProvider.DEEPL,
                    confidence=0.95,
                )
                r.quality_score = self.score_quality(text, translated, detected, target_lang)
                results.append(r)
            return results

        # Fallback: translate one by one
        return [self._do_translate(t, target_lang, source_lang, provider) for t in texts]

    def _select_best_provider(self, text: str, target_lang: str) -> TranslationProvider:
        """Heuristic provider selection."""
        if self._deepl and target_lang.upper() in {
            "DE", "FR", "ES", "IT", "NL", "PL", "PT", "RU", "JA", "ZH"
        }:
            return TranslationProvider.DEEPL
        return TranslationProvider.GOOGLE

    def _heuristic_detect(self, text: str) -> LanguageDetectionResult:
        """Simple heuristic language detection based on character ranges."""
        patterns: list[tuple[str, str, float]] = [
            (r"[一-鿿]", "zh", 0.8),
            (r"[぀-ゟ゠-ヿ]", "ja", 0.8),
            (r"[가-힯]", "ko", 0.8),
            (r"[؀-ۿ]", "ar", 0.7),
            (r"[Ѐ-ӿ]", "ru", 0.7),
        ]
        for pattern, lang, conf in patterns:
            if re.search(pattern, text):
                return LanguageDetectionResult(language=lang, confidence=conf)
        return LanguageDetectionResult(language="en", confidence=0.5)

    @staticmethod
    def _expected_length_ratio(source_lang: str, target_lang: str) -> float:
        """Expected character-length ratio for a language pair."""
        expansion_langs = {"de", "fr", "es", "it", "pt"}
        contraction_langs = {"zh", "ja", "ko"}
        if target_lang in expansion_langs:
            return 1.3
        if target_lang in contraction_langs:
            return 0.7
        return 1.0
