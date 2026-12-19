# Mizan: Audit Report

Audited as a strict outside reviewer on 2026-12-19, using a fresh clone of the repository. Every claim below was checked by running a command or test, never assumed.

## Verdict: **Ready with warnings**

Every security check passes, and the project runs end to end from a fresh clone with no API key. The warnings are honest limits, not bugs:
1. Rain-check OFF did **not** raise false alarms (see Results).
2. The Mizan agent was evaluated in **mock** mode, so it scores the same as the rule baseline.
3. The tubewell case was never detected.

## Scorecard

### Security

| # | Check | Result | Evidence |
|---|---|---|---|
| 1 | No API key in git | ✅ | `git ls-files` tracks only `.env.example` (empty key). `git grep "sk-"` finds nothing. `git log -p --all \| grep sk-ant` finds nothing. `API_KEY` appears only as a variable name. `git check-ignore -v backend/.env` → ignored by `.gitignore:2`. |
| 2 | API bad inputs → 422, no stack traces | ✅ | `tests/test_api.py`: week `0`, `13` and `abc` → 422 with `{"error": ...}`, and the body has no "Traceback". There is a generic 500 handler, and `/docs` and `/openapi.json` are switched off. |
| 2 | CORS limited | ✅ | Only `http://localhost:5500` and `http://127.0.0.1:5500`, GET only. A test shows an `evil.example` origin gets no CORS header. |
| 2 | No endpoint starts runs | ✅ | Only 4 GET routes. `POST /api/run` → 405 (test). |
| 3 | SQL parameterised only | ✅ | `grep` finds no f-string or `.format` SQL in `backend/app`. Every query in `db.py` uses `?` placeholders. |
| 4 | No innerHTML/eval with data | ✅ | `grep innerHTML\|eval(\|insertAdjacentHTML\|document.write` in `frontend/` → only the comment saying it is not used. |
| 4 | XSS payload shows as text | ✅ | Headless Chromium test: `<img src=x onerror=alert(1)>` was injected into reasoning, the log and the findings. It displayed as plain text, 0 `<img>` elements were created and no alert fired. |
| 4 | CDN pinned | ✅ | Chart.js `4.4.1` with an SRI `sha384` hash plus `crossorigin`. Google Fonts are CSS only. |
| 5 | Guardrails block invented confidence | ✅ | `test_guardrail_fixes_invented_confidence`: an LLM claim of 0.99 is reset to the compute_confidence value (0.6). |
| 5 | Guardrails block illegal escalation | ✅ | `test_guardrail_blocks_illegal_escalation`: blocked below 0.50, blocked when jumping two steps (ignore → escalate), and blocked with no reason. A one-step move with a reason is allowed. |
| 5 | Budget cap works | ✅ | `test_budget_cap` (5 per week, per-run cap). `test_over_budget_uses_baseline`: with a cap of 3, the run uses ≤ 3 calls and falls back to the baseline. Bad JSON → one retry, then baseline. |

### Project

| # | Check | Result | Evidence |
|---|---|---|---|
| 1 | Fresh run: install, sim, test, eval | ✅ | In a fresh `git clone`, `make install`, `make sim` (0 tracked files changed, so output is deterministic), `make test` (**24 passed**) and `make eval` all completed. |
| 2 | Freeze hash matches | ✅ | `sha256sum simulator.py` = `ac055b4f…3902` = `FROZEN.sha256`. `git log --follow simulator.py` shows only the Prompt 1 commit. |
| 2 | Agent never reads the answer key | ✅ | `test_run_never_opens_ground_truth` spies on `open`, `Path.read_text` and `pd.read_csv` during a full season: observations.csv is read and ground_truth.json is never opened. Only `scoring.py` (and the simulator that writes it) mentions it. `store.py` refuses any path containing "ground_truth". |
| 2 | Agent never sees future weeks | ✅ | `test_store_blocks_future`: `Store` and every tool raise `FuturePeekError` for week > current week. |
| 3 | Results on test seeds | ✅ (reported) | See the table below. These are the real numbers. |
| 4 | Rain-check OFF raises false alarms | ⚠️ **No** | False alarms stayed at 0. The rain trap reached "re-check" on 1 of 3 seeds (seed 102) without the rain check, versus 0 of 3 with it, but never escalated. Reason: the rain dip lasts one week, and escalation needs ≥ 0.85 confidence, or ≥ 0.70 plus a previous flag. Soil moisture is also wet after heavy rain. |
| 5 | Replay mode works with the API off | ✅ | Headless test with uvicorn stopped: the badge shows **REPLAY**, the page loads from `data/run.json`, and there are no JS errors. With the API on, the badge shows **LIVE**. |
| 6 | Every screen and report says simulation / estimate | ✅ | Top bar "SIMULATION" pill, the disclaimer strip, a disclaimer in the drawer, the footer, every English and Urdu report ("Satellite-based estimate, not proof. Simulated data."), and `run.json` meta. |
| 7 | Definition of Done (the build prompts' "Done when" checks) | ✅ | See the checklist below. |

## Results table (test seeds 101, 102, 103)

| Config | Caught (avg) | False alarms (avg) | Avg weeks to detect | Tubewell case |
|---|---|---|---|---|
| Mizan agent (mock LLM) | 3/3 | 0 | 1.22 | 0/3 detected |
| Rule baseline | 3/3 | 0 | 1.22 | 0/3 detected |
| Rain-check OFF | 3/3 | 0 | 1.22 | 0/3 detected |

Per seed (caught / false alarms / weeks to detect): 101: 3/0/1.33 · 102: 3/0/1.00 · 103: 3/0/1.33, the same for all three configs. Rain and crop traps were correctly not escalated on every seed in every config.

Against the targets: 3/3 caught ✅, 0 false alarms ✅, ≤ 2 weeks to detect ✅.

## What I fixed during the build and audit

- The Urdu reports showed raw codes (`canal_missing`). They now use plain Urdu and English phrases.
- The mock LLM's reasoning was a generic line. It now copies the real tool explanations, with no maths.
- A test counted cloudy weeks as crop-check failures. It now only judges weeks with an NDVI reading.
- Rain-check OFF caused no false alarms. Instead of tuning to force one, I added a `traps_rechecked` metric and an honest finding that explains why.
- Added SRI to the Chart.js CDN tag. Switched off the FastAPI docs and OpenAPI routes on the read-only API.

## What's left

- Run `MODE=agent` once with a real key (optional). Until then, Mizan = baseline by design.
- 3 test seeds is a small sample. The averages are not statistically strong.
- The SQLite DB grows with every `make eval` (no cleanup). Fine for a demo.
- Pushing to GitHub needs the Claude GitHub App installed on the repo (blocked from the build session).

## Honest limits to tell the teacher

- **Simulated data.** Everything comes from a seeded simulator, not real satellites.
- **1-week NDVI delay.** Crops react to missing water about a week later, so detection averages 1.2 weeks after a shortfall starts.
- **Tubewells hide shortfalls.** Groundwater keeps crops green. Mizan missed the tubewell case on 3 of 3 seeds, and the soil "off-turn" signal is not used to raise a case on its own.
- **Confidence is a weighted estimate** (a hand-set logistic formula tuned on seeds 1–2), not a calibrated probability.
- **Real validation needs canal gauge data** (discharge at each outlet). That's the next phase.

## Definition of Done checklist

- [x] P1: `make install && make sim && make test` pass. Same seed gives the same file, 144 rows, no hidden columns, and the freeze hash matches.
- [x] P2: no future peeking. On seed 1 the rain trap → `rain_explains=True` and gram → `crop_explains=True`.
- [x] P3: `make run SEED=101 MODE=mock` prints 12 weekly lines and makes 144 decisions. A test proves ground_truth.json is never opened.
- [x] P4: `make eval` prints the table and honest findings. `frontend/data/run.json` is valid JSON with no NaN.
- [x] P5: `make serve` works. Tests cover health, week 5 and week 13 → 422.
- [x] P6: the dashboard is polished, the slider, Play and arrows work, the drawer opens, it works with the API stopped, and there are 0 console errors (desktop 1366px and phone 390px).
- [x] P7: this report. No ❌ in security.

## 5-minute demo script

1. **Problem (30 s):** "Under warabandi, tail-end farmers often get less water and have no proof. Mizan uses satellite evidence, simulated here, to flag where water probably didn't arrive."
2. **Run it live (30 s):** `make run SEED=101 MODE=mock`. Point out it runs 12 weeks by itself, with no human input.
3. **Dashboard, week 1 (30 s):** `make web`, open localhost:5500. All green. Point at the SIMULATION pill and the disclaimer. Press **Play**.
4. **Weeks 5–8 (90 s):** WC09 and WC12 (tail) and WC04 turn red. Click WC09: the NDVI line falls below peer-expected, soil stayed dry, no rain, so confidence is 99%. Open **Reports**: English and Urdu side by side.
5. **Traps (45 s):** Click WC05 (gram crop): less green, but crop type explains it, so it's ignored. Mention the rain trap (WC01, week 7) was also correctly ignored.
6. **Results tab (45 s):** 3/3 caught, 0 false alarms, about 1.2 weeks to detect, the same as the rule baseline (honest: the mock LLM follows the rules). Toggle **rain-check OFF**: no extra false alarm, and explain why (one-week dip + escalation needs 2 weeks of evidence).
7. **Honesty (30 s):** "Simulated data; tubewells hide shortfalls (0/3 detected); confidence is an estimate; real validation needs canal gauge data. That's the next phase."
