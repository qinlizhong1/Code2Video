import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from server import create_app


def test_health_and_static():
    client = TestClient(create_app())
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    r = client.get("/")
    assert r.status_code == 200
    assert '<div id="app">' in r.text


def test_index_no_cache_header():
    r = TestClient(create_app()).get("/")
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "no-cache"
    assert "manual-page" in r.text  # 新组件入口随文档下发
