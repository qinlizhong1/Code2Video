import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

VALID = {
    "topic": "线性变换与矩阵",
    "target_audience": "高中生",
    "sections": [
        {"id": "section_1", "title": "引子", "lines": ["想象一张方格纸", "上面画着一个箭头"]},
    ],
}


class FakeManager:
    def __init__(self):
        self.calls = []

    def start(self, kind, cmd, mutex=None):
        self.calls.append({"kind": kind, "cmd": cmd, "mutex": mutex})
        return "job-1"


@pytest.fixture
def client(tmp_path, monkeypatch):
    import routers.scripts as rs
    from server import create_app

    (tmp_path / "scripts").mkdir()
    fake = FakeManager()
    app = create_app(jobs=fake, store_dir=tmp_path / "scripts")
    monkeypatch.setattr(rs, "TTS_CACHE_DIR", tmp_path / "tts_cache")

    # tts-preview 用假合成器(真 mp3)
    from pydub import AudioSegment

    def fake_synth(text, voice, out_path):
        AudioSegment.silent(200, frame_rate=24000).export(out_path, format="mp3")

    import tts_cache
    monkeypatch.setattr(rs, "synthesize", lambda t, v, d: tts_cache.synthesize(t, v, d, synth=fake_synth))

    c = TestClient(app)
    app.state.fake = fake
    return c


def test_put_then_get_roundtrip(client):
    r = client.put("/api/scripts/线性代数", json=VALID)
    assert r.status_code == 200
    r = client.get("/api/scripts/线性代数.json")
    assert r.status_code == 200
    assert r.json() == VALID


def test_put_invalid_schema_422(client):
    bad = {"sections": [{"id": "s1"}]}
    r = client.put("/api/scripts/broken", json=bad)
    assert r.status_code == 422


def test_generate_builds_gen_script_cmd(client):
    r = client.post("/api/scripts/generate", json={"topic": "傅里叶级数", "sections": 5, "audience": "高中生", "name": "fourier"})
    assert r.status_code == 200
    assert r.json() == {"job_id": "job-1"}
    call = client.app.state.fake.calls[0]
    assert call["kind"] == "script_gen"
    assert call["mutex"] is None
    assert "gen_script.py" in " ".join(call["cmd"])
    assert "--sections" in call["cmd"] and "5" in call["cmd"]
    assert any(str(p).endswith("scripts/fourier.json") for p in call["cmd"])


def test_generate_minutes_conversion(client):
    client.post("/api/scripts/generate", json={"topic": "x", "minutes": 1.0, "audience": "a", "name": "m1"})
    cmd = client.app.state.fake.calls[0]["cmd"]
    i = cmd.index("--sections")
    assert cmd[i + 1] == "2"  # 60s / 33s ≈ 1.8 → 2


def test_generate_resume_adds_from(client):
    client.put("/api/scripts/m1", json=VALID)
    client.post("/api/scripts/generate/resume", json={"name": "m1", "from_section": 2})
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert "--from" in cmd and "2" in cmd


def test_tts_preview_returns_audio(client):
    r = client.get("/api/scripts/tts-preview", params={"text": "测试", "voice": "zh-CN-XiaoxiaoNeural"})
    assert r.status_code == 200
    assert "audio" in r.headers["content-type"]
    assert len(r.content) > 100


def test_generate_missing_fields_422(client):
    r = client.post("/api/scripts/generate", json={"topic": "x"})
    assert r.status_code == 422


def test_resume_missing_script_422(client):
    r = client.post("/api/scripts/generate/resume", json={"name": "ghost", "from_section": 2})
    assert r.status_code == 422


def test_paintability_check(client, monkeypatch):
    class C:
        def __init__(self, text):
            class M: content = text
            class Ch: message = M()
            self.choices = [Ch()]

    monkeypatch.setattr("gpt_request.request_claude_token",
                        lambda prompt, max_tokens=4000: (C(
                            '[{"idx": 0, "ok": false, "issue": "抽象陈述无视觉事件", "suggestion": "改成具体动作"},'
                            ' {"idx": 1, "ok": true}]'), {"total_tokens": 10}))
    client.put("/api/scripts/p1", json=VALID)
    r = client.post("/api/scripts/p1/paintability")
    assert r.status_code == 200
    rows = r.json()
    assert rows[0]["ok"] is False and rows[0]["suggestion"]
    assert rows[1]["ok"] is True and "suggestion" not in rows[1]
    bad = client.post("/api/scripts/ghost/paintability")
    assert bad.status_code == 422
