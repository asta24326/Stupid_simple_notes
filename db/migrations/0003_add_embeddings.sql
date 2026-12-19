-- Search by meaning (RAG): texts are stored together with their embeddings.
-- An embedding is a list of 1024 numbers; texts with a similar meaning get close lists.
CREATE EXTENSION IF NOT EXISTS vector;

-- A note without an embedding (NULL) is a note that still waits for one: a background job fills it in,
-- so saving a note never depends on the embedding service. The job sets it back to NULL when the text changes.
ALTER TABLE notes ADD COLUMN embedding vector(1024);

-- Pieces of the project documents (README, docs/*.md) for the questions about the project.
-- content_hash lets the indexer skip a piece that did not change.
CREATE TABLE doc_chunks (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    position INTEGER NOT NULL,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    embedding vector(1024) NOT NULL,
    UNIQUE (source, position)
);

-- HNSW index = a fast approximate search of the nearest vectors; vector_cosine_ops = distance by angle
CREATE INDEX notes_embedding_idx ON notes USING hnsw (embedding vector_cosine_ops);
CREATE INDEX doc_chunks_embedding_idx ON doc_chunks USING hnsw (embedding vector_cosine_ops);
