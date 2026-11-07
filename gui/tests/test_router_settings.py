import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def client(tmp_path, monkeypatch):
    from routers import settings as rs
    from server import create_app

    api_config = tmp_path / "api_config.json"
    api_config.write_text(json.dumps({
        "claude": {"base_url": "https://api.deepseek.com", "api_key": "sk-test1234567890abcd"},
        "gemini": {"base_url": "https://open.bigmodel.cn/api/paas/v4", "api_key": "zhipu.key123"},
        "iconfinder": {"api_key": "x"},
    }), encoding="utf-8")

    class FakePing:
        def __init__(self):
            self.results = {"deepseek": "ok", "zhipu": "ok"}

        def __call__(self, name, config):
            return self.results[name]

    fake_ping = FakePing()
    monkeypatch.setattr(rs, "ping_provider", fake_ping)

    import jobs as jobs_mod
    real_init = jobs_mod.JobManager.__init__

    def no_recover(self, *a, **k):
        pass

    monkeypatch.setattr(jobs_mod.JobManager, "recover", no_recover)

    app = create_app(store_dir=tmp_path / "scripts", cases_root=tmp_path / "CASES")
    app.state.api_config = api_config
    app.state.gui_settings = tmp_path / "gui_settings.json"
    (tmp_path / "scripts").mkdir(exist_ok=True)
    (tmp_path / "CASES").mkdir(exist_ok=True)
    return TestClient(app)


def test_get_settings_masks_keys(client):
    r = client.get("/api/settings")
    assert r.status_code == 200
    data = r.json()
    assert data["keys"]["claude"]["api_key"].startswith("sk-test1")
    assert "*" in data["keys"]["claude"]["api_key"]
    assert data["keys"]["claude"]["base_url"] == "https://api.deepseek.com"


def test_put_settings_updates_base_url(client):
    r = client.put("/api/settings", json={"keys": {"claude": {"base_url": "https://api.deepseek.com/v1"}}})
    assert r.status_code == 200
    cfg = json.loads(Path(client.app.state.api_config).read_text(encoding="utf-8"))
    assert cfg["claude"]["base_url"] == "https://api.deepseek.com/v1"
    # 未提交 api_key 时不覆盖已有 key
    assert cfg["claude"]["api_key"] == "sk-test1234567890abcd"


def test_tts_and_subtitle_settings_roundtrip(client):
    client.put("/api/settings", json={"tts_voice": "zh-CN-YunxiNeural", "subtitle": {"font": "PingFang SC", "size": 18, "margin": 20}})
    data = client.get("/api/settings").json()
    assert data["tts_voice"] == "zh-CN-YunxiNeural"
    assert data["subtitle"]["size"] == 18


def test_ping_keys(client):
    r = client.post("/api/settings/test-keys")
    assert r.status_code == 200
    assert r.json() == {"deepseek": "ok", "zhipu": "ok"}
