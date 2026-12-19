# Project: Mizan — Canal Water Fairness Auditor (one-day MVP)

You are a senior engineer helping me build a course project TODAY. Keep everything simple, working and clean. Don't add features I didn't ask for. Prefer fewer files and less code.

## What Mizan is
An AUTONOMOUS AGENT (not a chatbot) that runs once per simulated week with no human input. It checks whether each of 12 watercourses on one canal got its scheduled water under warabandi (Pakistan's fixed water rotation). It can't see water, so it uses FAKE satellite data: crop greenness (NDVI), soil moisture after the water turn, rainfall and crop type. Each week, for each watercourse, it chooses: ignore, recheck or escalate, with a confidence score. Escalated cases get a short report in English and Urdu, always labelled "Satellite-based estimate, not proof. Simulated data."

## World
- WC01–WC04 head, WC05–WC08 middle, WC09–WC12 tail. 12 weeks.
- Each seed hides an answer key: 3 real shortfalls + traps (rain, crop, tubewell).

## Golden rules
1. The LLM never does maths. Python tools compute every number.
2. The agent never reads the answer key. Agent code reads data only through `backend/app/store.py` (observations.csv only). Only `scoring.py` may open ground_truth.json.
3. The simulator is frozen after Prompt 1. Never change it to improve scores.
4. No secrets in code, frontend or git. Only `backend/.env` (gitignored).
5. Default LLM_PROVIDER=mock, so everything works without an API key.
6. Frontend shows all text with `textContent`, never `innerHTML`.

## Stack
Python 3.11, NumPy, Pandas, FastAPI, SQLite (sqlite3), pytest. Optional `anthropic` SDK. Plain HTML + CSS + vanilla JS + Chart.js (CDN, pinned). No React, no agent frameworks.

## Names (use exactly)
Actions: ignore | recheck | escalate. Causes: water_shortfall | rain_effect | crop_difference | normal.
UI status: fine (green) | recheck (amber) | escalated (red).
Modes: agent | baseline | mock.

## Style
Type hints, short functions, parameterised SQL only, paths from config.py. After each prompt, run its "Done when" checks and show me the output, then commit with a clear message.
