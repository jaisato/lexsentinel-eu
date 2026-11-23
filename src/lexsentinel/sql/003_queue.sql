CREATE TABLE IF NOT EXISTS pending_review (
    thread_id text PRIMARY KEY,
    question text NOT NULL,
    citations jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
