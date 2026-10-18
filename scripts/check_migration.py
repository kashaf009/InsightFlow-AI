"""Check the Phase 1 migration without requiring Supabase credentials."""

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "supabase" / "migrations" / "0001_initial_schema.sql"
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
    print(f"migration static checks passed: {MIGRATION.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
