"""Check the local migrations without requiring Supabase credentials."""

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "supabase" / "migrations" / "0001_initial_schema.sql"
PHASE_2_3_MIGRATION = ROOT / "supabase" / "migrations" / "0002_phase_2_3_ingestion_runs.sql"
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


def main() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")

    for table in TABLES:
        declaration = rf"create table if not exists public\.{table}\s*\("
        assert re.search(declaration, sql, re.IGNORECASE), f"missing table: {table}"
        rls = rf"alter table public\.{table}\s+enable row level security;"
        assert re.search(rls, sql, re.IGNORECASE), f"missing RLS: {table}"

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
    print(
        "migration static checks passed: "
        f"{MIGRATION.relative_to(ROOT)}, {PHASE_2_3_MIGRATION.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
