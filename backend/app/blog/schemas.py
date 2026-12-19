"""Validated contracts exchanged between blog graph nodes.

State itself is plain JSON-safe dictionaries for checkpointing. Every node
validates its input with these models, so a malformed LLM response never leaks
into persistence or the UI.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Tone = Literal["analytical", "conversational", "authoritative", "practical", "storytelling"]
ResearchMode = Literal["auto", "always", "never"]
ImageMode = Literal["auto", "always", "never"]
ImagePolicy = Literal["none", "cover", "inline", "cover_and_inline"]
GenerationMode = Literal["research", "direct"]

DEFAULT_IMAGE_SIZE = "1024x1024"
_IMAGE_ASPECT_SIZES = {
    "16:9": "1344x768",
    "9:16": "768x1344",
    "1:1": DEFAULT_IMAGE_SIZE,
}
_SUPPORTED_IMAGE_SIZES = {
    DEFAULT_IMAGE_SIZE,
    "768x768",
    "512x512",
    "256x256",
    "1792x1024",
    "1024x1792",
    "1536x1024",
    "1024x1536",
    "1344x768",
    "768x1344",
    "1216x832",
    "832x1216",
}


def normalize_image_size(value: str | None) -> str:
    """Map aspect ratios and unknown values to a provider-safe pixel size."""

    if not value:
        return DEFAULT_IMAGE_SIZE
    cleaned = value.strip().lower()
    if cleaned in _IMAGE_ASPECT_SIZES:
        return _IMAGE_ASPECT_SIZES[cleaned]
    if cleaned in _SUPPORTED_IMAGE_SIZES:
        return cleaned
    return DEFAULT_IMAGE_SIZE


def normalize_slug(value: str) -> str:
    """Lowercase, hyphenate, and bound a slug to the database column length."""

    cleaned = "".join(char.lower() if char.isalnum() else "-" for char in value.strip())
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned.strip("-")[:80] or "untitled"


class BlogBrief(BaseModel):
    """What the user asked for, independent of the topic wording."""

    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=3, max_length=500)
    audience: str = Field(default="business and data leaders", max_length=200)
    tone: Tone = "analytical"
    target_word_count: int = Field(default=1200, ge=300, le=10_000)
    language: str = Field(default="en", min_length=2, max_length=10)
    keywords: list[str] = Field(default_factory=list, max_length=12)
    must_include: list[str] = Field(default_factory=list, max_length=12)
    must_avoid: list[str] = Field(default_factory=list, max_length=12)
    research_mode: ResearchMode = "auto"
    image_mode: ImageMode = "auto"

    @field_validator("keywords", "must_include", "must_avoid")
    @classmethod
    def _clean_list(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            item = " ".join(value.split()).strip()[:120]
            if item and item.lower() not in {entry.lower() for entry in cleaned}:
                cleaned.append(item)
        return cleaned


class RouterDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: GenerationMode
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    reason: str = Field(min_length=3, max_length=400)
    search_intent: str = Field(default="", max_length=300)
    recency_required: bool = False


class QueryPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[str] = Field(min_length=1, max_length=8)
    intent: str = Field(default="", max_length=300)
    recency_required: bool = False

    @field_validator("queries")
    @classmethod
    def _clean_queries(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            item = " ".join(value.split()).strip()
            if item and item.lower() not in {entry.lower() for entry in cleaned}:
                cleaned.append(item[:200])
        if not cleaned:
            raise ValueError("At least one search query is required.")
        return cleaned


class KeyFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement: str = Field(min_length=3, max_length=600)
    source_ids: list[str] = Field(default_factory=list, max_length=6)
    confidence: Literal["high", "medium", "low"] = "medium"


class SourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=20)
    url: str = Field(min_length=8, max_length=2000)
    title: str = Field(default="", max_length=300)
    domain: str = Field(default="", max_length=200)
    snippet: str = Field(default="", max_length=1500)
    published_at: str | None = Field(default=None, max_length=40)
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    credibility: Literal["high", "medium", "low"] = "medium"
    used_in_sections: list[str] = Field(default_factory=list, max_length=40)

    @field_validator("url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        parsed = urlparse(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Source URLs must be absolute http(s) URLs.")
        return value.strip()

    @model_validator(mode="after")
    def _domain_default(self) -> SourceRecord:
        if not self.domain:
            self.domain = (urlparse(self.url).netloc or "").removeprefix("www.")
        return self


class ResearchBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[str] = Field(default_factory=list, max_length=10)
    summary: str = Field(default="", max_length=4000)
    key_facts: list[KeyFact] = Field(default_factory=list, max_length=30)
    sources: list[SourceRecord] = Field(default_factory=list, max_length=20)
    gaps: list[str] = Field(default_factory=list, max_length=10)

    def source_map(self) -> dict[str, SourceRecord]:
        return {source.id: source for source in self.sources}


class SectionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=80)
    heading: str = Field(min_length=2, max_length=200)
    purpose: str = Field(default="", max_length=500)
    target_words: int = Field(default=200, ge=60, le=1500)
    key_points: list[str] = Field(default_factory=list, max_length=10)
    must_cite: bool = False
    requires_image: bool = False
    image_intent: str | None = Field(default=None, max_length=400)


class BlogPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    slug: str = Field(default="untitled", max_length=80)
    angle: str = Field(default="", max_length=500)
    thesis: str = Field(default="", max_length=800)
    audience: str = Field(default="business readers", max_length=200)
    tone: str = Field(default="analytical", max_length=40)
    language: str = Field(default="en", max_length=10)
    target_word_count: int = Field(default=1200, ge=300, le=10_000)
    sections: list[SectionPlan] = Field(min_length=3, max_length=20)
    seo_keywords: list[str] = Field(default_factory=list, max_length=12)
    meta_description: str = Field(default="", max_length=320)
    image_required: bool = False
    image_policy: ImagePolicy = "none"

    @field_validator("slug")
    @classmethod
    def _slug(cls, value: str) -> str:
        return normalize_slug(value)

    @model_validator(mode="after")
    def _coherent_plan(self) -> BlogPlan:
        seen: set[str] = set()
        for section in self.sections:
            if section.id in seen:
                raise ValueError(f"Duplicate section id: {section.id}")
            seen.add(section.id)
        total = sum(section.target_words for section in self.sections)
        if total <= 0:
            raise ValueError("The plan has no word budget.")
        if self.image_policy == "none":
            self.image_required = False
            for section in self.sections:
                section.requires_image = False
        elif self.image_policy in {"cover", "cover_and_inline"}:
            self.image_required = True
        return self


class SectionTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section: SectionPlan
    order: int = Field(ge=0)
    brief: BlogBrief
    plan_digest: str = ""
    research_digest: str = ""
    style_guide: str = ""
    previous_summary: str | None = None
    next_summary: str | None = None


class CitationUse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=20)
    claim: str = Field(default="", max_length=500)


class SectionDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: str = Field(min_length=1, max_length=80)
    heading: str = Field(min_length=2, max_length=200)
    markdown: str = Field(min_length=20)
    citations: list[CitationUse] = Field(default_factory=list, max_length=40)
    word_count: int = Field(default=0, ge=0)
    image_anchor: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _count_words(self) -> SectionDraft:
        if self.word_count == 0:
            self.word_count = len(self.markdown.split())
        return self


class MergedDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    markdown: str = Field(min_length=50)
    section_ids: list[str] = Field(default_factory=list)
    transition_notes: list[str] = Field(default_factory=list)


class QualityIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=60)
    severity: Literal["blocking", "warning"] = "warning"
    message: str = Field(min_length=3, max_length=400)
    section_id: str | None = None


class QualityReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool = True
    score: float = Field(default=0.8, ge=0.0, le=1.0)
    issues: list[QualityIssue] = Field(default_factory=list, max_length=30)
    required_revisions: list[str] = Field(default_factory=list, max_length=10)

    def blocking_section_ids(self) -> list[str]:
        return sorted(
            {
                issue.section_id
                for issue in self.issues
                if issue.severity == "blocking" and issue.section_id
            }
        )


class LinkSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=160)
    url: str = Field(min_length=8, max_length=2000)
    reason: str = Field(default="", max_length=300)


class SeoMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(default="untitled", max_length=80)
    meta_title: str = Field(default="", max_length=200)
    meta_description: str = Field(default="", max_length=320)
    keywords: list[str] = Field(default_factory=list, max_length=15)
    headings: list[str] = Field(default_factory=list, max_length=30)
    outbound_links: list[LinkSuggestion] = Field(default_factory=list, max_length=20)
    internal_links: list[LinkSuggestion] = Field(default_factory=list, max_length=10)

    @field_validator("slug")
    @classmethod
    def _slug(cls, value: str) -> str:
        return normalize_slug(value)


class ImageSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=40)
    role: Literal["cover", "inline"] = "inline"
    section_id: str | None = Field(default=None, max_length=80)
    anchor: str | None = Field(default=None, max_length=200)
    prompt: str = Field(min_length=10, max_length=1200)
    negative_prompt: str | None = Field(default=None, max_length=600)
    alt_text: str = Field(default="", max_length=300)
    caption: str = Field(default="", max_length=300)
    size: str = Field(default="1024x1024", max_length=30)
    style: str = Field(default="editorial illustration", max_length=120)

    @field_validator("size")
    @classmethod
    def _size(cls, value: str) -> str:
        return normalize_image_size(value)


class ImagePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    required: bool = False
    rationale: str = Field(default="", max_length=800)
    images: list[ImageSpec] = Field(default_factory=list, max_length=6)


class GeneratedImage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spec_id: str
    role: Literal["cover", "inline"] = "inline"
    section_id: str | None = None
    anchor: str | None = None
    alt_text: str = ""
    caption: str = ""
    provider: str = "euri"
    model: str = ""
    size: str = "1024x1024"
    storage_path: str | None = None
    width: int | None = None
    height: int | None = None
    bytes: int | None = None
    status: Literal["ready", "failed"] = "ready"
    error: str | None = None
    image_id: str | None = None

    @field_validator("size")
    @classmethod
    def _size(cls, value: str) -> str:
        return normalize_image_size(value)


class TocEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: int = Field(ge=1, le=3)
    heading: str
    anchor: str


class FinalBlog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    slug: str = "untitled"
    markdown: str
    word_count: int = 0
    reading_time_minutes: int = 1
    toc: list[TocEntry] = Field(default_factory=list)
    sources: list[SourceRecord] = Field(default_factory=list)
    images: list[GeneratedImage] = Field(default_factory=list)
    seo: SeoMetadata = Field(default_factory=SeoMetadata)
    meta_description: str = ""
    mode: GenerationMode = "direct"
    warnings: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def _derive_counts(self) -> FinalBlog:
        if self.word_count == 0:
            self.word_count = len(self.markdown.split())
        if self.reading_time_minutes <= 1 and self.word_count > 0:
            self.reading_time_minutes = max(1, round(self.word_count / 220))
        if not self.meta_description:
            self.meta_description = self.seo.meta_description or self.markdown[:200]
        return self
