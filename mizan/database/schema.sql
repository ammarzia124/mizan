CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    seed INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('agent', 'baseline', 'mock')),
    ablations TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'running',
    llm_calls INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    week INTEGER NOT NULL CHECK (week BETWEEN 1 AND 12),
    wc_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('ignore', 'recheck', 'escalate')),
    cause TEXT NOT NULL CHECK (cause IN ('water_shortfall', 'rain_effect', 'crop_difference', 'normal')),
    confidence REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    evidence TEXT NOT NULL DEFAULT '{}',
    reasoning TEXT NOT NULL DEFAULT '',
    decided_by TEXT NOT NULL,
    UNIQUE (run_id, week, wc_id)
);
CREATE TABLE IF NOT EXISTS reports (
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    week INTEGER NOT NULL CHECK (week BETWEEN 1 AND 12),
    wc_id TEXT NOT NULL,
    report_en TEXT NOT NULL,
    report_ur TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS weekly (
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    week INTEGER NOT NULL CHECK (week BETWEEN 1 AND 12),
    fairness_score REAL
);
CREATE TABLE IF NOT EXISTS results (
    run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
    json TEXT NOT NULL
);
