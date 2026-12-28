CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('employee','admin'))
);
CREATE TABLE IF NOT EXISTS kudos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id INTEGER NOT NULL REFERENCES users(id),
    recipient_id INTEGER NOT NULL REFERENCES users(id),
    message TEXT NOT NULL CHECK(length(message) BETWEEN 1 AND 500),
    normalized TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    is_visible BOOLEAN NOT NULL DEFAULT TRUE CHECK(is_visible IN (0,1)),
    moderated_by INTEGER REFERENCES users(id),
    moderated_at INTEGER,
    reason_for_moderation TEXT,
    CHECK(sender_id <> recipient_id)
);
CREATE INDEX IF NOT EXISTS feed ON kudos(is_visible, id DESC);
CREATE INDEX IF NOT EXISTS recent ON kudos(sender_id, created_at);
CREATE TABLE IF NOT EXISTS moderation (
    id INTEGER PRIMARY KEY,
    kudos_id INTEGER NOT NULL,
    actor_id INTEGER NOT NULL REFERENCES users(id),
    action TEXT NOT NULL CHECK(action IN ('hide','restore','delete')),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 1 AND 200),
    created_at INTEGER NOT NULL
);
