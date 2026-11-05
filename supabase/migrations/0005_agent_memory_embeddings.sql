-- Optional semantic memory: pgvector-backed embeddings for long-term memories.
-- SQLite tests use a JSON column; PostgreSQL uses a real vector column here.

create extension if not exists vector;

alter table public.agent_memories
  add column if not exists embedding vector(384);

create index if not exists idx_agent_memories_embedding
  on public.agent_memories
  using hnsw (embedding vector_cosine_ops);
