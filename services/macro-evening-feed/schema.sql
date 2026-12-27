-- Public, validated exports only. Never store rejected content or authentication headers.
CREATE TABLE IF NOT EXISTS editions (
  cutoff TEXT PRIMARY KEY,
  payload TEXT NOT NULL,
  received_at TEXT NOT NULL
);
