#!/usr/bin/env python3
"""Repair blog tasks damaged by the old unfiltered analysis recovery job.

Before task-type isolation, a restart could hand a ``blog_generate`` task to the
analysis pipeline. The pipeline saw no upload and failed it with ``NO_FILE``,
then wrote an upload suggestion into the blog conversation. This script finds
only those provably misrouted tasks and either requeues them for blog recovery
or, when a newer blog run already exists, marks the stale duplicate cancelled.

Safety:

* Dry-run by default; ``--apply`` is required for writes.
* Never prints credentials or connection strings.
* The misleading assistant message is preserved unless
  ``--remove-error-messages`` is passed.
* Analysis tasks and ordinary ``NO_FILE`` failures are never touched.

Usage::

    python3 scripts/repair_blog_recovery.py
    python3 scripts/repair_blog_recovery.py --apply

Exit codes: 0 success (including nothing to repair), 2 configuration error.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config.settings import Settings  # noqa: E402
from app.db.models import AgentTask, Message  # noqa: E402
from app.db.repositories.agent_tasks import BLOG_TASK_TYPES  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

NO_FILE_CODE = "NO_FILE"
MISROUTED_MESSAGE = "I couldn't complete the request. There is no file to analyze in this request."


@dataclass(frozen=True)
class RepairCandidate:
    """A task that is safe to repair, plus its stale error messages."""

    task_id: UUID
    conversation_id: UUID
    successor_task_id: UUID | None
    message_ids: tuple[UUID, ...]

    @property
    def action(self) -> str:
        return "cancel_superseded" if self.successor_task_id else "requeue"


@dataclass(frozen=True)
class RepairReport:
    """Summary safe to print verbatim."""

    candidates: tuple[RepairCandidate, ...]
    messages_removed: int
    applied: bool


def _is_misrouted_blog_task(task: AgentTask) -> bool:
    """Return True only for a blog task with the analysis worker's failure."""

    if task.task_type not in BLOG_TASK_TYPES or task.status != "failed":
        return False
    error = task.error_json if isinstance(task.error_json, dict) else {}
    if error.get("code") != NO_FILE_CODE:
        return False
    state = task.state_json if isinstance(task.state_json, dict) else {}
    if not state.get("brief") or not state.get("document_id"):
        return False
    if state.get("upload_ids") or state.get("dataset_id") or task.dataset_id:
        return False
    return True


def _successor_task_id(session: Session, task: AgentTask) -> UUID | None:
    """Find a newer blog run that already supersedes ``task``.

    A later run can be active or already finished. Either way, requeueing the
    older failure would create a duplicate document version.
    """

    statement = (
        select(AgentTask.id)
        .where(AgentTask.conversation_id == task.conversation_id)
        .where(AgentTask.task_type.in_(tuple(BLOG_TASK_TYPES)))
        .where(AgentTask.id != task.id)
        .where(AgentTask.status != "failed")
        .where(AgentTask.created_at > task.created_at)
        .order_by(AgentTask.created_at.desc())
        .limit(1)
    )
    return session.scalar(statement)


def _misleading_message_ids(session: Session, task: AgentTask) -> tuple[UUID, ...]:
    """Find only the exact upload error messages from the broken recovery run."""

    statement = select(Message).where(
        Message.conversation_id == task.conversation_id,
        Message.role == "assistant",
        Message.content.startswith(MISROUTED_MESSAGE),
    )
    found: list[UUID] = []
    for message in session.scalars(statement):
        metadata = message.metadata_json if isinstance(message.metadata_json, dict) else {}
        error = metadata.get("error") if isinstance(metadata.get("error"), dict) else {}
        if error.get("code") == NO_FILE_CODE:
            found.append(message.id)
    return tuple(found)


def collect_candidates(session: Session) -> list[RepairCandidate]:
    """Return all provably misrouted blog tasks, oldest first."""

    statement = (
        select(AgentTask)
        .where(AgentTask.status == "failed")
        .where(AgentTask.task_type.in_(tuple(BLOG_TASK_TYPES)))
        .order_by(AgentTask.created_at)
    )
    candidates: list[RepairCandidate] = []
    for task in session.scalars(statement):
        if not _is_misrouted_blog_task(task):
            continue
        candidates.append(
            RepairCandidate(
                task_id=task.id,
                conversation_id=task.conversation_id,
                successor_task_id=_successor_task_id(session, task),
                message_ids=_misleading_message_ids(session, task),
            )
        )
    return candidates


def repair_misrouted_blog_tasks(
    session: Session,
    *,
    apply: bool = False,
    remove_error_messages: bool = False,
) -> RepairReport:
    """Inspect and optionally repair misrouted blog tasks in ``session``."""

    candidates = tuple(collect_candidates(session))
    removed = 0
    if apply and candidates:
        by_id = {
            task.id: task
            for task in session.scalars(
                select(AgentTask).where(
                    AgentTask.id.in_([candidate.task_id for candidate in candidates])
                )
            )
        }
        for candidate in candidates:
            task = by_id[candidate.task_id]
            task.error_json = None
            task.lease_expires_at = None
            if candidate.successor_task_id:
                task.status = "cancelled"
                task.completed_at = datetime.now(UTC)
            else:
                task.status = "pending"
                task.completed_at = None
                task.current_step = "Queued"
            session.add(task)

        if remove_error_messages:
            message_ids = [
                message_id for candidate in candidates for message_id in candidate.message_ids
            ]
            if message_ids:
                messages = session.scalars(select(Message).where(Message.id.in_(message_ids))).all()
                for message in messages:
                    session.delete(message)
                    removed += 1
        session.commit()
    return RepairReport(
        candidates=candidates,
        messages_removed=removed,
        applied=apply,
    )


def _print_report(report: RepairReport, *, remove_error_messages: bool) -> None:
    """Print a concise, secret-free summary."""

    if not report.candidates:
        print("No misrouted blog tasks found.")
        return
    for candidate in report.candidates:
        messages = (
            f", {len(candidate.message_ids)} misleading message(s)" if remove_error_messages else ""
        )
        suffix = (
            f", superseded by {candidate.successor_task_id}" if candidate.successor_task_id else ""
        )
        print(
            f"{candidate.action}: task={candidate.task_id} "
            f"conversation={candidate.conversation_id}{suffix}{messages}"
        )
    verb = "Repaired" if report.applied else "Would repair"
    print(f"{verb} {len(report.candidates)} task(s).")
    if report.applied:
        print(f"Removed {report.messages_removed} misleading message(s).")
    else:
        print("Dry run; pass --apply to write changes.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write repairs. Without this flag the script only prints a dry run.",
    )
    parser.add_argument(
        "--remove-error-messages",
        action="store_true",
        help="Delete the exact misleading upload error messages from blog conversations.",
    )
    args = parser.parse_args(argv)

    settings = Settings(_env_file=str(BACKEND / ".env"))
    if not settings.resolved_database_url:
        print("No database URL configured in backend/.env.", file=sys.stderr)
        return 2

    with Session(get_engine(settings.resolved_database_url)) as session:
        report = repair_misrouted_blog_tasks(
            session,
            apply=args.apply,
            remove_error_messages=args.remove_error_messages,
        )
    _print_report(report, remove_error_messages=args.remove_error_messages)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
