PY ?= python3
SEED ?= 101
MODE ?= mock

.PHONY: install sim run eval serve web test

install:
	$(PY) -m pip install -r backend/requirements.txt

sim:
	cd backend && $(PY) -m app.simulator

run:
	cd backend && $(PY) -m app.agent --seed $(SEED) --mode $(MODE)

eval:
	cd backend && $(PY) -m app.export

serve:
	cd backend && $(PY) -m uvicorn app.main:app --host 127.0.0.1 --port 8000

web:
	$(PY) -m http.server 5500 -d frontend

test:
	cd backend && $(PY) -m pytest -q
