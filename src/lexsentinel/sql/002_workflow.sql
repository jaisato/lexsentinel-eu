CREATE TABLE IF NOT EXISTS human_approval (
    thread_id text PRIMARY KEY,
    approved boolean NOT NULL,
    decided_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS compliance_ticket (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    thread_id text NOT NULL UNIQUE,
    instrument_id text NOT NULL,
    article_id text NOT NULL,
    version_id text NOT NULL,
    summary text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
