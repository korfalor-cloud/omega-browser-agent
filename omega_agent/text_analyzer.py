"""
Text analysis module with keyword extraction, classification, topic modeling,
readability scoring, text similarity, and plagiarism detection.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Common English stop words (compact list)
# ---------------------------------------------------------------------------
STOP_WORDS: set[str] = {
    "a", "an", "the", "and", "or", "but", "is", "are", "was", "were", "be",
    "been", "being", "have", "has", "had", "do", "does", "did", "will",
    "would", "could", "should", "may", "might", "shall", "can", "need",
    "dare", "ought", "used", "to", "of", "in", "for", "on", "with", "at",
    "by", "from", "as", "into", "through", "during", "before", "after",
    "above", "below", "between", "out", "off", "over", "under", "again",
    "further", "then", "once", "here", "there", "when", "where", "why",
    "how", "all", "each", "every", "both", "few", "more", "most", "other",
    "some", "such", "no", "nor", "not", "only", "own", "same", "so",
    "than", "too", "very", "just", "because", "if", "while", "about",
    "up", "down", "that", "this", "these", "those", "it", "its", "i",
    "me", "my", "we", "our", "you", "your", "he", "him", "his", "she",
    "her", "they", "them", "their", "what", "which", "who", "whom",
}


@dataclass
class KeywordResult:
    """A keyword with relevance metrics."""
    keyword: str
    tf: float = 0.0
    idf: float = 0.0
    tfidf: float = 0.0
    frequency: int = 0


@dataclass
class TextClassification:
    """Classification result for a document."""
    label: str
    confidence: float
    scores: dict[str, float] = field(default_factory=dict)


@dataclass
class TopicCluster:
    """A topic represented by top keywords and scores."""
    topic_id: int
    keywords: list[str] = field(default_factory=list)
    weight: float = 0.0


@dataclass
class ReadabilityScore:
    """Multiple readability metrics."""
    flesch_reading_ease: float = 0.0
    flesch_kincaid_grade: float = 0.0
    gunning_fog: float = 0.0
    coleman_liau: float = 0.0
    smog: float = 0.0
    automated_readability: float = 0.0
    avg_sentence_length: float = 0.0
    avg_word_length: float = 0.0
    syllable_count: int = 0


@dataclass
class SimilarityResult:
    """Similarity between two texts."""
    score: float
    method: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class PlagiarismMatch:
    """A detected plagiarism match."""
    source_text: str
    matched_text: str
    start: int
    end: int
    similarity: float
    source_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> list[str]:
    """Split text into lowercased word tokens."""
    return re.findall(r"[a-zA-Z0-9]+", text.lower())


def _sentences(text: str) -> list[str]:
    """Split text into sentences."""
    parts = re.split(r"[.!?]+", text)
    return [s.strip() for s in parts if s.strip()]


def _count_syllables(word: str) -> int:
    """Estimate syllable count for an English word."""
    word = word.lower().strip()
    if len(word) <= 3:
        return 1
    # Remove trailing silent-e
    if word.endswith("e"):
        word = word[:-1]
    vowels = "aeiouy"
    count = 0
    prev_vowel = False
    for char in word:
        is_vowel = char in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel
    return max(count, 1)


# ---------------------------------------------------------------------------
# Main analyzer class
# ---------------------------------------------------------------------------

class TextAnalyzer:
    """Comprehensive text analysis toolkit."""

    # Built-in category keyword lists for rule-based classification
    _CATEGORY_KEYWORDS: dict[str, list[str]] = {
        "technology": ["software", "hardware", "computer", "algorithm", "data", "ai",
                       "machine", "learning", "network", "internet", "code", "programming"],
        "business": ["market", "revenue", "profit", "stock", "investment", "company",
                     "ceo", "finance", "growth", "strategy", "management", "sales"],
        "sports": ["game", "team", "player", "score", "match", "win", "goal", "league",
                   "championship", "coach", "tournament", "athletic"],
        "health": ["medical", "health", "disease", "treatment", "patient", "doctor",
                   "hospital", "symptom", "diagnosis", "therapy", "clinical", "drug"],
        "science": ["research", "study", "experiment", "hypothesis", "theory", "data",
                    "analysis", "university", "scientist", "discovery", "physics", "biology"],
        "politics": ["government", "election", "vote", "president", "policy", "congress",
                     "law", "political", "party", "campaign", "democrat", "republican"],
        "entertainment": ["movie", "film", "music", "actor", "show", "celebrity",
                          "concert", "album", "award", "director", "release", "star"],
    }

    def __init__(self, custom_stop_words: Optional[set[str]] = None):
        self.stop_words = custom_stop_words or STOP_WORDS

    # ------------------------------------------------------------------
    # Keyword extraction
    # ------------------------------------------------------------------

    def extract_keywords(
        self,
        text: str,
        top_n: int = 10,
        ngram_range: tuple[int, int] = (1, 2),
    ) -> list[KeywordResult]:
        """Extract keywords using TF-IDF-like scoring on a single document."""
        tokens = _tokenize(text)
        tokens = [t for t in tokens if t not in self.stop_words and len(t) > 2]
        if not tokens:
            return []

        # Build n-grams
        ngrams: list[str] = []
        for n in range(ngram_range[0], ngram_range[1] + 1):
            for i in range(len(tokens) - n + 1):
                ngrams.append(" ".join(tokens[i : i + n]))

        freq = Counter(ngrams)
        total = len(ngrams)

        results: list[KeywordResult] = []
        for phrase, count in freq.most_common(top_n * 3):
            tf = count / total
            # Approximate IDF: longer phrases get a small boost
            idf = 1.0 + len(phrase.split()) * 0.3
            score = tf * idf
            results.append(KeywordResult(
                keyword=phrase, tf=tf, idf=idf, tfidf=score, frequency=count
            ))

        results.sort(key=lambda r: r.tfidf, reverse=True)
        return results[:top_n]

    # ------------------------------------------------------------------
    # Text classification
    # ------------------------------------------------------------------

    def classify(
        self,
        text: str,
        categories: Optional[dict[str, list[str]]] = None,
    ) -> TextClassification:
        """Classify text into predefined categories using keyword matching."""
        cat_kw = categories or self._CATEGORY_KEYWORDS
        tokens = set(_tokenize(text))
        scores: dict[str, float] = {}

        for category, keywords in cat_kw.items():
            match_count = sum(1 for kw in keywords if kw in tokens)
            scores[category] = match_count / max(len(keywords), 1)

        if not scores or max(scores.values()) == 0:
            return TextClassification(label="unknown", confidence=0.0, scores=scores)

        best = max(scores, key=lambda k: scores[k])
        total = sum(scores.values())
        confidence = scores[best] / total if total > 0 else 0.0

        return TextClassification(label=best, confidence=confidence, scores=scores)

    # ------------------------------------------------------------------
    # Topic modeling (simple LDA-like clustering)
    # ------------------------------------------------------------------

    def extract_topics(
        self,
        text: str,
        n_topics: int = 3,
        n_words: int = 5,
    ) -> list[TopicCluster]:
        """Extract topics using a simple co-occurrence based approach."""
        sentences = _sentences(text)
        tokens = [_tokenize(s) for s in sentences]
        tokens = [[t for t in sent if t not in self.stop_words and len(t) > 2]
                  for sent in tokens]

        # Build word co-occurrence matrix
        word_freq: Counter[str] = Counter()
        cooccurrence: dict[str, Counter[str]] = {}
        window = 3

        for sent_tokens in tokens:
            for i, word in enumerate(sent_tokens):
                word_freq[word] += 1
                if word not in cooccurrence:
                    cooccurrence[word] = Counter()
                for j in range(max(0, i - window), min(len(sent_tokens), i + window + 1)):
                    if i != j:
                        cooccurrence[word][sent_tokens[j]] += 1

        if not word_freq:
            return []

        # Seed topics from most frequent words, then expand with co-occurrences
        top_words = [w for w, _ in word_freq.most_common(n_topics)]
        topics: list[TopicCluster] = []

        for tid, seed in enumerate(top_words):
            related = cooccurrence.get(seed, Counter())
            topic_words = [seed] + [w for w, _ in related.most_common(n_words - 1)]
            weight = word_freq[seed] / sum(word_freq.values())
            topics.append(TopicCluster(topic_id=tid, keywords=topic_words[:n_words], weight=weight))

        return topics

    # ------------------------------------------------------------------
    # Readability scoring
    # ------------------------------------------------------------------

    def score_readability(self, text: str) -> ReadabilityScore:
        """Compute multiple readability metrics."""
        sentences = _sentences(text)
        tokens = _tokenize(text)
        if not tokens or not sentences:
            return ReadabilityScore()

        num_sentences = len(sentences)
        num_words = len(tokens)
        total_syllables = sum(_count_syllables(w) for w in tokens)
        complex_words = sum(1 for w in tokens if _count_syllables(w) >= 3)

        avg_sentence_length = num_words / num_sentences
        avg_syllables = total_syllables / num_words
        avg_word_length = sum(len(w) for w in tokens) / num_words

        # Flesch Reading Ease
        fre = 206.835 - 1.015 * avg_sentence_length - 84.6 * avg_syllables

        # Flesch-Kincaid Grade Level
        fkg = 0.39 * avg_sentence_length + 11.8 * avg_syllables - 15.59

        # Gunning Fog Index
        fog = 0.4 * (avg_sentence_length + 100 * complex_words / num_words)

        # Coleman-Liau Index
        l = avg_word_length * 100
        s = num_sentences * 100 / num_words
        cli = 0.0588 * l - 0.296 * s - 15.8

        # SMOG Index
        smog = 1.0430 * math.sqrt(complex_words * 30 / num_sentences) + 3.1291

        # Automated Readability Index
        ari = 0.5 * avg_sentence_length + 4.71 * avg_word_length - 21.43

        return ReadabilityScore(
            flesch_reading_ease=round(fre, 2),
            flesch_kincaid_grade=round(fkg, 2),
            gunning_fog=round(fog, 2),
            coleman_liau=round(cli, 2),
            smog=round(smog, 2),
            automated_readability=round(ari, 2),
            avg_sentence_length=round(avg_sentence_length, 2),
            avg_word_length=round(avg_word_length, 2),
            syllable_count=total_syllables,
        )

    # ------------------------------------------------------------------
    # Text similarity
    # ------------------------------------------------------------------

    def similarity(
        self,
        text_a: str,
        text_b: str,
        method: str = "cosine",
    ) -> SimilarityResult:
        """Compute similarity between two texts.

        Methods: cosine, jaccard, overlap.
        """
        if method == "cosine":
            return self._cosine_similarity(text_a, text_b)
        if method == "jaccard":
            return self._jaccard_similarity(text_a, text_b)
        if method == "overlap":
            return self._overlap_similarity(text_a, text_b)
        raise ValueError(f"Unknown similarity method: {method}")

    def _cosine_similarity(self, a: str, b: str) -> SimilarityResult:
        tokens_a = [t for t in _tokenize(a) if t not in self.stop_words]
        tokens_b = [t for t in _tokenize(b) if t not in self.stop_words]
        freq_a = Counter(tokens_a)
        freq_b = Counter(tokens_b)

        all_words = set(freq_a) | set(freq_b)
        dot = sum(freq_a.get(w, 0) * freq_b.get(w, 0) for w in all_words)
        mag_a = math.sqrt(sum(v * v for v in freq_a.values()))
        mag_b = math.sqrt(sum(v * v for v in freq_b.values()))

        score = dot / (mag_a * mag_b) if mag_a and mag_b else 0.0
        return SimilarityResult(score=round(score, 4), method="cosine")

    def _jaccard_similarity(self, a: str, b: str) -> SimilarityResult:
        set_a = set(_tokenize(a)) - self.stop_words
        set_b = set(_tokenize(b)) - self.stop_words
        if not set_a and not set_b:
            return SimilarityResult(score=1.0, method="jaccard")
        intersection = set_a & set_b
        union = set_a | set_b
        score = len(intersection) / len(union) if union else 0.0
        return SimilarityResult(score=round(score, 4), method="jaccard")

    def _overlap_similarity(self, a: str, b: str) -> SimilarityResult:
        set_a = set(_tokenize(a)) - self.stop_words
        set_b = set(_tokenize(b)) - self.stop_words
        if not set_a or not set_b:
            return SimilarityResult(score=0.0, method="overlap")
        intersection = set_a & set_b
        score = len(intersection) / min(len(set_a), len(set_b))
        return SimilarityResult(score=round(score, 4), method="overlap")

    # ------------------------------------------------------------------
    # Plagiarism detection (n-gram fingerprinting)
    # ------------------------------------------------------------------

    def detect_plagiarism(
        self,
        text: str,
        reference_texts: dict[str, str],
        ngram_size: int = 5,
        threshold: float = 0.3,
    ) -> list[PlagiarismMatch]:
        """Detect potential plagiarism by comparing n-gram fingerprints.

        Args:
            text: The text to check.
            reference_texts: Mapping of source_id -> reference text.
            ngram_size: Size of n-grams for fingerprinting.
            threshold: Minimum similarity to report a match.

        Returns:
            List of plagiarism matches above the threshold.
        """
        text_ngrams = self._build_ngram_set(text, ngram_size)
        if not text_ngrams:
            return []

        matches: list[PlagiarismMatch] = []
        text_sentences = _sentences(text)

        for source_id, ref_text in reference_texts.items():
            ref_ngrams = self._build_ngram_set(ref_text, ngram_size)
            if not ref_ngrams:
                continue

            common = text_ngrams & ref_ngrams
            similarity = len(common) / max(len(text_ngrams | ref_ngrams), 1)

            if similarity >= threshold:
                # Find the best matching sentence
                ref_sentences = _sentences(ref_text)
                best_sent_sim = 0.0
                best_text_sent = ""
                best_ref_sent = ""

                for ts in text_sentences:
                    ts_tokens = set(_tokenize(ts)) - self.stop_words
                    for rs in ref_sentences:
                        rs_tokens = set(_tokenize(rs)) - self.stop_words
                        if not ts_tokens or not rs_tokens:
                            continue
                        inter = ts_tokens & rs_tokens
                        union = ts_tokens | rs_tokens
                        s = len(inter) / len(union) if union else 0.0
                        if s > best_sent_sim:
                            best_sent_sim = s
                            best_text_sent = ts
                            best_ref_sent = rs

                start = text.find(best_text_sent) if best_text_sent else 0
                end = start + len(best_text_sent) if best_text_sent else 0

                matches.append(PlagiarismMatch(
                    source_text=best_ref_sent,
                    matched_text=best_text_sent,
                    start=start,
                    end=end,
                    similarity=round(similarity, 4),
                    source_id=source_id,
                ))

        matches.sort(key=lambda m: m.similarity, reverse=True)
        return matches

    def _build_ngram_set(self, text: str, n: int) -> set[tuple[str, ...]]:
        tokens = [t for t in _tokenize(text) if t not in self.stop_words]
        return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}
