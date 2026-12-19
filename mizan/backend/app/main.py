"""Read-only API. No endpoint starts runs: runs happen from the terminal."""
import json

from fastapi import FastAPI, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import config

app = FastAPI(title="Mizan API", version="1.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5500", "http://127.0.0.1:5500"],
                   allow_methods=["GET"], allow_headers=[])


@app.exception_handler(RequestValidationError)
async def bad_input(_: Request, __: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": "Invalid input. Week must be an integer from 1 to 12."})


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.exception_handler(Exception)
async def server_error(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"error": "Internal error."})


def load_run() -> dict | None:
    path = config.EXPORTS_DIR / "run.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def no_run() -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": "No run yet. Run `make eval` first."})


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "mode": config.LLM_PROVIDER}


@app.get("/api/run")
def get_run():
    return load_run() or no_run()


@app.get("/api/week/{n}")
def get_week(n: int = Path(ge=1, le=12)):
    run = load_run()
    if run is None:
        return no_run()
    w = run["weeks"][n - 1]
    return {"week": n, "fairness_score": w["fairness_score"], "tiles": w["tiles"],
            "log": w["log"], "reports": w["reports"]}


@app.get("/api/results")
def get_results():
    run = load_run()
    if run is None:
        return no_run()
    return {"results": run["results"], "rain_check_off": run["rain_check_off"]["results"],
            "evaluation": run["evaluation"]}
