"""Reduce node: collect worker drafts into one ordered merged draft.

Workers may finish out of order and, after retries, a section can still be
missing or duplicated. Reduce makes the result deterministic: it orders drafts
by the plan, flags missing and duplicate sections, inserts placeholders where
needed, and assembles a ``MergedDraft`` for the merge/quality subgraph.
"""

from __future__ import annotations

import logging
from typing import Any

from ..schemas import BlogPlan, MergedDraft, SectionDraft
from ..state import BlogGraphState
from . import BlogNode, BlogRuntime, Thought

logger = logging.getLogger(__name__)

MISSING_SECTION = "missing_section"
DUPLICATE_SECTION = "duplicate_section"


def build_reduce_node(runtime: BlogRuntime) -> BlogNode:
    """Return the reduce node bound to one run's runtime."""

    def reduce_node(state: BlogGraphState) -> dict[str, Any]:
        plan = BlogPlan.model_validate(state.get("plan") or {})
        drafts = _drafts(state.get("worker_outputs") or [])
        ordered, warnings, missing_ids, duplicate_ids = _order(plan, drafts)

        runtime.trace.emit(
            Thought(
                node="reduce",
                status="running",
                message=f"Collecting {len(drafts)} section drafts.",
                metadata={"received": len(drafts), "expected": len(plan.sections)},
            )
        )

        markdown = _join(plan, ordered)
        merged = MergedDraft(
            title=plan.title,
            markdown=markdown,
            section_ids=[draft.section_id for draft in ordered],
            transition_notes=[],
        )

        metadata = {
            "sections": len(ordered),
            "missing": missing_ids,
            "duplicates": duplicate_ids,
            "word_count": len(markdown.split()),
        }
        status = "warning" if warnings else "completed"
        message = (
            f"Merged {len(ordered)} sections with {len(warnings)} issue(s)."
            if warnings
            else f"All {len(ordered)} sections returned."
        )
        runtime.trace.emit(
            Thought(node="reduce", status=status, message=message, metadata=metadata)
        )

        patch: dict[str, Any] = {"merged": merged.model_dump(mode="json")}
        if warnings:
            patch["warnings"] = warnings
        return patch

    return reduce_node


def _drafts(payloads: list[Any]) -> list[SectionDraft]:
    drafts: list[SectionDraft] = []
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        try:
            drafts.append(SectionDraft.model_validate(payload))
        except Exception:
            logger.warning("blog reduce skipped invalid worker output", exc_info=False)
    return drafts


def _order(
    plan: BlogPlan, drafts: list[SectionDraft]
) -> tuple[list[SectionDraft], list[str], list[str], list[str]]:
    by_id: dict[str, list[SectionDraft]] = {}
    for draft in drafts:
        by_id.setdefault(draft.section_id, []).append(draft)

    ordered: list[SectionDraft] = []
    warnings: list[str] = []
    missing_ids: list[str] = []
    duplicate_ids: list[str] = []
    for section in plan.sections:
        candidates = by_id.get(section.id, [])
        if not candidates:
            missing_ids.append(section.id)
            warnings.append(f"{MISSING_SECTION}:{section.id}")
            ordered.append(_placeholder(section.id, section.heading, section.purpose))
            continue
        if len(candidates) > 1:
            duplicate_ids.append(section.id)
            warnings.append(f"{DUPLICATE_SECTION}:{section.id}")
        ordered.append(candidates[0])
    return ordered, warnings, missing_ids, duplicate_ids


def _placeholder(section_id: str, heading: str, purpose: str) -> SectionDraft:
    markdown = (
        f"## {heading}\n\n"
        f"{purpose or 'This section is missing from the generated draft.'}\n\n"
        "_This section is missing and should be regenerated._"
    )
    return SectionDraft(
        section_id=section_id,
        heading=heading,
        markdown=markdown,
        citations=[],
        word_count=len(markdown.split()),
        image_anchor=None,
    )


def _join(plan: BlogPlan, drafts: list[SectionDraft]) -> str:
    parts = [f"# {plan.title}".strip(), ""]
    for draft in drafts:
        text = draft.markdown.strip()
        if text:
            parts.append(text)
            parts.append("")
    markdown = "\n".join(parts).strip() + "\n"
    return markdown


__all__ = ["DUPLICATE_SECTION", "MISSING_SECTION", "build_reduce_node"]
