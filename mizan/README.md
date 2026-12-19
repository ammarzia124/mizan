# Mizan (میزان): Canal Water Fairness Auditor

*Every farmer's fair share of water.*

Mizan is an **autonomous agent** (not a chatbot). It runs once per simulated week, with no human input, over 12 watercourses on one canal. It checks whether each one got its scheduled water under *warabandi*. It can't see water, so it reads **simulated** satellite signals: crop greenness (NDVI), soil moisture after the water turn, rainfall and crop type. Each week it decides **ignore / recheck / escalate** with a confidence score, and writes English + Urdu reports for escalated cases.

> All data is simulated. Outputs are satellite-based estimates for review, not proof.

## Quick start

```bash
make install      # Python deps (Python 3.11+)
make sim          # generate fake satellite data (seeds 1, 2, 101, 102, 103)
make test         # run tests
make run SEED=101 MODE=mock   # one season, printed week by week
make eval         # compare Mizan vs rule baseline vs rain-check OFF, write run.json
make serve        # read-only API on http://127.0.0.1:8000
make web          # dashboard on http://localhost:5500 (works without the API)
```

No API key is needed: `LLM_PROVIDER=mock` is the default. To try the real agent (optional), set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY=...` in `backend/.env` (gitignored, never commit it), then run `make run MODE=agent` or `make eval`.

## How it works

- `simulator.py` makes the data and hides an answer key (3 shortfalls + rain, crop and tubewell traps). It is frozen (`database/simulations/FROZEN.sha256`).
- `store.py` is the only way the agent reads data (observations only, never the future).
- `tools.py` computes every number, and `confidence.py` turns evidence into a deterministic confidence.
- `agent.py` runs the weekly loop: triage → tools → decision → guardrails → memory.
- `scoring.py` is the only file that opens the answer key.

## Honest limits

- The data is simulated. Real validation needs canal gauge data.
- NDVI reacts to water with about a 1-week delay, so detection can't be instant.
- Tubewells (groundwater) can hide canal shortfalls. This is a known hard case.
- Confidence is a weighted estimate, not a calibrated probability.
- Cut for the one-day MVP: radar fallback for cloudy weeks, the broken-sensor trap, login and rate limiting. Only 3 test seeds are used.
