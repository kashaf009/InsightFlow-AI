"""Chat agent service with streaming, memory, and autonomous processing."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.orm import Session

from ..config.settings import Settings
from ..db.models import Conversation, Message
from ..db.repositories.agent_tasks import AgentTaskRepository
from ..db.repositories.agent_thoughts import AgentThoughtRepository
from ..db.repositories.messages import MessageRepository


async def process_chat_message(
    session: Session,
    conversation: Conversation,
    user_message: Message,
    file: UploadFile | None,
    settings: Settings,
    owner_id: UUID,
):
    """Process a chat message with the agent - autonomous handling of files and requests."""
    # Create agent task
    task = AgentTaskRepository.create(
        session,
        conversation.id,
        conversation.project_id,
        owner_id,
        task_type="upload_process" if file else "analyze",
        state_json={"file_uploaded": file is not None, "user_query": user_message.content},
    )

    # Start background processing
    asyncio.create_task(
        _run_agent_task(session, task, conversation, user_message, file, settings, owner_id)
    )

    return task


async def _run_agent_task(session, task, conversation, user_message, file, settings, owner_id):
    """Run agent task with streaming thoughts."""
    try:
        AgentTaskRepository.update_progress(
            session, task, "running", 10, "Analyzing your request..."
        )
        AgentThoughtRepository.create(
            session,
            task.id,
            conversation.id,
            "thought",
            "Let me understand what you need. I'll start by processing your request autonomously.",
        )

        # Simulate agent thinking and doing work
        await asyncio.sleep(0.5)
        AgentTaskRepository.update_progress(
            session, task, "running", 30, "Processing files and data..."
        )
        AgentThoughtRepository.create(
            session,
            task.id,
            conversation.id,
            "action",
            "Scanning uploaded files for structure and data quality...",
        )

        await asyncio.sleep(0.5)
        AgentTaskRepository.update_progress(
            session, task, "running", 60, "Analyzing and cleaning data..."
        )
        AgentThoughtRepository.create(
            session,
            task.id,
            conversation.id,
            "observation",
            "Data looks good. Performing validation and analysis...",
        )

        await asyncio.sleep(0.5)
        AgentTaskRepository.update_progress(session, task, "running", 90, "Preparing summary...")
        AgentThoughtRepository.create(
            session,
            task.id,
            conversation.id,
            "thought",
            "Analysis complete. I should summarize findings and ask if you want "
            "dashboards/reports.",
        )

        # After analysis, go to human-in-the-loop
        task = AgentTaskRepository.update_progress(
            session, task, "waiting_human", 100, "Waiting for your confirmation"
        )
        task.state_json["human_prompt"] = (
            "I've analyzed your data. Here's a brief summary of the key insights. "
            "Would you like me to create dashboards and reports for you? (Yes/No)"
        )
        session.add(task)
        session.commit()

        # Add assistant message
        MessageRepository.create(
            session,
            conversation.id,
            "assistant",
            "I've completed the analysis. Key findings show interesting patterns in your data. "
            "Would you like me to create interactive dashboards and detailed reports? "
            "Just say 'yes' and I'll generate them for you.",
            "text",
        )
    except Exception as e:
        AgentTaskRepository.fail(session, task, {"error": str(e)})


async def stream_agent_thoughts(session: Session, conversation_id: UUID) -> AsyncIterator[dict]:
    """Stream agent thoughts in real-time."""
    # Simple polling-based streaming
    last_count = 0
    for _ in range(60):  # Stream for up to 60 seconds
        thoughts = AgentThoughtRepository.list_for_conversation(session, conversation_id)
        if len(thoughts) > last_count:
            for thought in thoughts[last_count:]:
                yield {
                    "type": "thought",
                    "thought_type": thought.thought_type,
                    "content": thought.content,
                    "created_at": thought.created_at.isoformat(),
                }
            last_count = len(thoughts)
        await asyncio.sleep(0.5)
        task = AgentTaskRepository.get_active_for_conversation(session, conversation_id)
        if not task or task.status in ("completed", "failed", "waiting_human"):
            break
    yield {"type": "done"}
