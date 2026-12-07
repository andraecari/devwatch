-- Set when someone hides an idle session on the dashboard. Cleared by the session's next status change.
ALTER TABLE sessions ADD COLUMN hidden_at TEXT;
