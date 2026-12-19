"""Central config: loads backend/.env and builds every path."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
load_dotenv(BACKEND_DIR / ".env")

DATABASE_DIR = ROOT_DIR / "database"
SIM_DIR = DATABASE_DIR / "simulations"
EXPORTS_DIR = DATABASE_DIR / "exports"
LLM_CACHE_DIR = DATABASE_DIR / "llm_cache"
DB_PATH = DATABASE_DIR / "mizan.db"
SCHEMA_PATH = DATABASE_DIR / "schema.sql"
FROZEN_HASH_PATH = SIM_DIR / "FROZEN.sha256"
FRONTEND_DATA_DIR = ROOT_DIR / "frontend" / "data"
SIMULATOR_PATH = BACKEND_DIR / "app" / "simulator.py"

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock").strip() or "mock"
LLM_MODEL = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
MAX_LLM_CALLS_PER_RUN = int(os.getenv("MAX_LLM_CALLS_PER_RUN", "60"))

DEV_SEEDS = [1, 2]
TEST_SEEDS = [101, 102, 103]
ALL_SEEDS = DEV_SEEDS + TEST_SEEDS
DEMO_SEED = 101
N_WEEKS = 12
WC_IDS = [f"WC{i:02d}" for i in range(1, 13)]


def seed_dir(seed: int) -> Path:
    return SIM_DIR / f"seed_{seed:03d}"
