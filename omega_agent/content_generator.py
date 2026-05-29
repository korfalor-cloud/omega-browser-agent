"""
Content generation module with template-based generation, AI-powered writing,
SEO optimization, content rewriting, summary generation, and headline generation.
"""

import logging
import re
import textwrap
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class GeneratedContent:
    """Output of a content generation call."""
    title: str = ""
    body: str = ""
    meta_description: str = ""
    keywords: list[str] = field(default_factory=list)
    word_count: int = 0
    seo_score: float = 0.0
    readability_score: float = 0.0
    content_type: str = ""


@dataclass
class SEOReport:
    """SEO analysis report for content."""
    score: float = 0.0
    keyword_density: dict[str, float] = field(default_factory=dict)
    title_length_ok: bool = False
    meta_description_ok: bool = False
    has_headings: bool = False
    has_images: bool = False
    word_count_ok: bool = False
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


@dataclass
class HeadlineCandidate:
    """A candidate headline with scoring."""
    text: str
    score: float = 0.0
    word_count: int = 0
    char_count: int = 0
    has_number: bool = False
    has_power_word: bool = False
    sentiment: str = "neutral"


# ---------------------------------------------------------------------------
# Template engine
# ---------------------------------------------------------------------------

class TemplateEngine:
    """Simple template-based content generation."""

    _BUILTIN_TEMPLATES: dict[str, str] = {
        "blog_post": textwrap.dedent("""\
            # {title}

            {introduction}

            ## {section_1_title}

            {section_1_body}

            ## {section_2_title}

            {section_2_body}

            ## {section_3_title}

            {section_3_body}

            ## Conclusion

            {conclusion}
        """),
        "product_description": textwrap.dedent("""\
            # {product_name}

            **Price:** {price}

            {description}

            ## Key Features

            {features}

            ## Specifications

            {specifications}
        """),
        "email": textwrap.dedent("""\
            Subject: {subject}

            {greeting},

            {body}

            {closing},
            {sender_name}
        """),
        "press_release": textwrap.dedent("""\
            # {headline}

            **{location} -- {date}**

            {lead_paragraph}

            {body_paragraphs}

            **About {company}**

            {company_boilerplate}

            **Contact:**
            {contact_name} | {contact_email} | {contact_phone}
        """),
        "social_post": textwrap.dedent("""\
            {hook}

            {body}

            {call_to_action}

            {hashtags}
        """),
        "faq": textwrap.dedent("""\
            # {title}

            {faq_entries}
        """),
    }

    def __init__(self, custom_templates: Optional[dict[str, str]] = None):
        self.templates = dict(self._BUILTIN_TEMPLATES)
        if custom_templates:
            self.templates.update(custom_templates)

    def render(self, template_name: str, variables: dict[str, str]) -> str:
        template = self.templates.get(template_name)
        if template is None:
            raise ValueError(f"Template '{template_name}' not found")
        return template.format(**variables)

    def list_templates(self) -> list[str]:
        return list(self.templates.keys())

    def add_template(self, name: str, template: str) -> None:
        self.templates[name] = template


# ---------------------------------------------------------------------------
# SEO optimizer
# ---------------------------------------------------------------------------

class SEOOptimizer:
    """Analyze and optimize content for search engines."""

    IDEAL_TITLE_LENGTH = (50, 60)
    IDEAL_META_LENGTH = (150, 160)
    IDEAL_WORD_COUNT = (300, 2500)
    IDEAL_KEYWORD_DENSITY = (1.0, 3.0)  # percent

    def analyze(
        self,
        content: str,
        title: str = "",
        meta_description: str = "",
        target_keywords: Optional[list[str]] = None,
    ) -> SEOReport:
        """Analyze content for SEO quality."""
        report = SEOReport()
        issues: list[str] = []
        suggestions: list[str] = []

        # Title check
        title_len = len(title)
        report.title_length_ok = self.IDEAL_TITLE_LENGTH[0] <= title_len <= self.IDEAL_TITLE_LENGTH[1]
        if not report.title_length_ok and title:
            if title_len < self.IDEAL_TITLE_LENGTH[0]:
                issues.append(f"Title too short ({title_len} chars, aim for 50-60)")
            else:
                issues.append(f"Title too long ({title_len} chars, aim for 50-60)")

        # Meta description check
        meta_len = len(meta_description)
        report.meta_description_ok = self.IDEAL_META_LENGTH[0] <= meta_len <= self.IDEAL_META_LENGTH[1]
        if not report.meta_description_ok and meta_description:
            issues.append(f"Meta description length {meta_len} (aim for 150-160)")

        # Word count
        words = content.split()
        word_count = len(words)
        report.word_count_ok = self.IDEAL_WORD_COUNT[0] <= word_count <= self.IDEAL_WORD_COUNT[1]
        if not report.word_count_ok:
            if word_count < self.IDEAL_WORD_COUNT[0]:
                issues.append(f"Content too short ({word_count} words, aim for 300+)")
            suggestions.append("Consider expanding content for better coverage")

        # Headings
        report.has_headings = bool(re.search(r"^#{1,6}\s", content, re.MULTILINE))
        if not report.has_headings:
            issues.append("No headings found -- add H2/H3 structure")

        # Keyword density
        if target_keywords:
            content_lower = content.lower()
            total_words = max(len(content_lower.split()), 1)
            for kw in target_keywords:
                count = content_lower.count(kw.lower())
                density = (count * len(kw.split()) / total_words) * 100
                report.keyword_density[kw] = round(density, 2)
                if density < self.IDEAL_KEYWORD_DENSITY[0]:
                    suggestions.append(f"Keyword '{kw}' density too low ({density:.1f}%)")
                elif density > self.IDEAL_KEYWORD_DENSITY[1]:
                    issues.append(f"Keyword '{kw}' density too high ({density:.1f}%) -- possible keyword stuffing")

            # Check keyword in title
            if title and target_keywords:
                title_lower = title.lower()
                if not any(kw.lower() in title_lower for kw in target_keywords):
                    issues.append("Primary keyword not in title")

            # Check keyword in first paragraph
            first_para = content.split("\n\n")[0].lower() if content else ""
            if target_keywords and not any(kw.lower() in first_para for kw in target_keywords):
                suggestions.append("Include primary keyword in the first paragraph")

        # Score
        score = 100.0
        score -= len(issues) * 10
        score -= len(suggestions) * 3
        report.score = max(0.0, min(100.0, score))
        report.issues = issues
        report.suggestions = suggestions
        return report

    def optimize(
        self,
        content: str,
        target_keywords: list[str],
        title: str = "",
    ) -> GeneratedContent:
        """Generate SEO-optimized version of content."""
        report = self.analyze(content, title, target_keywords=target_keywords)

        optimized_title = title
        if title and target_keywords:
            primary = target_keywords[0]
            if primary.lower() not in title.lower():
                optimized_title = f"{primary}: {title}"

        # Generate meta description from first meaningful sentence
        sentences = [s.strip() for s in re.split(r"[.!?]", content) if len(s.strip()) > 30]
        meta = sentences[0][:160] if sentences else ""

        return GeneratedContent(
            title=optimized_title,
            body=content,
            meta_description=meta,
            keywords=target_keywords,
            word_count=len(content.split()),
            seo_score=report.score,
        )


# ---------------------------------------------------------------------------
# Content rewriter
# ---------------------------------------------------------------------------

class ContentRewriter:
    """Rewrite and transform existing content."""

    # Simple synonym map for demonstration
    _SYNONYMS: dict[str, list[str]] = {
        "good": ["excellent", "great", "outstanding", "superb", "fine"],
        "bad": ["poor", "terrible", "awful", "dreadful", "subpar"],
        "big": ["large", "substantial", "enormous", "massive", "sizable"],
        "small": ["tiny", "compact", "miniature", "modest", "slight"],
        "important": ["crucial", "vital", "essential", "significant", "critical"],
        "show": ["demonstrate", "reveal", "display", "illustrate", "exhibit"],
        "help": ["assist", "aid", "support", "facilitate", "enable"],
        "use": ["utilize", "employ", "leverage", "apply", "harness"],
        "make": ["create", "produce", "generate", "construct", "develop"],
        "get": ["obtain", "acquire", "receive", "secure", "gain"],
    }

    def synonym_replace(self, text: str, intensity: float = 0.3) -> str:
        """Replace words with synonyms at the given intensity (0-1)."""
        import random
        words = text.split()
        new_words = []
        for word in words:
            lower = word.lower().strip(".,!?;:")
            if lower in self._SYNONYMS and random.random() < intensity:
                replacement = random.choice(self._SYNONYMS[lower])
                # Preserve original capitalization
                if word[0].isupper():
                    replacement = replacement.capitalize()
                # Preserve trailing punctuation
                trailing = word[len(word.rstrip(".,!?;:")):]
                new_words.append(replacement + trailing)
            else:
                new_words.append(word)
        return " ".join(new_words)

    def formalize(self, text: str) -> str:
        """Make text more formal."""
        replacements = [
            (r"\bcan't\b", "cannot"),
            (r"\bwon't\b", "will not"),
            (r"\bdon't\b", "do not"),
            (r"\bdoesn't\b", "does not"),
            (r"\bisn't\b", "is not"),
            (r"\baren't\b", "are not"),
            (r"\bwasn't\b", "was not"),
            (r"\bweren't\b", "were not"),
            (r"\bhasn't\b", "has not"),
            (r"\bhaven't\b", "have not"),
            (r"\bhadn't\b", "had not"),
            (r"\bwouldn't\b", "would not"),
            (r"\bshouldn't\b", "should not"),
            (r"\bcouldn't\b", "could not"),
            (r"\bkinda\b", "somewhat"),
            (r"\bgonna\b", "going to"),
            (r"\bwanna\b", "want to"),
            (r"\bgotta\b", "must"),
            (r"\bguys\b", "individuals"),
            (r"\bstuff\b", "materials"),
            (r"\bthing\b", "element"),
            (r"\bthings\b", "elements"),
        ]
        result = text
        for pattern, replacement in replacements:
            result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
        return result

    def casualize(self, text: str) -> str:
        """Make text more casual."""
        replacements = [
            (r"\bcannot\b", "can't"),
            (r"\bwill not\b", "won't"),
            (r"\bdo not\b", "don't"),
            (r"\bdoes not\b", "doesn't"),
            (r"\bis not\b", "isn't"),
            (r"\bare not\b", "aren't"),
            (r"\bindividuals\b", "guys"),
            (r"\btherefore\b", "so"),
            (r"\bhowever\b", "but"),
            (r"\badditionally\b", "also"),
            (r"\bfurthermore\b", "plus"),
            (r"\bregarding\b", "about"),
            (r"\butilize\b", "use"),
        ]
        result = text
        for pattern, replacement in replacements:
            result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
        return result

    def change_perspective(self, text: str, target_pov: str) -> str:
        """Rewrite text from a different point of view.

        target_pov: 'first', 'second', or 'third'
        """
        if target_pov == "first":
            text = re.sub(r"\byou\b", "I", text, flags=re.IGNORECASE)
            text = re.sub(r"\byour\b", "my", text, flags=re.IGNORECASE)
        elif target_pov == "second":
            text = re.sub(r"\bI\b", "you", text)
            text = re.sub(r"\bmy\b", "your", text, flags=re.IGNORECASE)
            text = re.sub(r"\bour\b", "your", text, flags=re.IGNORECASE)
        return text

    def adjust_length(self, text: str, target_words: int, tolerance: float = 0.1) -> str:
        """Trim or pad content to approximate target word count."""
        words = text.split()
        current = len(words)
        low = int(target_words * (1 - tolerance))
        high = int(target_words * (1 + tolerance))

        if current <= high and current >= low:
            return text

        if current > high:
            # Trim: remove sentences from the end until within range
            sentences = re.split(r"(?<=[.!?])\s+", text)
            result = []
            count = 0
            for sent in sentences:
                sent_words = len(sent.split())
                if count + sent_words > high:
                    break
                result.append(sent)
                count += sent_words
            return " ".join(result)

        # Pad: repeat key sentences
        sentences = re.split(r"(?<=[.!?])\s+", text)
        padded = text
        while len(padded.split()) < low:
            for sent in sentences:
                padded += " " + sent
                if len(padded.split()) >= low:
                    break
        return padded


# ---------------------------------------------------------------------------
# Summary generator
# ---------------------------------------------------------------------------

class SummaryGenerator:
    """Generate summaries of text using extractive methods."""

    def summarize(
        self,
        text: str,
        max_sentences: int = 3,
        method: str = "frequency",
    ) -> str:
        """Generate a summary using sentence scoring."""
        sentences = re.split(r"(?<=[.!?])\s+", text)
        if len(sentences) <= max_sentences:
            return text

        if method == "frequency":
            scores = self._frequency_scores(sentences)
        elif method == "position":
            scores = self._position_scores(sentences)
        else:
            scores = self._frequency_scores(sentences)

        ranked = sorted(range(len(sentences)), key=lambda i: scores[i], reverse=True)
        top_indices = sorted(ranked[:max_sentences])
        return " ".join(sentences[i] for i in top_indices)

    def _frequency_scores(self, sentences: list[str]) -> list[float]:
        """Score sentences by word frequency."""
        words = re.findall(r"[a-zA-Z]+", " ".join(sentences).lower())
        freq: dict[str, int] = {}
        for w in words:
            if len(w) > 2:
                freq[w] = freq.get(w, 0) + 1

        scores = []
        for sent in sentences:
            sent_words = re.findall(r"[a-zA-Z]+", sent.lower())
            score = sum(freq.get(w, 0) for w in sent_words if len(w) > 2)
            scores.append(score / max(len(sent_words), 1))
        return scores

    def _position_scores(self, sentences: list[str]) -> list[float]:
        """Score sentences by position (first and last get higher scores)."""
        n = len(sentences)
        scores = []
        for i in range(n):
            if i == 0:
                scores.append(1.0)
            elif i == n - 1:
                scores.append(0.8)
            elif i < n * 0.3:
                scores.append(0.6)
            else:
                scores.append(0.3)
        return scores


# ---------------------------------------------------------------------------
# Headline generator
# ---------------------------------------------------------------------------

class HeadlineGenerator:
    """Generate and score headline candidates."""

    _POWER_WORDS: set[str] = {
        "ultimate", "essential", "proven", "secret", "powerful", "incredible",
        "amazing", "surprising", "unbelievable", "stunning", "critical",
        "must", "free", "new", "best", "how", "why", "top", "easy",
        "simple", "quick", "guaranteed", "exclusive", "revealed",
    }

    _HEADLINE_TEMPLATES: list[str] = [
        "{number} Ways to {action} Without {pain_point}",
        "How to {action} in {timeframe}",
        "The Ultimate Guide to {topic}",
        "Why {topic} is the Key to {benefit}",
        "{number} {topic} Mistakes You're Making Right Now",
        "What Nobody Tells You About {topic}",
        "How {subject} {action} and What You Can Learn",
        "The {adjective} Truth About {topic}",
    ]

    def generate(
        self,
        topic: str,
        n: int = 5,
        style: str = "general",
    ) -> list[HeadlineCandidate]:
        """Generate headline candidates for a topic."""
        templates = self._get_templates(style)
        candidates: list[HeadlineCandidate] = []

        subject = topic.split()[0].capitalize() if topic.split() else topic.capitalize()

        for tmpl in templates:
            headline = tmpl.format(
                topic=topic,
                subject=subject,
                number="10",
                action=f"master {topic}",
                pain_point="the hassle",
                timeframe="30 days",
                benefit="success",
                adjective="surprising",
            )
            candidate = self.score_headline(headline)
            candidates.append(candidate)

        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates[:n]

    def score_headline(self, headline: str) -> HeadlineCandidate:
        """Score a headline on multiple dimensions."""
        words = headline.split()
        word_count = len(words)
        char_count = len(headline)

        has_number = bool(re.search(r"\d", headline))
        lower = headline.lower()
        has_power_word = any(pw in lower for pw in self._POWER_WORDS)

        score = 50.0  # base

        # Length scoring (ideal: 6-12 words, 40-60 chars)
        if 6 <= word_count <= 12:
            score += 15
        elif word_count < 4 or word_count > 16:
            score -= 10

        if 40 <= char_count <= 60:
            score += 10
        elif char_count > 70:
            score -= 5

        # Number bonus
        if has_number:
            score += 10

        # Power word bonus
        if has_power_word:
            score += 10

        # Question bonus
        if headline.strip().endswith("?"):
            score += 5

        # How-to bonus
        if lower.startswith("how"):
            score += 5

        sentiment = "neutral"
        if any(w in lower for w in ["best", "amazing", "incredible", "great"]):
            sentiment = "positive"
        elif any(w in lower for w in ["worst", "terrible", "avoid", "mistake"]):
            sentiment = "negative"

        return HeadlineCandidate(
            text=headline,
            score=min(100.0, max(0.0, score)),
            word_count=word_count,
            char_count=char_count,
            has_number=has_number,
            has_power_word=has_power_word,
            sentiment=sentiment,
        )

    def _get_templates(self, style: str) -> list[str]:
        if style == "list":
            return [t for t in self._HEADLINE_TEMPLATES if "{number}" in t]
        if style == "how-to":
            return [t for t in self._HEADLINE_TEMPLATES if "How" in t]
        return self._HEADLINE_TEMPLATES


# ---------------------------------------------------------------------------
# Main content generator
# ---------------------------------------------------------------------------

class ContentGenerator:
    """Unified content generation interface."""

    def __init__(
        self,
        templates: Optional[dict[str, str]] = None,
        api_key: Optional[str] = None,
    ):
        self.template_engine = TemplateEngine(templates)
        self.seo_optimizer = SEOOptimizer()
        self.rewriter = ContentRewriter()
        self.summarizer = SummaryGenerator()
        self.headline_gen = HeadlineGenerator()
        self._api_key = api_key

    # ------------------------------------------------------------------
    # Template-based generation
    # ------------------------------------------------------------------

    def generate_from_template(
        self,
        template_name: str,
        variables: dict[str, str],
    ) -> GeneratedContent:
        """Generate content from a named template."""
        body = self.template_engine.render(template_name, variables)
        title = variables.get("title", variables.get("headline", ""))
        return GeneratedContent(
            title=title,
            body=body,
            word_count=len(body.split()),
            content_type=template_name,
        )

    # ------------------------------------------------------------------
    # AI-powered writing (structural placeholder)
    # ------------------------------------------------------------------

    def generate_ai_content(
        self,
        prompt: str,
        content_type: str = "article",
        max_words: int = 500,
        tone: str = "professional",
        target_keywords: Optional[list[str]] = None,
    ) -> GeneratedContent:
        """Generate content using an AI/LLM backend.

        This is a structural placeholder. In production, wire this to an
        LLM API (OpenAI, Anthropic, etc.).
        """
        logger.info(
            "AI content generation: type=%s, tone=%s, max_words=%d",
            content_type, tone, max_words,
        )

        # Placeholder: construct a prompt and call the LLM
        system_prompt = self._build_system_prompt(content_type, tone, target_keywords)
        full_prompt = f"{system_prompt}\n\nUser request: {prompt}"

        # In production: response = call_llm(full_prompt, max_tokens=max_words)
        body = f"[AI-generated {content_type} would appear here]\n\nPrompt: {prompt}"

        return GeneratedContent(
            title=f"Generated {content_type.title()}",
            body=body,
            keywords=target_keywords or [],
            word_count=len(body.split()),
            content_type=content_type,
        )

    # ------------------------------------------------------------------
    # SEO optimization
    # ------------------------------------------------------------------

    def optimize_for_seo(
        self,
        content: str,
        title: str = "",
        meta_description: str = "",
        target_keywords: Optional[list[str]] = None,
    ) -> tuple[GeneratedContent, SEOReport]:
        """Analyze and optimize content for SEO."""
        report = self.seo_optimizer.analyze(content, title, meta_description, target_keywords)
        optimized = self.seo_optimizer.optimize(content, target_keywords or [], title)
        return optimized, report

    # ------------------------------------------------------------------
    # Content rewriting
    # ------------------------------------------------------------------

    def rewrite(
        self,
        content: str,
        style: str = "synonym",
        intensity: float = 0.3,
        target_words: Optional[int] = None,
    ) -> str:
        """Rewrite content in a different style.

        Styles: synonym, formal, casual, shorten, expand.
        """
        if style == "synonym":
            result = self.rewriter.synonym_replace(content, intensity)
        elif style == "formal":
            result = self.rewriter.formalize(content)
        elif style == "casual":
            result = self.rewriter.casualize(content)
        elif style == "shorten":
            target = target_words or max(50, len(content.split()) // 2)
            result = self.rewriter.adjust_length(content, target, tolerance=0.15)
        elif style == "expand":
            target = target_words or len(content.split()) * 2
            result = self.rewriter.adjust_length(content, target, tolerance=0.15)
        else:
            result = content

        if target_words and style not in ("shorten", "expand"):
            result = self.rewriter.adjust_length(result, target_words)

        return result

    def change_perspective(self, content: str, target_pov: str) -> str:
        """Rewrite from a different point of view."""
        return self.rewriter.change_perspective(content, target_pov)

    # ------------------------------------------------------------------
    # Summary generation
    # ------------------------------------------------------------------

    def summarize(
        self,
        content: str,
        max_sentences: int = 3,
        method: str = "frequency",
    ) -> str:
        """Generate a summary of the content."""
        return self.summarizer.summarize(content, max_sentences, method)

    # ------------------------------------------------------------------
    # Headline generation
    # ------------------------------------------------------------------

    def generate_headlines(
        self,
        topic: str,
        n: int = 5,
        style: str = "general",
    ) -> list[HeadlineCandidate]:
        """Generate headline candidates."""
        return self.headline_gen.generate(topic, n, style)

    def score_headline(self, headline: str) -> HeadlineCandidate:
        """Score a single headline."""
        return self.headline_gen.score_headline(headline)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_system_prompt(
        content_type: str,
        tone: str,
        keywords: Optional[list[str]] = None,
    ) -> str:
        parts = [
            f"You are an expert {content_type} writer.",
            f"Write in a {tone} tone.",
            "Use clear structure with headings and short paragraphs.",
        ]
        if keywords:
            parts.append(f"Incorporate these keywords naturally: {', '.join(keywords)}")
        return " ".join(parts)
