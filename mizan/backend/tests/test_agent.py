import builtins
import pathlib

import pandas as pd

from app import agent, config, db, llm

AGENT_FILES = ["agent.py", "llm.py", "tools.py", "confidence.py", "db.py", "export.py", "main.py"]


def test_agent_code_never_mentions_answer_key():
    for name in AGENT_FILES:
        p = config.BACKEND_DIR / "app" / name
        if p.exists():
            assert "ground_truth" not in p.read_text(), name


def test_run_never_opens_ground_truth(tmp_db, monkeypatch):
    opened = []
    real_open, real_read_csv = builtins.open, pd.read_csv
    real_read_text = pathlib.Path.read_text

    def spy_open(file, *a, **k):
        opened.append(str(file))
        return real_open(file, *a, **k)

    def spy_read_csv(path, *a, **k):
        opened.append(str(path))
        return real_read_csv(path, *a, **k)

    def spy_read_text(self, *a, **k):
        opened.append(str(self))
        return real_read_text(self, *a, **k)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(pd, "read_csv", spy_read_csv)
    monkeypatch.setattr(pathlib.Path, "read_text", spy_read_text)
    run_id = agent.run_season(101, "mock", verbose=False)
    assert len(db.get_decisions(run_id)) == 144
    assert any("observations.csv" in p for p in opened)
    assert not any("ground_truth" in p for p in opened)


def ref(action="recheck", conf=0.6):
    return {"wc_id": "WC09", "action": action, "cause": "water_shortfall", "confidence": conf,
            "evidence": {}, "reasoning": "rule", "decided_by": "baseline"}


def test_guardrail_fixes_invented_confidence():
    out = agent.apply_guardrails({"wc_id": "WC09", "action": "recheck", "confidence": 0.99,
                                  "cause": "water_shortfall", "reasoning": "x"}, ref())
    assert out["confidence"] == 0.6


def test_guardrail_blocks_illegal_escalation():
    weak = agent.apply_guardrails({"action": "escalate", "reasoning": "sure"}, ref("recheck", 0.45))
    assert weak["action"] == "recheck"
    jump = agent.apply_guardrails({"action": "escalate", "reasoning": "sure"}, ref("ignore", 0.9))
    assert jump["action"] == "ignore"
    no_reason = agent.apply_guardrails({"action": "escalate", "reasoning": ""}, ref("recheck", 0.8))
    assert no_reason["action"] == "recheck"
    ok = agent.apply_guardrails({"action": "escalate", "reasoning": "two dry weeks"}, ref("recheck", 0.8))
    assert ok["action"] == "escalate"


def test_bad_json_falls_back_to_baseline():
    assert llm.parse_decisions("not json") is None
    assert agent.apply_guardrails(None, ref())["decided_by"] == "baseline_fallback"


def test_budget_cap():
    b = llm.Budget(per_run=6, per_week=5)
    assert sum(b.take() for _ in range(10)) == 5
    b.new_week()
    assert sum(b.take() for _ in range(10)) == 1


def test_over_budget_uses_baseline(tmp_db, monkeypatch):
    monkeypatch.setattr(config, "MAX_LLM_CALLS_PER_RUN", 3)
    monkeypatch.setattr(llm.Budget.__init__, "__defaults__", (3, 5))
    run_id = agent.run_season(101, "mock", verbose=False)
    by = {d["decided_by"] for d in db.get_decisions(run_id)}
    assert "baseline_fallback" in by
    assert db.get_run(run_id)["llm_calls"] <= 3
