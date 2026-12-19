"""Reusable fakes for full-graph blog tests.

Nothing in this module touches Euri, Tavily, the filesystem, or a real
database. Models return canned structured objects, search returns fixed
results, images are tiny in-memory PNGs, and persistence uses in-memory
SQLite.
"""

from __future__ import annotations

import io
import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from app.blog.nodes import BlogRuntime, Thought
from app.blog.schemas import BlogPlan, GeneratedImage
from app.blog.tools.images import ImageRender
from app.blog.tools.tavily import TavilyQueryEvent, TavilyResult
from app.config.settings import Settings
from app.db.base import Base
from app.db.models import Project
from app.db.repositories.conversations import ConversationRepository
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

OWNER = UUID("11111111-1111-4111-8111-111111111111")


class FakeRunnable:
    """One structured-output runnable that replays a canned outcome."""

    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.calls: list[Any] = []

    def invoke(self, messages: Any) -> Any:
        self.calls.append(messages)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        if callable(self.outcome):
            return self.outcome(messages)
        return self.outcome


class FakeChatModel:
    """Structured-output model driven by a per-schema outcome table.

    Values may be model instances, plain dicts, callables of the messages, or
    exceptions (which simulate an unavailable model and exercise fallbacks).
    """

    model_name = "fake-blog"

    def __init__(self, outcomes: dict[str, Any] | None = None) -> None:
        self.outcomes = dict(outcomes or {})
        self.calls: list[str] = []
        self.runnables: list[FakeRunnable] = []

    def set(self, schema_name: str, outcome: Any) -> None:
        self.outcomes[schema_name] = outcome

    def with_structured_output(
        self, schema: type[Any], *, method: str, include_raw: bool
    ) -> FakeRunnable:
        name = schema.__name__
        self.calls.append(name)
        outcome = self.outcomes.get(name, RuntimeError(f"no outcome for {name}"))
        runnable = FakeRunnable(outcome)
        self.runnables.append(runnable)
        return runnable

    def invoke(self, messages: Any) -> Any:
        from types import SimpleNamespace

        return SimpleNamespace(content="{}", usage_metadata=None, response_metadata={})


class FakeTavily:
    """Fixed web results with a call counter for cache assertions."""

    def __init__(
        self, results: list[TavilyResult] | None = None, *, available: bool = True
    ) -> None:
        self.available = available
        self.results = results if results is not None else default_results()
        self.calls: list[str] = []

    def search(self, query: str) -> list[TavilyResult]:
        self.calls.append(query)
        return list(self.results)

    def search_many(self, queries: Any) -> list[TavilyResult]:
        seen: set[str] = set()
        merged: list[TavilyResult] = []
        for query in queries:
            for result in self.search(query):
                if result.url not in seen:
                    seen.add(result.url)
                    merged.append(result)
        return merged

    def search_many_stream(self, queries: Any) -> Any:
        for query in queries:
            yield TavilyQueryEvent(query=query, status="started")
        yield TavilyQueryEvent(
            query=next(iter(queries), ""),
            status="completed",
            results=tuple(self.search_many(queries)),
        )


def default_results() -> list[TavilyResult]:
    return [
        TavilyResult(
            title="Revenue Data Quality Report",
            url="https://example.com/data-quality",
            content="Reliable records help revenue teams forecast accurately and act quickly.",
            score=0.91,
        ),
        TavilyResult(
            title="A Guide to Clean CRM Data",
            url="https://example.org/crm-cleaning",
            content="Deduplication and ownership rules keep pipelines trustworthy over time.",
            score=0.84,
        ),
        TavilyResult(
            title="Operational Metrics That Matter",
            url="https://example.net/metrics",
            content="Track freshness and completeness before adding more reporting layers.",
            score=0.77,
        ),
    ]


class FakeImageProvider:
    """Returns a tiny valid PNG, or a failed render when asked."""

    def __init__(self, *, fail: bool = False, available: bool = True) -> None:
        self._available = available
        self.fail = fail
        self.calls: list[str] = []

    @property
    def available(self) -> bool:
        return self._available

    def generate(self, spec: Any, *, size: str | None = None) -> ImageRender:
        self.calls.append(spec.id)
        if self.fail:
            return ImageRender(
                image=GeneratedImage(
                    spec_id=spec.id,
                    role=spec.role,
                    section_id=spec.section_id,
                    status="failed",
                    error="IMAGE_FAILED",
                ),
                content=None,
            )
        return ImageRender(
            image=GeneratedImage(
                spec_id=spec.id,
                role=spec.role,
                section_id=spec.section_id,
                anchor=spec.anchor,
                alt_text=spec.alt_text,
                caption=spec.caption,
                provider="fake",
                model="fake-image",
                size=size or spec.size,
                status="ready",
            ),
            content=_tiny_png(),
        )


def _tiny_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (256, 256), "navy").save(buffer, format="PNG")
    return buffer.getvalue()


class FakeStorage:
    """In-memory private media storage."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.objects[key] = (content, content_type)

    def get(self, key: str) -> bytes:
        return self.objects[key][0]

    def exists(self, key: str) -> bool:
        return key in self.objects

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


class RecordingSink:
    """Captures every user-visible trace line."""

    def __init__(self) -> None:
        self.thoughts: list[Thought] = []

    def emit(self, thought: Thought) -> None:
        self.thoughts.append(thought)

    @property
    def nodes(self) -> set[str]:
        return {thought.node for thought in self.thoughts}


@contextmanager
def in_memory_session() -> Iterator[tuple[Session, UUID]]:
    """Yield an owner-scoped SQLite session and the seeded project id."""

    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as seed:
        project = Project(owner_id=OWNER, name="Blog project")
        seed.add(project)
        seed.commit()
        project_id = project.id
        seed.expunge(project)
    with Session(engine) as active:
        yield active, project_id


def make_settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **overrides)


def make_runtime(
    model: Any,
    trace: RecordingSink,
    *,
    session: Session | None = None,
    tavily: Any | None = None,
    image_provider: Any | None = None,
    storage: Any | None = None,
    cache: Any | None = None,
    cancel_event: Any | None = None,
    **settings: Any,
) -> BlogRuntime:
    return BlogRuntime(
        settings=make_settings(**settings),
        model=model,
        trace=trace,
        tavily=tavily,
        image_provider=image_provider,
        storage=storage,
        cache=cache,
        session=session,
        cancel_event=cancel_event,
    )


def make_brief(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "topic": "Data quality for revenue teams",
        "audience": "revenue leaders",
        "tone": "analytical",
        "target_word_count": 300,
        "language": "en",
        "research_mode": "auto",
        "image_mode": "auto",
    }
    values.update(overrides)
    return values


def make_plan(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "title": "Data Quality for Revenue Teams",
        "slug": "data-quality-for-revenue-teams",
        "audience": "revenue leaders",
        "tone": "analytical",
        "target_word_count": 300,
        "sections": [
            {
                "id": "introduction",
                "heading": "Introduction",
                "purpose": "Set the context for data quality.",
                "target_words": 100,
                "key_points": ["Context", "Stakes"],
            },
            {
                "id": "why-it-matters",
                "heading": "Why It Matters",
                "purpose": "Explain the impact on reporting.",
                "target_words": 100,
                "key_points": ["Impact", "Trust"],
            },
            {
                "id": "conclusion",
                "heading": "Conclusion",
                "purpose": "Close with practical takeaways.",
                "target_words": 100,
                "key_points": ["Ownership", "Habits"],
            },
        ],
        "image_required": True,
        "image_policy": "cover_and_inline",
    }
    values.update(overrides)
    return BlogPlan.model_validate(values).model_dump(mode="json")


def make_sources() -> list[dict[str, Any]]:
    return [
        {
            "id": "s1",
            "url": "https://example.com/data-quality",
            "title": "Revenue Data Quality Report",
            "domain": "example.com",
            "snippet": "Reliable records help revenue teams forecast accurately.",
            "score": 0.91,
            "credibility": "high",
        },
        {
            "id": "s2",
            "url": "https://example.org/crm-cleaning",
            "title": "A Guide to Clean CRM Data",
            "domain": "example.org",
            "snippet": "Deduplication and ownership rules keep pipelines trustworthy.",
            "score": 0.84,
            "credibility": "medium",
        },
        {
            "id": "s3",
            "url": "https://example.net/metrics",
            "title": "Operational Metrics That Matter",
            "domain": "example.net",
            "snippet": "Track freshness and completeness before adding reporting layers.",
            "score": 0.77,
            "credibility": "medium",
        },
    ]


def make_model(
    plan: dict[str, Any],
    *,
    mode: str = "direct",
    fail_section: str | None = None,
    fail_forever: bool = False,
    fail_until_call: int = 0,
    cite: bool = False,
    counter: dict[str, int] | None = None,
) -> FakeChatModel:
    """Build a model whose canned outcomes complete a whole blog run.

    ``fail_until_call`` counts structured-output invocations (the adapter tries
    two JSON modes per generation attempt), so 4 failures make a worker give up
    after its one retry while a later repair pass still succeeds.
    """

    calls: dict[str, int] = counter if counter is not None else {}

    def section_draft(messages: Any) -> dict[str, Any]:
        text = "\n".join(str(getattr(item, "content", "")) for item in messages)
        match = re.search(r'"section_id"\s*:\s*"([^"]+)"', text)
        section_id = match.group(1) if match else "unknown"
        heading_match = re.search(r'"heading"\s*:\s*"([^"]+)"', text)
        heading = heading_match.group(1) if heading_match else section_id.replace("-", " ").title()
        calls[section_id] = calls.get(section_id, 0) + 1
        should_fail = section_id == fail_section and (
            fail_forever or calls[section_id] <= fail_until_call
        )
        if should_fail:
            raise RuntimeError("writer offline")
        # Distinct, section-specific bodies: the deterministic merge fallback
        # dedupes near-identical paragraphs, which would silently drop sections.
        bodies: dict[str, str] = {
            "introduction": (
                "Revenue teams depend on shared, trustworthy records to plan their quarter and "
                "measure progress. When definitions drift between marketing and sales, every "
                "dashboard tells a slightly different story. This opening sets the foundation "
                "for why consistent inputs matter long before any forecast is built. We look at "
                "the everyday decisions that depend on clean fields, agreed ownership, and a "
                "habit of checking the underlying data. Getting these fundamentals right gives "
                "leaders a reliable starting point for every conversation that follows."
            ),
            "why-it-matters": (
                "Poor records have a measurable cost: handoffs slow down, pipeline reviews drift "
                "into debate, and confidence in reporting erodes. Teams waste hours reconciling "
                "duplicate accounts instead of coaching representatives or helping buyers. "
                "Trustworthy data shortens the path from signal to action and lets managers spot "
                "real trends early. The impact compounds because small inaccuracies in early "
                "stages grow into large forecast errors. Understanding this chain helps leaders "
                "justify the routine work of data hygiene to skeptical stakeholders."
            ),
            "conclusion": (
                "Sustainable improvement comes from a few simple disciplines practiced steadily. "
                "Name an owner for each critical field, review completeness on a fixed cadence, "
                "and document exceptions where reality resists neat categories. Avoid sweeping "
                "rebuilds that promise instant perfection; visible progress beats an ambitious "
                "project that stalls. Share the same definitions across every team that touches "
                "the pipeline. When these habits become routine, the data stays dependable as "
                "volume grows and new tools arrive, leaving a revenue operation people trust."
            ),
        }
        fallback_body = (
            "Clear communication and deliberate practice help any team improve how it works. "
            "Start by agreeing on a small set of shared definitions, then revisit them as "
            "conditions change. Short, regular reviews surface problems earlier than occasional "
            "large audits. Keep the process lightweight so people actually follow it during busy "
            "weeks. Over time these choices build a foundation that supports better decisions "
            "without demanding constant attention. Progress is rarely dramatic, but it is durable "
            "when the whole team understands why the routine exists."
        )
        citation = " [s1]" if cite else ""
        body = f"## {heading}\n\n{bodies.get(section_id, fallback_body)}{citation}\n"
        return {"section_id": section_id, "heading": heading, "markdown": body, "citations": []}

    outcomes: dict[str, Any] = {
        "RouterDecision": {
            "mode": mode,
            "confidence": 0.9,
            "reason": "The brief calls for a current, cited overview.",
        },
        "QueryPlan": {"queries": ["revenue data quality", "CRM data cleaning"]},
        "_Extraction": RuntimeError("extractor offline"),
        "BlogPlan": plan,
        "SectionDraft": section_draft,
        "ImagePlan": {
            "required": True,
            "rationale": "A cover and one inline image help readers.",
            "images": [
                {
                    "id": "img-cover",
                    "role": "cover",
                    "prompt": "An abstract editorial cover illustration about data quality",
                    "alt_text": "Editorial cover art",
                    "caption": "Overview",
                },
                {
                    "id": "img-1",
                    "role": "inline",
                    "section_id": "why-it-matters",
                    "prompt": "An abstract editorial illustration about data flow",
                    "alt_text": "Abstract data flow",
                    "caption": "Why data matters",
                },
            ],
        },
    }
    return FakeChatModel(outcomes)


def seed_blog_document(
    session: Session,
    project_id: UUID,
    state: dict[str, Any],
    *,
    surface: str = "blog",
) -> Any:
    """Create the conversation and generating document finalize expects."""

    from app.db.repositories.blog import BlogDocumentRepository

    conversation = ConversationRepository.create(
        session, project_id, OWNER, title="Blog session", surface=surface
    )
    document = BlogDocumentRepository.create(
        session,
        owner_id=OWNER,
        project_id=project_id,
        conversation_id=conversation.id,
        task_id=UUID(state["task_id"]),
        version=int(state.get("version", 1)),
        brief=state["brief"],
    )
    state["project_id"] = str(project_id)
    state["conversation_id"] = str(conversation.id)
    state["document_id"] = str(document.id)
    return conversation


def initial_state(**overrides: Any) -> dict[str, Any]:
    """Build the minimal valid input state for a full graph run."""

    from uuid import uuid4

    values: dict[str, Any] = {
        "task_id": str(uuid4()),
        "conversation_id": str(uuid4()),
        "project_id": str(uuid4()),
        "owner_id": str(OWNER),
        "document_id": str(uuid4()),
        "version": 1,
        "brief": make_brief(),
        "user_message": "Write a practical article about data quality.",
        "short_term": {},
        "relevant_memories": [],
        "force_refresh": False,
        "mode": "direct",
        "warnings": [],
    }
    values.update(overrides)
    return values
