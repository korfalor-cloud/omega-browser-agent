"""
Speech processing module: speech-to-text, text-to-speech, transcription,
speaker identification, and emotion detection from audio.
"""

import base64
import hashlib
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger(__name__)


class STTProvider(Enum):
    GOOGLE = "google"
    AZURE = "azure"
    WHISPER = "whisper"


class TTSProvider(Enum):
    GOOGLE = "google"
    AZURE = "azure"


@dataclass
class TranscriptionSegment:
    """A single segment of a transcription."""
    text: str
    start_time: float = 0.0
    end_time: float = 0.0
    confidence: float = 0.0
    speaker_id: Optional[str] = None
    language: Optional[str] = None


@dataclass
class TranscriptionResult:
    """Full transcription result."""
    text: str
    language: str = "en"
    confidence: float = 0.0
    segments: list[TranscriptionSegment] = field(default_factory=list)
    duration: float = 0.0
    provider: Optional[STTProvider] = None


@dataclass
class SpeakerProfile:
    """Identified speaker profile."""
    speaker_id: str
    confidence: float
    segment_indices: list[int] = field(default_factory=list)
    total_speaking_time: float = 0.0


@dataclass
class EmotionResult:
    """Emotion detection result."""
    dominant_emotion: str
    confidence: float
    emotions: dict[str, float] = field(default_factory=dict)
    valence: float = 0.0       # -1 (negative) to 1 (positive)
    arousal: float = 0.0       # 0 (calm) to 1 (excited)


@dataclass
class TTSResult:
    """Text-to-speech output."""
    audio_data: bytes = b""
    sample_rate: int = 24000
    encoding: str = "linear16"
    duration: float = 0.0


# ---------------------------------------------------------------------------
# Provider clients
# ---------------------------------------------------------------------------

class GoogleSTTClient:
    """Google Cloud Speech-to-Text client."""

    def __init__(self, api_key: Optional[str] = None, credentials_path: Optional[str] = None):
        self.api_key = api_key
        self.credentials_path = credentials_path

    def transcribe(
        self,
        audio_data: bytes,
        language: str = "en-US",
        sample_rate: int = 16000,
        encoding: str = "LINEAR16",
        enable_punctuation: bool = True,
        enable_speaker_diarization: bool = False,
        min_speakers: int = 1,
        max_speakers: int = 6,
    ) -> dict[str, Any]:
        """Transcribe audio data via Google Cloud Speech API."""
        config = {
            "encoding": encoding,
            "sampleRateHertz": sample_rate,
            "languageCode": language,
            "enableAutomaticPunctuation": enable_punctuation,
            "enableSpeakerDiarization": enable_speaker_diarization,
            "diarizationSpeakerCount": max_speakers if enable_speaker_diarization else 0,
        }
        audio_content = base64.b64encode(audio_data).decode("utf-8")
        request = {"config": config, "audio": {"content": audio_content}}
        logger.debug("Google STT request: lang=%s, rate=%d", language, sample_rate)
        # Placeholder: in production, send to Google Cloud Speech API
        return {"results": []}


class AzureSTTClient:
    """Azure Cognitive Services Speech-to-Text client."""

    def __init__(self, subscription_key: str, region: str):
        self.subscription_key = subscription_key
        self.region = region

    def transcribe(
        self,
        audio_data: bytes,
        language: str = "en-US",
        sample_rate: int = 16000,
        format: str = "pcm",
    ) -> dict[str, Any]:
        """Transcribe audio data via Azure Speech Services."""
        logger.debug("Azure STT request: lang=%s, region=%s", language, self.region)
        # Placeholder: in production, send to Azure Speech Services
        return {"NBest": [], "DisplayText": ""}


class GoogleTTSClient:
    """Google Cloud Text-to-Speech client."""

    def __init__(self, api_key: str):
        self.api_key = api_key

    def synthesize(
        self,
        text: str,
        language: str = "en-US",
        voice_name: str = "en-US-Wavenet-D",
        audio_encoding: str = "LINEAR16",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> bytes:
        """Synthesize speech from text."""
        request = {
            "input": {"text": text},
            "voice": {"languageCode": language, "name": voice_name},
            "audioConfig": {
                "audioEncoding": audio_encoding,
                "speakingRate": speaking_rate,
                "pitch": pitch,
            },
        }
        logger.debug("Google TTS request: voice=%s", voice_name)
        # Placeholder: in production, send to Google Cloud TTS API
        return b""


class AzureTTSClient:
    """Azure Cognitive Services Text-to-Speech client."""

    def __init__(self, subscription_key: str, region: str):
        self.subscription_key = subscription_key
        self.region = region

    def synthesize(
        self,
        text: str,
        voice_name: str = "en-US-AriaNeural",
        language: str = "en-US",
        output_format: str = "riff-24khz-16bit-mono-pcm",
    ) -> bytes:
        """Synthesize speech from text using Azure Neural TTS."""
        logger.debug("Azure TTS request: voice=%s, region=%s", voice_name, self.region)
        # Placeholder: in production, send to Azure Speech Services
        return b""


# ---------------------------------------------------------------------------
# Audio utilities
# ---------------------------------------------------------------------------

class AudioUtils:
    """Utility methods for audio processing."""

    @staticmethod
    def estimate_duration(audio_data: bytes, sample_rate: int = 16000,
                          channels: int = 1, bits_per_sample: int = 16) -> float:
        """Estimate audio duration in seconds."""
        bytes_per_sample = bits_per_sample // 8
        total_samples = len(audio_data) // (bytes_per_sample * channels)
        return total_samples / sample_rate if sample_rate > 0 else 0.0

    @staticmethod
    def normalize_audio(audio_data: bytes, target_level: float = 0.9) -> bytes:
        """Normalize audio to target peak level (simple PCM normalization)."""
        if not audio_data:
            return audio_data
        # Treat as 16-bit signed PCM
        import array
        samples = array.array("h", audio_data)
        if not samples:
            return audio_data
        peak = max(abs(s) for s in samples)
        if peak == 0:
            return audio_data
        factor = int(target_level * 32767 / peak)
        normalized = array.array("h", [max(-32768, min(32767, s * factor)) for s in samples])
        return normalized.tobytes()

    @staticmethod
    def audio_fingerprint(audio_data: bytes) -> str:
        """Compute a fingerprint hash for audio data."""
        return hashlib.sha256(audio_data).hexdigest()


# ---------------------------------------------------------------------------
# Main speech processor
# ---------------------------------------------------------------------------

class SpeechProcessor:
    """Unified speech processing interface."""

    # Simple keyword -> emotion mapping for transcript-based emotion detection
    _EMOTION_KEYWORDS: dict[str, list[str]] = {
        "happy": ["happy", "joy", "glad", "wonderful", "great", "love", "excited", "amazing"],
        "sad": ["sad", "sorry", "unfortunate", "miss", "loss", "grief", "depressed", "unhappy"],
        "angry": ["angry", "furious", "hate", "annoyed", "frustrated", "rage", "irritated"],
        "fear": ["afraid", "scared", "worried", "anxious", "terrified", "nervous", "panic"],
        "surprise": ["surprised", "shocked", "amazed", "unexpected", "astonished", "wow"],
        "neutral": [],
    }

    def __init__(
        self,
        google_api_key: Optional[str] = None,
        azure_key: Optional[str] = None,
        azure_region: Optional[str] = None,
        default_stt: STTProvider = STTProvider.GOOGLE,
        default_tts: TTSProvider = TTSProvider.GOOGLE,
    ):
        self.default_stt = default_stt
        self.default_tts = default_tts

        self._google_stt: Optional[GoogleSTTClient] = None
        self._azure_stt: Optional[AzureSTTClient] = None
        self._google_tts: Optional[GoogleTTSClient] = None
        self._azure_tts: Optional[AzureTTSClient] = None

        if google_api_key:
            self._google_stt = GoogleSTTClient(api_key=google_api_key)
            self._google_tts = GoogleTTSClient(google_api_key)
        if azure_key and azure_region:
            self._azure_stt = AzureSTTClient(azure_key, azure_region)
            self._azure_tts = AzureTTSClient(azure_key, azure_region)

    # ------------------------------------------------------------------
    # Speech-to-text
    # ------------------------------------------------------------------

    def transcribe(
        self,
        audio_data: bytes,
        language: str = "en-US",
        provider: Optional[STTProvider] = None,
        enable_diarization: bool = False,
        sample_rate: int = 16000,
    ) -> TranscriptionResult:
        """Transcribe audio to text with optional speaker diarization."""
        provider = provider or self.default_stt
        start = time.time()

        if provider == STTProvider.GOOGLE:
            raw = self._transcribe_google(audio_data, language, enable_diarization, sample_rate)
        elif provider == STTProvider.AZURE:
            raw = self._transcribe_azure(audio_data, language, sample_rate)
        else:
            raw = self._transcribe_whisper(audio_data, language)

        duration = time.time() - start
        return self._parse_transcription(raw, provider, duration)

    def transcribe_file(
        self,
        file_path: str,
        language: str = "en-US",
        provider: Optional[STTProvider] = None,
    ) -> TranscriptionResult:
        """Transcribe an audio file."""
        with open(file_path, "rb") as f:
            audio_data = f.read()
        return self.transcribe(audio_data, language, provider)

    # ------------------------------------------------------------------
    # Text-to-speech
    # ------------------------------------------------------------------

    def synthesize(
        self,
        text: str,
        language: str = "en-US",
        voice: Optional[str] = None,
        provider: Optional[TTSProvider] = None,
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> TTSResult:
        """Convert text to speech audio."""
        provider = provider or self.default_tts

        if provider == TTSProvider.GOOGLE:
            voice_name = voice or "en-US-Wavenet-D"
            return self._synthesize_google(text, language, voice_name, speaking_rate, pitch)
        elif provider == TTSProvider.AZURE:
            voice_name = voice or "en-US-AriaNeural"
            return self._synthesize_azure(text, language, voice_name)

        raise ValueError(f"Unknown TTS provider: {provider}")

    def synthesize_ssml(
        self,
        ssml: str,
        provider: Optional[TTSProvider] = None,
    ) -> TTSResult:
        """Synthesize speech from SSML markup."""
        provider = provider or self.default_tts
        logger.debug("SSML synthesis with %s", provider.value)
        return TTSResult()  # Placeholder

    # ------------------------------------------------------------------
    # Speaker identification
    # ------------------------------------------------------------------

    def identify_speakers(
        self,
        transcription: TranscriptionResult,
        min_speakers: int = 1,
        max_speakers: int = 6,
    ) -> list[SpeakerProfile]:
        """Identify speakers from a diarized transcription."""
        if not transcription.segments:
            return []

        speaker_map: dict[str, SpeakerProfile] = {}
        for idx, seg in enumerate(transcription.segments):
            sid = seg.speaker_id or "unknown"
            if sid not in speaker_map:
                speaker_map[sid] = SpeakerProfile(
                    speaker_id=sid, confidence=seg.confidence
                )
            profile = speaker_map[sid]
            profile.segment_indices.append(idx)
            profile.total_speaking_time += seg.end_time - seg.start_time

        return list(speaker_map.values())

    # ------------------------------------------------------------------
    # Emotion detection
    # ------------------------------------------------------------------

    def detect_emotion(
        self,
        text: Optional[str] = None,
        audio_data: Optional[bytes] = None,
    ) -> EmotionResult:
        """Detect emotion from transcript text or audio features.

        When text is provided, uses keyword-based analysis.
        When only audio is provided, returns a neutral placeholder
        (real implementation would use acoustic feature models).
        """
        if text:
            return self._detect_emotion_from_text(text)
        if audio_data:
            return self._detect_emotion_from_audio(audio_data)
        return EmotionResult(dominant_emotion="neutral", confidence=0.0)

    # ------------------------------------------------------------------
    # Audio utilities
    # ------------------------------------------------------------------

    def get_audio_duration(self, audio_data: bytes, sample_rate: int = 16000) -> float:
        return AudioUtils.estimate_duration(audio_data, sample_rate)

    def normalize_audio(self, audio_data: bytes) -> bytes:
        return AudioUtils.normalize_audio(audio_data)

    # ------------------------------------------------------------------
    # Internal: STT
    # ------------------------------------------------------------------

    def _transcribe_google(self, audio_data: bytes, language: str,
                           diarization: bool, sample_rate: int) -> dict:
        if not self._google_stt:
            raise RuntimeError("Google STT not configured")
        return self._google_stt.transcribe(
            audio_data, language=language, sample_rate=sample_rate,
            enable_speaker_diarization=diarization,
        )

    def _transcribe_azure(self, audio_data: bytes, language: str,
                          sample_rate: int) -> dict:
        if not self._azure_stt:
            raise RuntimeError("Azure STT not configured")
        return self._azure_stt.transcribe(audio_data, language=language, sample_rate=sample_rate)

    def _transcribe_whisper(self, audio_data: bytes, language: str) -> dict:
        """Whisper-based transcription placeholder."""
        logger.debug("Whisper transcription: lang=%s, bytes=%d", language, len(audio_data))
        return {"results": []}

    def _parse_transcription(self, raw: dict, provider: STTProvider,
                             duration: float) -> TranscriptionResult:
        """Parse raw provider response into a TranscriptionResult."""
        segments: list[TranscriptionSegment] = []
        full_text_parts: list[str] = []
        total_confidence = 0.0

        results = raw.get("results", [])
        for result in results:
            alternatives = result.get("alternatives", [])
            if not alternatives:
                continue
            alt = alternatives[0]
            full_text_parts.append(alt.get("transcript", ""))
            conf = alt.get("confidence", 0.0)
            total_confidence += conf

            words = alt.get("words", [])
            for word_info in words:
                segments.append(TranscriptionSegment(
                    text=word_info.get("word", ""),
                    start_time=self._parse_time(word_info.get("startTime", "0s")),
                    end_time=self._parse_time(word_info.get("endTime", "0s")),
                    confidence=conf,
                    speaker_id=word_info.get("speakerTag"),
                ))

        avg_confidence = total_confidence / max(len(results), 1)
        return TranscriptionResult(
            text=" ".join(full_text_parts),
            confidence=avg_confidence,
            segments=segments,
            duration=duration,
            provider=provider,
        )

    @staticmethod
    def _parse_time(time_str: str) -> float:
        """Parse Google-style time strings like '1.500s'."""
        if isinstance(time_str, (int, float)):
            return float(time_str)
        s = str(time_str).rstrip("s")
        try:
            return float(s)
        except ValueError:
            return 0.0

    # ------------------------------------------------------------------
    # Internal: TTS
    # ------------------------------------------------------------------

    def _synthesize_google(self, text: str, language: str, voice: str,
                           rate: float, pitch: float) -> TTSResult:
        if not self._google_tts:
            raise RuntimeError("Google TTS not configured")
        audio = self._google_tts.synthesize(
            text, language=language, voice_name=voice,
            speaking_rate=rate, pitch=pitch,
        )
        duration = AudioUtils.estimate_duration(audio, sample_rate=24000)
        return TTSResult(audio_data=audio, sample_rate=24000, duration=duration)

    def _synthesize_azure(self, text: str, language: str, voice: str) -> TTSResult:
        if not self._azure_tts:
            raise RuntimeError("Azure TTS not configured")
        audio = self._azure_tts.synthesize(text, voice_name=voice, language=language)
        duration = AudioUtils.estimate_duration(audio, sample_rate=24000)
        return TTSResult(audio_data=audio, sample_rate=24000, duration=duration)

    # ------------------------------------------------------------------
    # Internal: Emotion detection
    # ------------------------------------------------------------------

    def _detect_emotion_from_text(self, text: str) -> EmotionResult:
        words = set(text.lower().split())
        scores: dict[str, float] = {}
        for emotion, keywords in self._EMOTION_KEYWORDS.items():
            if emotion == "neutral":
                continue
            match_count = sum(1 for kw in keywords if kw in words)
            scores[emotion] = match_count / max(len(keywords), 1)

        total = sum(scores.values())
        if total == 0:
            return EmotionResult(
                dominant_emotion="neutral", confidence=0.5,
                emotions={"neutral": 1.0}, valence=0.0, arousal=0.0,
            )

        for emotion in scores:
            scores[emotion] /= total

        dominant = max(scores, key=lambda k: scores[k])

        # Map to valence/arousal
        valence_map = {"happy": 0.8, "sad": -0.7, "angry": -0.6,
                       "fear": -0.5, "surprise": 0.3}
        arousal_map = {"happy": 0.6, "sad": 0.3, "angry": 0.8,
                       "fear": 0.7, "surprise": 0.9}

        valence = sum(scores.get(e, 0) * valence_map.get(e, 0) for e in scores)
        arousal = sum(scores.get(e, 0) * arousal_map.get(e, 0) for e in scores)

        return EmotionResult(
            dominant_emotion=dominant,
            confidence=scores[dominant],
            emotions=scores,
            valence=round(valence, 3),
            arousal=round(arousal, 3),
        )

    def _detect_emotion_from_audio(self, audio_data: bytes) -> EmotionResult:
        """Placeholder for audio-based emotion detection.

        In production, this would extract acoustic features (pitch, energy,
        MFCCs) and run them through a trained classifier.
        """
        logger.debug("Audio emotion detection placeholder (%d bytes)", len(audio_data))
        return EmotionResult(
            dominant_emotion="neutral",
            confidence=0.0,
            emotions={"neutral": 1.0},
            valence=0.0,
            arousal=0.0,
        )
