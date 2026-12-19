-- ==============================================================================
-- SovereignDoc RAG — PostgreSQL 16 + pgvector Reference Schema
-- Supports 4-tier RBAC clearance pre-filtering, document superseding chains,
-- bilingual EN/AR full-text fallback, private user query history, and audit log.
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Users with role and maximum allowed clearance rank (1=general .. 4=confidential)
CREATE TABLE users (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name              VARCHAR(160) NOT NULL,
    email             VARCHAR(255) NOT NULL UNIQUE,
    password_hash     TEXT NOT NULL,
    role              VARCHAR(32) NOT NULL CHECK (role IN ('admin', 'analyst', 'reader')),
    max_clearance     VARCHAR(32) NOT NULL DEFAULT 'internal'
                      CHECK (max_clearance IN ('general', 'internal', 'restricted', 'confidential')),
    daily_query_quota INTEGER NOT NULL DEFAULT 50 CHECK (daily_query_quota >= 0),
    is_active         BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at     TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Controlled bilingual documents with explicit version lineage
CREATE TABLE documents (
    id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title                     VARCHAR(320) NOT NULL,
    reference_code            VARCHAR(100),
    category                  VARCHAR(100) NOT NULL DEFAULT 'policy',
    language                  VARCHAR(16) NOT NULL DEFAULT 'bilingual'
                              CHECK (language IN ('en', 'ar', 'bilingual')),
    clearance_level           VARCHAR(32) NOT NULL DEFAULT 'internal'
                              CHECK (clearance_level IN ('general', 'internal', 'restricted', 'confidential')),
    version_status            VARCHAR(32) NOT NULL DEFAULT 'active'
                              CHECK (version_status IN ('active', 'amendment', 'superseded')),
    superseded_by_document_id UUID REFERENCES documents(id) ON DELETE SET NULL,
    effective_date            DATE,
    storage_key               TEXT NOT NULL UNIQUE,
    sha256_checksum           CHAR(64) NOT NULL,
    page_count                INTEGER NOT NULL DEFAULT 0 CHECK (page_count >= 0),
    ocr_quality_score         NUMERIC(5,2) CHECK (ocr_quality_score BETWEEN 0 AND 100),
    index_status              VARCHAR(32) NOT NULL DEFAULT 'queued'
                              CHECK (index_status IN ('queued', 'indexing', 'ready', 'failed')),
    parser_engine             VARCHAR(80),
    uploaded_by               UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_documents_clearance_status
    ON documents (clearance_level, index_status, version_status);
CREATE INDEX idx_documents_category
    ON documents (category);

-- Per-page extracted text (supports exact citation jumps & canvas highlighting)
CREATE TABLE document_pages (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id   UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number   INTEGER NOT NULL CHECK (page_number >= 1),
    text_content  TEXT NOT NULL,
    ocr_used      BOOLEAN NOT NULL DEFAULT FALSE,
    ocr_confidence NUMERIC(5,2),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, page_number)
);

-- Vector chunks indexed with HNSW cosine distance (bge-m3 = 1024 dimensions)
-- NOTE: Keep clearance_level denormalized on chunks for fast RBAC pre-filtering!
CREATE TABLE document_chunks (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number     INTEGER NOT NULL CHECK (page_number >= 1),
    chunk_index     INTEGER NOT NULL CHECK (chunk_index >= 0),
    clearance_level VARCHAR(32) NOT NULL
                    CHECK (clearance_level IN ('general', 'internal', 'restricted', 'confidential')),
    section_hint    VARCHAR(200),
    article_numbers TEXT[] NOT NULL DEFAULT '{}',
    content         TEXT NOT NULL,
    embedding       vector(1024),
    search_tsv      TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', coalesce(section_hint, '') || ' ' || content)) STORED,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, chunk_index)
);

-- HNSW cosine index for sub-50ms CPU retrieval at tens of thousands of chunks
CREATE INDEX idx_chunks_embedding_hnsw
    ON document_chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX idx_chunks_clearance_doc
    ON document_chunks (clearance_level, document_id);

CREATE INDEX idx_chunks_search_tsv
    ON document_chunks USING gin (search_tsv);

-- Strictly private per-user RAG query transcripts (admins read aggregates only)
CREATE TABLE rag_queries (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question       TEXT NOT NULL,
    answer         TEXT,
    citations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    model_used     VARCHAR(80),
    latency_ms     INTEGER CHECK (latency_ms >= 0),
    is_pinned      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rag_queries_user_created
    ON rag_queries (user_id, created_at DESC);

-- Draft policy/contract compliance audit runs (private per user)
CREATE TABLE compliance_reviews (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    draft_title  VARCHAR(320) NOT NULL,
    risk_score   SMALLINT CHECK (risk_score BETWEEN 0 AND 100),
    findings_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Append-only governance audit trail (never stores private chat prompt/response text)
CREATE TABLE audit_logs (
    id          BIGSERIAL PRIMARY KEY,
    actor_id    UUID REFERENCES users(id) ON DELETE SET NULL,
    action      VARCHAR(100) NOT NULL,
    target_type VARCHAR(80),
    target_id   VARCHAR(100),
    ip_address  INET,
    metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_actor_time
    ON audit_logs (actor_id, created_at DESC);
