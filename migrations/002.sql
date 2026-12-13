-- Membership objects add a durable role to the parts of a run or version.
-- Earlier readers must stop before they encounter an unfamiliar role.
CREATE TABLE migration_history (
  version INTEGER PRIMARY KEY,
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  snapshot TEXT NOT NULL CHECK (length(snapshot) IN (0,64)),
  recorded INTEGER NOT NULL
) STRICT;
PRAGMA user_version = 2;
