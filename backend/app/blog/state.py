"""JSON-safe LangGraph state for one blog generation run.

State carries plain dictionaries, lists, and scalars so checkpoints and SSE
payloads stay serializable. Nodes validate typed payloads at their boundaries
with the contracts in ``blog.schemas`` and write the dumps back into state.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict


class BlogGraphState(TypedDict, total=False):
    # identity
    task_id: str
    conversation_id: str
    project_id: str
    owner_id: str
    document_id: str | None
    version: int

    # input
    brief: dict[str, Any]  # BlogBrief
    user_message: str
    short_term: dict[str, Any]
    relevant_memories: list[dict[str, Any]]
    force_refresh: bool

    # routing
    router: dict[str, Any] | None  # RouterDecision
    mode: Literal["research", "direct"]
    route_reason: str

    # research
    research: dict[str, Any] | None  # ResearchBundle
    source_urls: list[str]

    # planning
    plan: dict[str, Any] | None  # BlogPlan
    section_tasks: list[dict[str, Any]]  # SectionTask

    # map-reduce
    task: dict[str, Any] | None  # one Send payload (SectionTask)
    worker_outputs: Annotated[list[dict[str, Any]], operator.add]  # SectionDraft
    worker_errors: Annotated[list[dict[str, Any]], operator.add]

    # merge subgraph
    merged: dict[str, Any] | None  # MergedDraft
    quality: dict[str, Any] | None  # QualityReport
    repair_sections: list[str]
    repair_count: int
    seo: dict[str, Any] | None  # SeoMetadata

    # media
    image_plan: dict[str, Any] | None  # ImagePlan
    images: Annotated[list[dict[str, Any]], operator.add]  # GeneratedImage
    images_ready: bool  # set by the image branch for the draft-branch barrier
    image_wait_ticks: int  # keeps the barrier loop progressing

    # finish
    final: dict[str, Any] | None  # FinalBlog
    warnings: Annotated[list[str], operator.add]
    progress: dict[str, Any]


__all__ = ["BlogGraphState"]
