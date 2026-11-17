"""Check the local migrations without requiring Supabase credentials."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "supabase" / "migrations"
MIGRATION = MIGRATIONS / "0001_initial_schema.sql"
PHASE_2_3_MIGRATION = MIGRATIONS / "0002_phase_2_3_ingestion_runs.sql"
CHAT_MIGRATION = MIGRATIONS / "0003_chat_memory_agent_state.sql"
ORCHESTRATOR_MIGRATION = MIGRATIONS / "0004_agent_orchestrator_uploads_reports.sql"
MEMORY_EMBEDDING_MIGRATION = MIGRATIONS / "0005_agent_memory_embeddings.sql"
BLOG_MIGRATION = MIGRATIONS / "0007_blog_agent.sql"
TABLES = (
    "projects",
    "datasets",
    "dataset_versions",
    "runs",
    "cleaning_operations",
    "analysis_results",
    "dashboards",
    "agent_events",
    "exports",
)
CHAT_TABLES = (
    "conversations",
    "messages",
    "agent_tasks",
    "agent_thoughts",
    "agent_memories",
)
ORCHESTRATOR_TABLES = ("uploads", "reports")
BLOG_TABLES = ("blog_documents", "blog_sources", "blog_images")
ORCHESTRATOR_COLUMNS = (
    ("agent_tasks", "step_index"),
    ("agent_tasks", "completed_steps"),
    ("agent_tasks", "attempts"),
    ("agent_tasks", "lease_expires_at"),
    ("agent_tasks", "dataset_id"),
    ("agent_tasks", "analysis_run_id"),
    ("agent_tasks", "dashboard_id"),
    ("agent_tasks", "report_id"),
    ("dashboards", "conversation_id"),
    ("dashboards", "analysis_run_id"),
    ("agent_memories", "conversation_id"),
    ("agent_memories", "embedding_json"),
)


def _assert_tables(sql: str, tables: tuple[str, ...], *, rls: bool = True) -> None:
    for table in tables:
        declaration = rf"create table if not exists public\.{table}\s*\("
        assert re.search(declaration, sql, re.IGNORECASE), f"missing table: {table}"
        if rls:
            statement = rf"alter table public\.{table}\s+enable row level security;"
            assert re.search(statement, sql, re.IGNORECASE), f"missing RLS: {table}"


def main() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")

    _assert_tables(sql, TABLES)

    for bucket in ("raw-uploads", "cleaned-data", "exports"):
        assert f"('{bucket}', '{bucket}', false)" in sql, f"missing private bucket: {bucket}"

    for relationship in (
        "references public.projects(id) on delete cascade",
        "references public.datasets(id) on delete cascade",
        "references public.runs(id) on delete cascade",
    ):
        assert relationship in sql.lower(), f"missing cascade relationship: {relationship}"

    assert "on conflict (id) do update" in sql.lower()
    assert "create policy" not in sql.lower(), "migration must remain deny-by-default"

    phase_2_3_sql = PHASE_2_3_MIGRATION.read_text(encoding="utf-8")
    assert re.search(
        r"alter table public\.dataset_versions\s+add column if not exists\s+"
        r"parquet_storage_path\s+text;",
        phase_2_3_sql,
        re.IGNORECASE,
    ), "missing nullable parquet artifact reference"
    assert "drop constraint if exists runs_run_type_check" in phase_2_3_sql.lower()
    assert re.search(
        r"check\s*\(run_type\s+in\s*\([^)]*'ingestion'",
        phase_2_3_sql,
        re.IGNORECASE,
    ), "missing ingestion run type"

    chat_sql = CHAT_MIGRATION.read_text(encoding="utf-8")
    _assert_tables(chat_sql, CHAT_TABLES)
    assert re.search(
        r"references public\.conversations\(id\)\s+on delete cascade",
        chat_sql,
        re.IGNORECASE,
    ), "missing conversation cascade"

    orchestrator_sql = ORCHESTRATOR_MIGRATION.read_text(encoding="utf-8")
    _assert_tables(orchestrator_sql, ORCHESTRATOR_TABLES)
    for table, column in ORCHESTRATOR_COLUMNS:
        pattern = (
            rf"alter table public\.{table}\s+add column if not exists\s+{column}\b"
        )
        assert re.search(pattern, orchestrator_sql, re.IGNORECASE), (
            f"missing column: {table}.{column}"
        )
    assert re.search(
        r"references public\.projects\(id\)\s+on delete cascade",
        orchestrator_sql,
        re.IGNORECASE,
    ), "missing orchestrator project cascade"

    memory_sql = MEMORY_EMBEDDING_MIGRATION.read_text(encoding="utf-8")
    assert re.search(
        r"create extension if not exists vector;", memory_sql, re.IGNORECASE
    ), "missing pgvector extension"
    assert re.search(
        r"alter table public\.agent_memories\s+add column if not exists\s+"
        r"embedding\s+vector\(384\);",
        memory_sql,
        re.IGNORECASE,
    ), "missing agent_memories.embedding vector column"
    assert re.search(
        r"using hnsw \(embedding vector_cosine_ops\)",
        memory_sql,
        re.IGNORECASE,
    ), "missing pgvector cosine index"

    blog_sql = BLOG_MIGRATION.read_text(encoding="utf-8")
    _assert_tables(blog_sql, BLOG_TABLES)
    assert re.search(
        r"alter table public\.conversations\s+add column if not exists\s+surface\b",
        blog_sql,
        re.IGNORECASE,
    ), "missing conversations.surface discriminator"
    assert re.search(
        r"check\s*\(surface\s+in\s*\('chat',\s*'blog'\)\)",
        blog_sql,
        re.IGNORECASE,
    ), "missing blog/chat surface constraint"
    assert re.search(
        r"check\s*\(task_type\s+in\s*\([^)]*'blog_generate'",
        blog_sql,
        re.IGNORECASE,
    ), "missing blog task type"
    assert "('blog-media', 'blog-media', false)" in blog_sql, "missing private blog bucket"
    for table in BLOG_TABLES:
        assert re.search(
            rf"references public\.(projects|conversations|blog_documents)\(id\)"
            rf"\s+on delete cascade",
            blog_sql,
            re.IGNORECASE,
        ), f"missing cascade relationship for {table}"
    assert "blog_documents_cover_image_id_fkey" in blog_sql, "missing blog cover reference"

    print(
        "migration static checks passed: "
        + ", ".join(
            path.relative_to(ROOT).as_posix()
            for path in (
                MIGRATION,
                PHASE_2_3_MIGRATION,
                CHAT_MIGRATION,
                ORCHESTRATOR_MIGRATION,
                MEMORY_EMBEDDING_MIGRATION,
                BLOG_MIGRATION,
            )
        )
    )


if __name__ == "__main__":
    main()
