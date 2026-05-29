"""
NLP Processing Module for Omega Browser Agent.

Provides text classification, named entity recognition, sentiment analysis,
text summarization, keyword extraction, language detection, and text
similarity for understanding web page content and user instructions.
"""

import hashlib
import json
import logging
import math
import os
import re
import string
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums and Data Structures
# ---------------------------------------------------------------------------

class SentimentLabel(Enum):
    """Sentiment classification labels."""
    VERY_NEGATIVE = -2
    NEGATIVE = -1
    NEUTRAL = 0
    POSITIVE = 1
    VERY_POSITIVE = 2


class Language(Enum):
    """Detected languages."""
    ENGLISH = "en"
    SPANISH = "es"
    FRENCH = "fr"
    GERMAN = "de"
    ITALIAN = "it"
    PORTUGUESE = "pt"
    DUTCH = "nl"
    RUSSIAN = "ru"
    CHINESE = "zh"
    JAPANESE = "ja"
    KOREAN = "ko"
    ARABIC = "ar"
    UNKNOWN = "unknown"


@dataclass
class Token:
    """A processed token with metadata."""
    text: str
    position: int
    start_char: int = 0
    end_char: int = 0
    is_stop: bool = False
    is_punct: bool = False
    lemma: str = ""
    pos_tag: str = ""


@dataclass
class Entity:
    """A named entity found in text."""
    text: str
    entity_type: str
    start: int
    end: int
    confidence: float = 1.0
    normalized: str = ""


@dataclass
class ClassificationResult:
    """Result of text classification."""
    label: str
    confidence: float
    scores: Dict[str, float] = field(default_factory=dict)
    features_used: int = 0


@dataclass
class SentimentResult:
    """Result of sentiment analysis."""
    label: SentimentLabel
    score: float  # -1.0 to 1.0
    confidence: float
    positive_words: List[str] = field(default_factory=list)
    negative_words: List[str] = field(default_factory=list)


@dataclass
class SummaryResult:
    """Result of text summarization."""
    summary: str
    sentence_scores: List[Tuple[int, float]] = field(default_factory=list)
    compression_ratio: float = 0.0
    original_length: int = 0
    summary_length: int = 0


@dataclass
class KeywordResult:
    """Result of keyword extraction."""
    keywords: List[Tuple[str, float]]
    method: str = "tfidf"


@dataclass
class SimilarityResult:
    """Result of text similarity comparison."""
    score: float  # 0.0 to 1.0
    method: str = "cosine"
    shared_terms: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

class Tokenizer:
    """Text tokenization with stop word removal and lemmatization."""

    STOP_WORDS = {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "shall",
        "should", "may", "might", "must", "can", "could", "to", "of", "in",
        "for", "on", "with", "at", "by", "from", "as", "into", "through",
        "during", "before", "after", "above", "below", "between", "out",
        "off", "over", "under", "again", "further", "then", "once", "here",
        "there", "when", "where", "why", "how", "all", "both", "each",
        "few", "more", "most", "other", "some", "such", "no", "nor", "not",
        "only", "own", "same", "so", "than", "too", "very", "just", "and",
        "but", "or", "if", "while", "about", "up", "down", "that", "this",
        "these", "those", "it", "its", "i", "me", "my", "we", "our", "you",
        "your", "he", "him", "his", "she", "her", "they", "them", "their",
        "what", "which", "who", "whom", "am",
    }

    SUFFIX_RULES = [
        ("ational", "ate"), ("tional", "tion"), ("enci", "ence"),
        ("anci", "ance"), ("izer", "ize"), ("alli", "al"),
        ("entli", "ent"), ("eli", "e"), ("ousli", "ous"),
        ("ization", "ize"), ("ation", "ate"), ("ator", "ate"),
        ("alism", "al"), ("iveness", "ive"), ("fulness", "ful"),
        ("ousness", "ous"), ("aliti", "al"), ("iviti", "ive"),
        ("biliti", "ble"), ("ful", ""), ("ness", ""),
    ]

    def tokenize(self, text: str, remove_stop: bool = True) -> List[Token]:
        """Tokenize text into a list of Token objects."""
        tokens = []
        position = 0
        # Split on whitespace and punctuation boundaries
        for match in re.finditer(r'\b\w+\b', text.lower()):
            word = match.group()
            start, end = match.span()
            is_stop = word in self.STOP_WORDS
            is_punct = all(c in string.punctuation for c in word)

            if remove_stop and is_stop:
                continue
            if is_punct:
                continue

            lemma = self._lemmatize(word)
            tokens.append(Token(
                text=word, position=position,
                start_char=start, end_char=end,
                is_stop=is_stop, is_punct=is_punct,
                lemma=lemma,
            ))
            position += 1
        return tokens

    def simple_tokenize(self, text: str) -> List[str]:
        """Simple whitespace + punctuation tokenization."""
        return [t.text for t in self.tokenize(text, remove_stop=False)]

    def _lemmatize(self, word: str) -> str:
        """Simple suffix-stripping lemmatization."""
        if len(word) <= 3:
            return word
        for suffix, replacement in self.SUFFIX_RULES:
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                return word[:-len(suffix)] + replacement
        if word.endswith("ed") and len(word) > 4:
            return word[:-2]
        if word.endswith("ing") and len(word) > 5:
            return word[:-3]
        if word.endswith("ly") and len(word) > 4:
            return word[:-2]
        if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            return word[:-1]
        return word


# ---------------------------------------------------------------------------
# Language Detector
# ---------------------------------------------------------------------------

class LanguageDetector:
    """Detects the language of text using character n-gram profiles."""

    PROFILES: Dict[str, Set[str]] = {
        "en": {"the", "and", "ing", "tion", "her", "for", "tha", "hat", "his", "ere", "ate", "ent", "ion", "ter", "was", "you", "ith", "ver", "all", "wit"},
        "es": {"que", "ent", "cion", "las", "los", "del", "por", "con", "una", "para", "est", "ado", "ion", "nte", "ida", "ien", "era", "com", "res", "sta"},
        "fr": {"les", "ent", "que", "des", "est", "ion", "ous", "par", "pas", "une", "our", "ait", "qui", "men", "ant", "dan", "eur", "son", "res", "tio"},
        "de": {"der", "die", "und", "den", "das", "ist", "ein", "ich", "nicht", "mit", "auf", "dem", "sich", "von", "eine", "auch", "als", "nach", "wie", "aber"},
        "it": {"che", "ent", "per", "ion", "con", "non", "del", "ell", "ato", "ion", "nte", "sta", "una", "tta", "gli", "ell", "ato", "ale", "ere", "ato"},
        "pt": {"que", "ent", "dos", "par", "com", "uma", "ado", "era", "ion", "nte", "res", "sta", "con", "est", "ica", "ida", "ment", "ria", "mos", "ado"},
        "nl": {"een", "van", "het", "den", "aar", "oor", "der", "ver", "aan", "ijk", "dat", "maa", "niet", "ook", "zij", "nog", "bij", "uit", "naar", "veel"},
        "ru": {"что", "это", "как", "его", "она", "был", "для", "все", "так", "но", "при", "они", "или", "еще", "уже", "быть", "мочь", "когда", "даже", "после"},
        "zh": {"的", "是", "不", "了", "在", "人", "有", "我", "他", "这", "中", "大", "来", "上", "国", "个", "到", "说", "们", "为"},
        "ja": {"の", "に", "は", "を", "た", "が", "で", "て", "と", "し", "れ", "さ", "ある", "いる", "も", "する", "から", "こと", "として", "い"},
        "ko": {"이", "의", "에", "는", "를", "한", "가", "으로", "것", "로", "인", "대한", "하", "있", "되", "수", "그", "년", "위", "없"},
        "ar": {"في", "من", "على", "إلى", "أن", "هذا", "التي", "الذي", "كان", "هو", "هي", "كل", "وقد", "بعد", "قبل", "عند", "حتى", "بين", "أو", "ثم"},
    }

    def detect(self, text: str, top_n: int = 1) -> List[Tuple[Language, float]]:
        """Detect the language(s) of the given text."""
        if not text.strip():
            return [(Language.UNKNOWN, 0.0)]

        text_lower = text.lower()
        words = set(re.findall(r'\b\w+\b', text_lower))

        # Check for CJK characters (Chinese/Japanese/Korean)
        cjk_chars = len(re.findall(r'[一-鿿぀-ゟ゠-ヿ가-힯]', text))
        if cjk_chars > len(text) * 0.3:
            scores = {}
            for lang_code in ["zh", "ja", "ko"]:
                profile = self.PROFILES[lang_code]
                overlap = len(words & profile)
                scores[lang_code] = overlap / max(len(profile), 1)
            sorted_langs = sorted(scores.items(), key=lambda x: x[1], reverse=True)
            top = sorted_langs[0]
            lang_enum = Language(top[0]) if top[0] != "unknown" else Language.UNKNOWN
            return [(lang_enum, min(top[1] * 3, 1.0))]

        # Check for Arabic script
        arabic_chars = len(re.findall(r'[؀-ۿ]', text))
        if arabic_chars > len(text) * 0.3:
            return [(Language.ARABIC, 0.9)]

        # Check for Cyrillic
        cyrillic_chars = len(re.findall(r'[Ѐ-ӿ]', text))
        if cyrillic_chars > len(text) * 0.3:
            return [(Language.RUSSIAN, 0.9)]

        # For Latin-script languages, use word overlap
        scores = {}
        for lang_code, profile in self.PROFILES.items():
            if lang_code in ("zh", "ja", "ko", "ar", "ru"):
                continue
            overlap = len(words & profile)
            scores[lang_code] = overlap / max(len(profile), 1)

        # Also factor in character trigrams
        trigrams = self._get_char_trigrams(text_lower)
        for lang_code, profile in self.PROFILES.items():
            if lang_code in ("zh", "ja", "ko", "ar", "ru"):
                continue
            trigram_overlap = len(trigrams & profile)
            scores[lang_code] = scores.get(lang_code, 0) + trigram_overlap * 0.1

        sorted_langs = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        results = []
        for code, score in sorted_langs[:top_n]:
            try:
                lang = Language(code)
            except ValueError:
                lang = Language.UNKNOWN
            results.append((lang, min(score, 1.0)))

        if not results:
            return [(Language.ENGLISH, 0.3)]
        return results

    @staticmethod
    def _get_char_trigrams(text: str) -> Set[str]:
        """Extract character-level trigrams."""
        trigrams = set()
        clean = re.sub(r'\s+', ' ', text.strip())
        for i in range(len(clean) - 2):
            trigrams.add(clean[i:i + 3])
        return trigrams


# ---------------------------------------------------------------------------
# Sentiment Analyzer
# ---------------------------------------------------------------------------

class SentimentAnalyzer:
    """Rule-based and lexicon-based sentiment analysis."""

    POSITIVE_WORDS = {
        "good", "great", "excellent", "amazing", "wonderful", "fantastic", "awesome",
        "love", "like", "happy", "joy", "beautiful", "perfect", "best", "better",
        "nice", "brilliant", "outstanding", "superb", "pleasant", "enjoy", "enjoyed",
        "positive", "helpful", "impressive", "remarkable", "exceptional", "terrific",
        "fabulous", "magnificent", "delightful", "glad", "grateful", "thankful",
        "exciting", "excited", "satisfied", "comfortable", "confident", "successful",
        "recommend", "recommended", "worth", "valuable", "efficient", "effective",
        "elegant", "innovative", "intuitive", "responsive", "reliable", "robust",
        "smooth", "fast", "quick", "easy", "convenient", "intelligent", "smart",
    }

    NEGATIVE_WORDS = {
        "bad", "terrible", "awful", "horrible", "poor", "worst", "worse",
        "hate", "dislike", "ugly", "sad", "angry", "annoying", "disappointing",
        "disappointed", "frustrating", "frustrated", "useless", "broken", "fail",
        "failure", "problem", "issue", "bug", "error", "crash", "slow", "difficult",
        "confusing", "complicated", "complex", "wrong", "incorrect", "false",
        "unfortunately", "never", "impossible", "lacking", "missing", "poorly",
        "waste", "expensive", "overpriced", "mediocre", "inferior", "defective",
        "unreliable", "inconsistent", "inadequate", "unacceptable", "pathetic",
        "dreadful", "miserable", "disgusting", "repulsive", "abysmal", "appalling",
    }

    NEGATION_WORDS = {"not", "no", "never", "neither", "nobody", "nothing",
                      "nowhere", "nor", "cannot", "can't", "don't", "doesn't",
                      "didn't", "won't", "wouldn't", "shouldn't", "couldn't",
                      "isn't", "aren't", "wasn't", "weren't", "hardly", "barely"}

    INTENSIFIERS = {"very", "extremely", "incredibly", "absolutely", "totally",
                    "completely", "really", "truly", "highly", "deeply", "utterly"}

    def analyze(self, text: str) -> SentimentResult:
        """Analyze sentiment of the given text."""
        text_lower = text.lower()
        words = re.findall(r'\b\w+\b', text_lower)

        positive_found = []
        negative_found = []
        score = 0.0
        i = 0

        while i < len(words):
            word = words[i]

            # Check for negation
            negated = False
            if i > 0 and words[i - 1] in self.NEGATION_WORDS:
                negated = True
            if i > 1 and words[i - 2] in self.NEGATION_WORDS:
                negated = True

            # Check for intensifier
            intensifier = 1.0
            if i > 0 and words[i - 1] in self.INTENSIFIERS:
                intensifier = 1.5

            if word in self.POSITIVE_WORDS:
                if negated:
                    score -= 1.0 * intensifier
                    negative_found.append(f"not {word}")
                else:
                    score += 1.0 * intensifier
                    positive_found.append(word)
            elif word in self.NEGATIVE_WORDS:
                if negated:
                    score += 0.5 * intensifier
                    positive_found.append(f"not {word}")
                else:
                    score -= 1.0 * intensifier
                    negative_found.append(word)

            i += 1

        # Normalize score
        total_sentiment_words = len(positive_found) + len(negative_found)
        if total_sentiment_words > 0:
            normalized = score / (total_sentiment_words * 1.5)
        else:
            normalized = 0.0
        normalized = max(-1.0, min(1.0, normalized))

        # Determine label
        if normalized <= -0.6:
            label = SentimentLabel.VERY_NEGATIVE
        elif normalized <= -0.2:
            label = SentimentLabel.NEGATIVE
        elif normalized <= 0.2:
            label = SentimentLabel.NEUTRAL
        elif normalized <= 0.6:
            label = SentimentLabel.POSITIVE
        else:
            label = SentimentLabel.VERY_POSITIVE

        confidence = min(1.0, total_sentiment_words / max(len(words) * 0.1, 1))

        return SentimentResult(
            label=label,
            score=normalized,
            confidence=confidence,
            positive_words=positive_found,
            negative_words=negative_found,
        )


# ---------------------------------------------------------------------------
# Text Classifier
# ---------------------------------------------------------------------------

class TextClassifier:
    """Naive Bayes text classifier with TF-IDF features."""

    def __init__(self):
        self._vocabulary: Dict[str, int] = {}
        self._class_priors: Dict[str, float] = {}
        self._word_likelihoods: Dict[str, Dict[str, float]] = {}  # class -> word -> prob
        self._idf: Dict[str, float] = {}
        self._trained = False
        self._tokenizer = Tokenizer()

    def train(self, texts: List[str], labels: List[str]) -> None:
        """Train the classifier on labeled texts."""
        if len(texts) != len(labels):
            raise ValueError("texts and labels must have same length")

        # Build vocabulary
        word_counts: Dict[str, int] = Counter()
        doc_word_counts: Dict[str, int] = Counter()
        class_word_counts: Dict[str, Counter] = defaultdict(Counter)
        class_doc_counts: Counter = Counter()
        total_docs = len(texts)

        tokenized_docs = []
        for text, label in zip(texts, labels):
            tokens = self._tokenizer.tokenize(text)
            token_texts = [t.lemma for t in tokens]
            tokenized_docs.append(token_texts)
            doc_word_counts.update(set(token_texts))
            word_counts.update(token_texts)
            class_word_counts[label].update(token_texts)
            class_doc_counts[label] += 1

        # Build vocabulary (keep words appearing at least twice)
        for word, count in word_counts.items():
            if count >= 2:
                self._vocabulary[word] = len(self._vocabulary)

        # Compute IDF
        for word, doc_freq in doc_word_counts.items():
            if word in self._vocabulary:
                self._idf[word] = math.log(total_docs / (1 + doc_freq))

        # Compute class priors
        for cls, count in class_doc_counts.items():
            self._class_priors[cls] = count / total_docs

        # Compute word likelihoods with Laplace smoothing
        vocab_size = len(self._vocabulary)
        for cls in class_word_counts:
            total_words_in_class = sum(class_word_counts[cls].values())
            self._word_likelihoods[cls] = {}
            for word in self._vocabulary:
                count = class_word_counts[cls].get(word, 0)
                self._word_likelihoods[cls][word] = (count + 1) / (total_words_in_class + vocab_size)

        self._trained = True
        logger.info("Classifier trained on %d documents, %d classes, %d features",
                     total_docs, len(class_word_counts), vocab_size)

    def predict(self, text: str) -> ClassificationResult:
        """Classify a single text."""
        if not self._trained:
            raise RuntimeError("Classifier must be trained before prediction")

        tokens = self._tokenizer.tokenize(text)
        token_texts = [t.lemma for t in tokens]

        scores = {}
        for cls in self._class_priors:
            log_prob = math.log(self._class_priors[cls])
            for word in token_texts:
                if word in self._vocabulary:
                    log_prob += math.log(self._word_likelihoods[cls].get(word, 1e-10))
            scores[cls] = log_prob

        # Convert log probs to probabilities
        max_score = max(scores.values())
        exp_scores = {k: math.exp(v - max_score) for k, v in scores.items()}
        total = sum(exp_scores.values())
        probs = {k: v / total for k, v in exp_scores.items()}

        best_label = max(probs, key=probs.get)
        return ClassificationResult(
            label=best_label,
            confidence=probs[best_label],
            scores=probs,
            features_used=len([w for w in token_texts if w in self._vocabulary]),
        )

    def predict_batch(self, texts: List[str]) -> List[ClassificationResult]:
        return [self.predict(text) for text in texts]

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        data = {
            "vocabulary": self._vocabulary,
            "class_priors": self._class_priors,
            "word_likelihoods": self._word_likelihoods,
            "idf": self._idf,
        }
        with open(path, "w") as f:
            json.dump(data, f)

    def load(self, path: str) -> None:
        with open(path, "r") as f:
            data = json.load(f)
        self._vocabulary = data["vocabulary"]
        self._class_priors = data["class_priors"]
        self._word_likelihoods = data["word_likelihoods"]
        self._idf = data.get("idf", {})
        self._trained = True


# ---------------------------------------------------------------------------
# Named Entity Recognizer
# ---------------------------------------------------------------------------

class NamedEntityRecognizer:
    """Rule-based NER with pattern matching and gazetteers."""

    # Common entity patterns
    EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
    URL_PATTERN = re.compile(r'https?://[^\s<>"{}|\\^`\[\]]+')
    PHONE_PATTERN = re.compile(r'\b(?:\+?1[-.]?)?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}\b')
    DATE_PATTERN = re.compile(r'\b(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{4}[-/]\d{1,2}[-/]\d{1,2})\b')
    MONEY_PATTERN = re.compile(r'\$[\d,]+(?:\.\d{2})?|(?:USD|EUR|GBP)\s*[\d,]+(?:\.\d{2})?')
    NUMBER_PATTERN = re.compile(r'\b\d+(?:,\d{3})*(?:\.\d+)?%?\b')

    # Capitalized word pattern (potential proper nouns)
    PROPER_NOUN_PATTERN = re.compile(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b')

    # Known entity gazetteers (simplified)
    KNOWN_ORGS = {
        "google", "microsoft", "apple", "amazon", "facebook", "meta",
        "netflix", "twitter", "github", "linkedin", "youtube", "instagram",
        "tesla", "nvidia", "openai", "anthropic", "ibm", "oracle", "salesforce",
        "adobe", "intel", "cisco", "samsung", "sony", "toyota", "bmw",
    }

    KNOWN_LOCATIONS = {
        "new york", "los angeles", "chicago", "houston", "phoenix",
        "london", "paris", "berlin", "tokyo", "beijing", "moscow",
        "sydney", "toronto", "mumbai", "dubai", "singapore",
        "california", "texas", "florida", "washington", "england",
        "france", "germany", "japan", "china", "india", "brazil",
        "united states", "united kingdom", "europe", "asia", "africa",
    }

    KNOWN_PERSON_TITLES = {"mr", "mrs", "ms", "dr", "prof", "professor",
                            "sir", "lady", "lord", "president", "senator",
                            "minister", "director", "ceo", "cto", "cfo"}

    def extract_entities(self, text: str) -> List[Entity]:
        """Extract all named entities from text."""
        entities = []

        # Pattern-based entities
        entities.extend(self._extract_by_pattern(text, self.EMAIL_PATTERN, "EMAIL"))
        entities.extend(self._extract_by_pattern(text, self.URL_PATTERN, "URL"))
        entities.extend(self._extract_by_pattern(text, self.PHONE_PATTERN, "PHONE"))
        entities.extend(self._extract_by_pattern(text, self.DATE_PATTERN, "DATE"))
        entities.extend(self._extract_by_pattern(text, self.MONEY_PATTERN, "MONEY"))

        # Gazetteer-based entities
        entities.extend(self._extract_organizations(text))
        entities.extend(self._extract_locations(text))
        entities.extend(self._extract_persons(text))

        # Deduplicate overlapping entities
        entities = self._deduplicate(entities)

        return sorted(entities, key=lambda e: e.start)

    def _extract_by_pattern(self, text: str, pattern: re.Pattern, entity_type: str) -> List[Entity]:
        entities = []
        for match in pattern.finditer(text):
            entities.append(Entity(
                text=match.group(),
                entity_type=entity_type,
                start=match.start(),
                end=match.end(),
                confidence=0.95,
            ))
        return entities

    def _extract_organizations(self, text: str) -> List[Entity]:
        entities = []
        text_lower = text.lower()
        for org in self.KNOWN_ORGS:
            idx = 0
            while True:
                pos = text_lower.find(org, idx)
                if pos == -1:
                    break
                # Check word boundaries
                if (pos == 0 or not text[pos - 1].isalnum()) and \
                   (pos + len(org) >= len(text) or not text[pos + len(org)].isalnum()):
                    entities.append(Entity(
                        text=text[pos:pos + len(org)],
                        entity_type="ORGANIZATION",
                        start=pos,
                        end=pos + len(org),
                        confidence=0.85,
                    ))
                idx = pos + 1
        return entities

    def _extract_locations(self, text: str) -> List[Entity]:
        entities = []
        text_lower = text.lower()
        for loc in self.KNOWN_LOCATIONS:
            idx = 0
            while True:
                pos = text_lower.find(loc, idx)
                if pos == -1:
                    break
                if (pos == 0 or not text[pos - 1].isalnum()) and \
                   (pos + len(loc) >= len(text) or not text[pos + len(loc)].isalnum()):
                    entities.append(Entity(
                        text=text[pos:pos + len(loc)],
                        entity_type="LOCATION",
                        start=pos,
                        end=pos + len(loc),
                        confidence=0.80,
                    ))
                idx = pos + 1
        return entities

    def _extract_persons(self, text: str) -> List[Entity]:
        entities = []
        words = text.split()
        offset = 0
        for i, word in enumerate(words):
            clean = word.strip(string.punctuation)
            if clean.lower() in self.KNOWN_PERSON_TITLES:
                # Next capitalized word(s) are likely a person name
                name_parts = [clean]
                j = i + 1
                while j < len(words):
                    next_word = words[j].strip(string.punctuation)
                    if next_word and next_word[0].isupper() and next_word.lower() not in self.KNOWN_LOCATIONS:
                        name_parts.append(next_word)
                        j += 1
                    else:
                        break
                if len(name_parts) > 1:
                    name_text = " ".join(name_parts)
                    start = text.find(name_text, offset)
                    if start != -1:
                        entities.append(Entity(
                            text=name_text,
                            entity_type="PERSON",
                            start=start,
                            end=start + len(name_text),
                            confidence=0.75,
                        ))
            offset += len(word) + 1

        # Also detect "Firstname Lastname" patterns
        for match in re.finditer(r'\b([A-Z][a-z]{2,})\s+([A-Z][a-z]{2,})\b', text):
            if match.group().lower() not in self.KNOWN_ORGS and \
               match.group().lower() not in self.KNOWN_LOCATIONS:
                entities.append(Entity(
                    text=match.group(),
                    entity_type="PERSON",
                    start=match.start(),
                    end=match.end(),
                    confidence=0.60,
                ))

        return entities

    def _deduplicate(self, entities: List[Entity]) -> List[Entity]:
        """Remove overlapping entities, keeping higher confidence ones."""
        if not entities:
            return []
        entities.sort(key=lambda e: (e.start, -e.confidence))
        result = [entities[0]]
        for entity in entities[1:]:
            prev = result[-1]
            if entity.start >= prev.end:
                result.append(entity)
            elif entity.confidence > prev.confidence:
                result[-1] = entity
        return result


# ---------------------------------------------------------------------------
# Text Summarizer
# ---------------------------------------------------------------------------

class TextSummarizer:
    """Extractive text summarization using sentence scoring."""

    def __init__(self):
        self._tokenizer = Tokenizer()

    def summarize(self, text: str, num_sentences: int = 3,
                  method: str = "textrank") -> SummaryResult:
        """Generate an extractive summary of the text."""
        sentences = self._split_sentences(text)
        if not sentences:
            return SummaryResult(summary="", original_length=len(text))

        if len(sentences) <= num_sentences:
            return SummaryResult(
                summary=text,
                original_length=len(text),
                summary_length=len(text),
                compression_ratio=1.0,
            )

        if method == "textrank":
            scores = self._textrank_scores(sentences)
        elif method == "frequency":
            scores = self._frequency_scores(sentences)
        elif method == "position":
            scores = self._position_scores(sentences)
        else:
            scores = self._frequency_scores(sentences)

        # Select top sentences, preserving original order
        scored_sentences = list(enumerate(scores))
        scored_sentences.sort(key=lambda x: x[1], reverse=True)
        selected_indices = sorted([idx for idx, _ in scored_sentences[:num_sentences]])

        summary = " ".join(sentences[i] for i in selected_indices)
        sentence_scores = [(i, scores[i]) for i in range(len(sentences))]

        return SummaryResult(
            summary=summary,
            sentence_scores=sentence_scores,
            compression_ratio=len(summary) / max(len(text), 1),
            original_length=len(text),
            summary_length=len(summary),
        )

    def _split_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        # Handle common abbreviations
        text = re.sub(r'(Mr|Mrs|Ms|Dr|Prof|Inc|Ltd|Jr|Sr|vs|etc)\.', r'\1<DOT>', text)
        # Split on sentence-ending punctuation
        sentences = re.split(r'(?<=[.!?])\s+', text)
        sentences = [s.replace("<DOT>", ".").strip() for s in sentences]
        return [s for s in sentences if len(s) > 10]

    def _frequency_scores(self, sentences: List[str]) -> List[float]:
        """Score sentences by word frequency."""
        # Build word frequency table
        all_words = Counter()
        for sentence in sentences:
            tokens = self._tokenizer.tokenize(sentence)
            for t in tokens:
                all_words[t.lemma] += 1

        if not all_words:
            return [1.0 / len(sentences)] * len(sentences)

        max_freq = max(all_words.values())
        word_scores = {w: c / max_freq for w, c in all_words.items()}

        scores = []
        for sentence in sentences:
            tokens = self._tokenizer.tokenize(sentence)
            if tokens:
                score = sum(word_scores.get(t.lemma, 0) for t in tokens) / len(tokens)
            else:
                score = 0.0
            scores.append(score)

        return scores

    def _textrank_scores(self, sentences: List[str], damping: float = 0.85,
                         iterations: int = 30) -> List[float]:
        """TextRank algorithm for sentence scoring."""
        n = len(sentences)
        if n == 0:
            return []

        # Compute similarity matrix
        token_sets = []
        for sentence in sentences:
            tokens = set(t.lemma for t in self._tokenizer.tokenize(sentence))
            token_sets.append(tokens)

        similarity_matrix = np.zeros((n, n))
        for i in range(n):
            for j in range(n):
                if i != j:
                    intersection = len(token_sets[i] & token_sets[j])
                    union = len(token_sets[i] | token_sets[j])
                    if union > 0:
                        similarity_matrix[i][j] = intersection / union

        # Normalize rows
        row_sums = similarity_matrix.sum(axis=1, keepdims=True)
        row_sums[row_sums == 0] = 1
        transition = similarity_matrix / row_sums

        # Power iteration
        scores = np.ones(n) / n
        for _ in range(iterations):
            scores = (1 - damping) / n + damping * transition.T @ scores

        return scores.tolist()

    def _position_scores(self, sentences: List[str]) -> List[float]:
        """Score sentences by position (first and last sentences score higher)."""
        n = len(sentences)
        scores = []
        for i in range(n):
            if i == 0:
                scores.append(1.0)
            elif i == n - 1:
                scores.append(0.8)
            elif i < n * 0.3:
                scores.append(0.7)
            else:
                scores.append(0.5 - 0.3 * i / n)
        return scores


# ---------------------------------------------------------------------------
# Keyword Extractor
# ---------------------------------------------------------------------------

class KeywordExtractor:
    """Extracts keywords using TF-IDF and RAKE algorithms."""

    def __init__(self):
        self._tokenizer = Tokenizer()
        self._idf_cache: Dict[str, float] = {}

    def extract_tfidf(self, text: str, num_keywords: int = 10,
                      reference_corpus: Optional[List[str]] = None) -> KeywordResult:
        """Extract keywords using TF-IDF scoring."""
        tokens = self._tokenizer.tokenize(text)
        token_texts = [t.lemma for t in tokens]

        # Term frequency
        tf = Counter(token_texts)
        max_tf = max(tf.values()) if tf else 1
        normalized_tf = {w: c / max_tf for w, c in tf.items()}

        # IDF
        if reference_corpus:
            self._build_idf(reference_corpus)
        else:
            # Use a simple heuristic IDF
            self._idf_cache = {w: math.log(1 + 1.0 / (1 + c)) for w, c in tf.items()}

        # TF-IDF scores
        scores = {}
        for word, tf_val in normalized_tf.items():
            idf = self._idf_cache.get(word, 1.0)
            scores[word] = tf_val * idf

        sorted_keywords = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return KeywordResult(
            keywords=sorted_keywords[:num_keywords],
            method="tfidf",
        )

    def extract_rake(self, text: str, num_keywords: int = 10) -> KeywordResult:
        """Extract keywords using RAKE (Rapid Automatic Keyword Extraction)."""
        sentences = re.split(r'[.!?;:\n]', text)
        stop_words = Tokenizer.STOP_WORDS

        # Build word co-occurrence graph
        word_scores: Dict[str, float] = Counter()
        word_degree: Dict[str, float] = Counter()
        word_freq: Counter = Counter()

        for sentence in sentences:
            words = [w.lower() for w in re.findall(r'\b\w+\b', sentence)
                     if w.lower() not in stop_words and len(w) > 1]
            for i, word in enumerate(words):
                word_freq[word] += 1
                for j in range(max(0, i - 3), min(len(words), i + 4)):
                    if i != j:
                        word_degree[word] += 1
                        word_degree[words[j]] += 1

        # RAKE score = degree / frequency
        for word in word_freq:
            if word_freq[word] > 0:
                word_scores[word] = word_degree[word] / word_freq[word]

        # Extract multi-word phrases
        phrases = self._extract_candidate_phrases(text, stop_words)
        phrase_scores = []
        for phrase in phrases:
            words_in_phrase = phrase.lower().split()
            score = sum(word_scores.get(w, 0) for w in words_in_phrase)
            phrase_scores.append((phrase, score))

        phrase_scores.sort(key=lambda x: x[1], reverse=True)
        return KeywordResult(
            keywords=phrase_scores[:num_keywords],
            method="rake",
        )

    def extract(self, text: str, num_keywords: int = 10,
                method: str = "tfidf") -> KeywordResult:
        """Extract keywords using the specified method."""
        if method == "rake":
            return self.extract_rake(text, num_keywords)
        return self.extract_tfidf(text, num_keywords)

    def _build_idf(self, corpus: List[str]) -> None:
        doc_count = len(corpus)
        doc_freq: Counter = Counter()
        for doc in corpus:
            tokens = set(t.lemma for t in self._tokenizer.tokenize(doc))
            doc_freq.update(tokens)
        self._idf_cache = {
            word: math.log((doc_count + 1) / (freq + 1)) + 1
            for word, freq in doc_freq.items()
        }

    @staticmethod
    def _extract_candidate_phrases(text: str, stop_words: Set[str]) -> List[str]:
        """Extract candidate keyword phrases separated by stop words or punctuation."""
        words = re.findall(r'\b\w+\b', text)
        phrases = []
        current = []
        for word in words:
            if word.lower() in stop_words or len(word) <= 1:
                if current:
                    phrases.append(" ".join(current))
                    current = []
            else:
                current.append(word)
        if current:
            phrases.append(" ".join(current))
        return [p for p in phrases if len(p.split()) >= 1]


# ---------------------------------------------------------------------------
# Text Similarity
# ---------------------------------------------------------------------------

class TextSimilarity:
    """Computes text similarity using various methods."""

    def __init__(self):
        self._tokenizer = Tokenizer()

    def cosine_similarity(self, text1: str, text2: str) -> SimilarityResult:
        """Compute cosine similarity between two texts using TF vectors."""
        tokens1 = [t.lemma for t in self._tokenizer.tokenize(text1)]
        tokens2 = [t.lemma for t in self._tokenizer.tokenize(text2)]

        vec1 = Counter(tokens1)
        vec2 = Counter(tokens2)

        all_words = set(vec1.keys()) | set(vec2.keys())
        if not all_words:
            return SimilarityResult(score=0.0, method="cosine")

        dot_product = sum(vec1.get(w, 0) * vec2.get(w, 0) for w in all_words)
        norm1 = math.sqrt(sum(v ** 2 for v in vec1.values()))
        norm2 = math.sqrt(sum(v ** 2 for v in vec2.values()))

        if norm1 == 0 or norm2 == 0:
            return SimilarityResult(score=0.0, method="cosine")

        score = dot_product / (norm1 * norm2)
        shared = [w for w in all_words if vec1.get(w, 0) > 0 and vec2.get(w, 0) > 0]

        return SimilarityResult(
            score=float(score),
            method="cosine",
            shared_terms=shared[:20],
        )

    def jaccard_similarity(self, text1: str, text2: str) -> SimilarityResult:
        """Compute Jaccard similarity between two texts."""
        set1 = set(t.lemma for t in self._tokenizer.tokenize(text1))
        set2 = set(t.lemma for t in self._tokenizer.tokenize(text2))

        intersection = set1 & set2
        union = set1 | set2

        score = len(intersection) / max(len(union), 1)
        return SimilarityResult(
            score=float(score),
            method="jaccard",
            shared_terms=list(intersection)[:20],
        )

    def ngram_similarity(self, text1: str, text2: str, n: int = 3) -> SimilarityResult:
        """Compute character n-gram similarity (good for detecting near-duplicates)."""
        def get_ngrams(text: str) -> Counter:
            clean = re.sub(r'\s+', ' ', text.lower().strip())
            return Counter(clean[i:i + n] for i in range(len(clean) - n + 1))

        ngrams1 = get_ngrams(text1)
        ngrams2 = get_ngrams(text2)

        intersection = sum((ngrams1 & ngrams2).values())
        total = sum(ngrams1.values()) + sum(ngrams2.values())

        score = 2 * intersection / max(total, 1)
        return SimilarityResult(score=float(score), method=f"{n}gram")

    def word_movers_distance(self, text1: str, text2: str) -> float:
        """Approximate Word Mover's Distance using word frequency distributions."""
        tokens1 = [t.lemma for t in self._tokenizer.tokenize(text1)]
        tokens2 = [t.lemma for t in self._tokenizer.tokenize(text2)]

        freq1 = Counter(tokens1)
        freq2 = Counter(tokens2)
        all_words = set(freq1.keys()) | set(freq2.keys())

        if not all_words:
            return 1.0

        # Normalize
        total1 = sum(freq1.values())
        total2 = sum(freq2.values())
        dist1 = {w: freq1.get(w, 0) / max(total1, 1) for w in all_words}
        dist2 = {w: freq2.get(w, 0) / max(total2, 1) for w in all_words}

        # Earth mover's distance (1D approximation)
        diff = sum(abs(dist1[w] - dist2[w]) for w in all_words)
        return diff / 2.0  # Normalize to [0, 1]

    def compute(self, text1: str, text2: str,
                method: str = "cosine") -> SimilarityResult:
        """Compute similarity using the specified method."""
        if method == "jaccard":
            return self.jaccard_similarity(text1, text2)
        if method == "ngram":
            return self.ngram_similarity(text1, text2)
        return self.cosine_similarity(text1, text2)


# ---------------------------------------------------------------------------
# NLP Processor (Unified Interface)
# ---------------------------------------------------------------------------

class NLPProcessor:
    """
    Unified NLP processing interface that combines all sub-modules:
    classification, NER, sentiment, summarization, keyword extraction,
    language detection, and text similarity.
    """

    def __init__(self):
        self.tokenizer = Tokenizer()
        self.language_detector = LanguageDetector()
        self.sentiment_analyzer = SentimentAnalyzer()
        self.classifier = TextClassifier()
        self.ner = NamedEntityRecognizer()
        self.summarizer = TextSummarizer()
        self.keyword_extractor = KeywordExtractor()
        self.text_similarity = TextSimilarity()

    def process(self, text: str) -> Dict[str, Any]:
        """Run all NLP processors on the input text."""
        return {
            "language": self.detect_language(text),
            "sentiment": self.analyze_sentiment(text),
            "entities": self.extract_entities(text),
            "keywords": self.extract_keywords(text),
            "summary": self.summarize(text),
            "tokens": [t.text for t in self.tokenizer.tokenize(text)],
            "word_count": len(text.split()),
            "char_count": len(text),
        }

    def detect_language(self, text: str) -> Dict[str, Any]:
        results = self.language_detector.detect(text, top_n=3)
        return {
            "primary": results[0][0].value if results else "unknown",
            "confidence": results[0][1] if results else 0.0,
            "alternatives": [
                {"language": lang.value, "confidence": conf}
                for lang, conf in results[1:]
            ],
        }

    def analyze_sentiment(self, text: str) -> Dict[str, Any]:
        result = self.sentiment_analyzer.analyze(text)
        return {
            "label": result.label.name,
            "score": result.score,
            "confidence": result.confidence,
            "positive_words": result.positive_words,
            "negative_words": result.negative_words,
        }

    def classify(self, text: str) -> Dict[str, Any]:
        if not self.classifier._trained:
            return {"error": "Classifier not trained"}
        result = self.classifier.predict(text)
        return {
            "label": result.label,
            "confidence": result.confidence,
            "scores": result.scores,
        }

    def extract_entities(self, text: str) -> List[Dict[str, Any]]:
        entities = self.ner.extract_entities(text)
        return [
            {
                "text": e.text,
                "type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "confidence": e.confidence,
            }
            for e in entities
        ]

    def summarize(self, text: str, num_sentences: int = 3,
                  method: str = "textrank") -> Dict[str, Any]:
        result = self.summarizer.summarize(text, num_sentences, method)
        return {
            "summary": result.summary,
            "compression_ratio": result.compression_ratio,
            "original_length": result.original_length,
            "summary_length": result.summary_length,
        }

    def extract_keywords(self, text: str, num_keywords: int = 10,
                         method: str = "tfidf") -> List[Dict[str, Any]]:
        result = self.keyword_extractor.extract(text, num_keywords, method)
        return [
            {"keyword": kw, "score": score}
            for kw, score in result.keywords
        ]

    def compare_texts(self, text1: str, text2: str,
                      method: str = "cosine") -> Dict[str, Any]:
        result = self.text_similarity.compute(text1, text2, method)
        return {
            "score": result.score,
            "method": result.method,
            "shared_terms": result.shared_terms,
        }

    def train_classifier(self, texts: List[str], labels: List[str]) -> Dict[str, Any]:
        self.classifier.train(texts, labels)
        return {
            "status": "trained",
            "num_documents": len(texts),
            "num_classes": len(set(labels)),
            "vocabulary_size": len(self.classifier._vocabulary),
        }
