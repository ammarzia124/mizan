import pytest

from app import config, db


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path / "llm_cache")
    db.init_db()
    return tmp_path / "test.db"
