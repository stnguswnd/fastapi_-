-- Supabase/Postgres initialization.
-- Run this in Supabase SQL Editor when you want pgvector semantic memory.

create extension if not exists vector;
create extension if not exists pgcrypto;

-- Optional vector table. The Python ORM stores embedding_json for local portability.
-- In production you can dual-write to this table for fast semantic retrieval.
create table if not exists memory_embeddings (
  id uuid primary key default gen_random_uuid(),
  memory_item_id text,
  user_id text,
  project_id text,
  content text not null,
  embedding vector(1536),
  metadata jsonb default '{}',
  created_at timestamptz default now()
);

create index if not exists memory_embeddings_embedding_idx
on memory_embeddings using ivfflat (embedding vector_cosine_ops)
with (lists = 100);

create index if not exists memory_embeddings_user_project_idx
on memory_embeddings (user_id, project_id);
