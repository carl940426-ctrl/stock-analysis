CREATE TABLE IF NOT EXISTS morning_line_once (
    id text PRIMARY KEY,
    state text NOT NULL CHECK (state IN
        ('reserved','sending','accepted','unknown','rejected','cancelled')),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS morning_line_owner (
    owner_hash text PRIMARY KEY,
    symbols text NOT NULL,
    event_ms bigint NOT NULL
);
