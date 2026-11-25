import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class FakeManager:
    def __init__(self):
        self.calls = []
        self.jobs = {}

    def start(self, kind, cmd, mutex=None):
        self.calls.append({"kind": kind, "cmd": cmd, "mutex": mutex})
        return "job-42"

    def get(self, job_id):
        if job_id != "job-42":
            return None
        return {"id": job_id, "status": "running"}

    def list(self):
        return []

    def log_tail(self, job_id, n=500):
        return ["echo hi"]

    def cancel(self, job_id):
        return True

    def remove(self, job_id):
        j = self.jobs.get(job_id)
        if not j:
            return "missing"
        if j["status"] == "running":
            return "running"
        del self.jobs[job_id]
        return "ok"

    def events(self, job_id):
        yield {"log": "echo hi"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    from server import create_app

    cases_root = tmp_path / "CASES"
    cases_root.mkdir()
    (cases_root / "P1_CLAUDE" / "0-主题" / "media" / "videos" / "section_1" / "480p15").mkdir(parents=True)
    video = cases_root / "P1_CLAUDE" / "0-主题" / "media" / "videos" / "section_1" / "480p15" / "Section1Scene.mp4"
    video.write_bytes(b"\x00" * 3000)
    (cases_root / "P1_CLAUDE" / "0-主题" / "storyboard.json").write_text(
        '{"sections": [{"id": "section_1", "title": "t", "lecture_lines": ["l"], "animations": ["a"]}]}', encoding="utf-8"
    )

    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "s1.json").write_text(
        '{"topic": "T", "target_audience": "a", "sections": [{"id": "section_1", "title": "t", "lines": ["l"]}]}',
        encoding="utf-8",
    )

    fake = FakeManager()
    app = create_app(jobs=fake, store_dir=scripts_dir, cases_root=cases_root)
    app.state.fake = fake
    return TestClient(app)


def test_pipeline_cmd_assembly(client):
    r = client.post("/api/jobs/pipeline", json={"script_name": "s1.json", "prefix": "PX", "feedback": True})
    assert r.status_code == 200 and r.json() == {"job_id": "job-42"}
    call = client.app.state.fake.calls[0]
    assert call["mutex"] == "pipeline"
    cmd = call["cmd"]
    assert "agent.py" in cmd and "--script_file" in cmd and "PX" in cmd and "--use_feedback" in cmd


def test_pipeline_cmd_no_feedback_flag(client):
    client.post("/api/jobs/pipeline", json={"script_name": "s1.json", "prefix": "PX", "feedback": False})
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert "--no_feedback" in cmd and "--use_feedback" not in cmd


def test_postprocess_cmd_includes_tts_cache(client):
    r = client.post("/api/jobs/postprocess", json={"case_dir": "P1_CLAUDE/0-主题"})
    assert r.status_code == 200
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert "postprocess_voice.py" in cmd and "--tts-cache" in cmd


def test_regen_cmd_assembly(client):
    r = client.post("/api/jobs/regen", json={"case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1"})
    assert r.status_code == 200
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert "--regen_section" in cmd and "section_1" in cmd and "--case_dir" in cmd


def test_media_range_request_206(client):
    rel = "P1_CLAUDE/0-主题/media/videos/section_1/480p15/Section1Scene.mp4"
    r = client.get(f"/api/cases-media/{rel}", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206
    assert "Content-Range" in r.headers
    assert len(r.content) == 100


def test_path_escape_forbidden(client):
    r = client.post("/api/jobs/postprocess", json={"case_dir": "../../etc"})
    assert r.status_code == 403
    r = client.get("/api/cases-media/../../etc/passwd")
    assert r.status_code in (403, 404)


def test_jobs_sse_endpoint(client):
    with client.stream("GET", "/api/jobs/job-42/events") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        # 只取开头即可(SSE 为无限流)
    assert True


def test_sibling_dir_escape_forbidden(tmp_path):
    # CASES-evil 以 "CASES" 开头,startswith 判断会被绕过;TestClient 会归一化 ..,
    # 因此直接对护栏函数断言。修复前:startswith 放行;修复后:is_relative_to 拒绝。
    import pytest as _pytest
    from fastapi import HTTPException

    from routers.cases import _resolve_media
    from routers.jobs import _resolve_case

    class _Req:
        class app:
            class state:
                cases_root = tmp_path / "CASES"

    with _pytest.raises(HTTPException) as exc:
        _resolve_case(_Req(), "../CASES-evil")
    assert exc.value.status_code == 403
    with _pytest.raises(HTTPException) as exc:
        _resolve_media(_Req(), "../CASES-evil/secret.mp4")
    assert exc.value.status_code == 403


def test_pipeline_cmd_engine_flag(client):
    client.post("/api/jobs/pipeline", json={"script_name": "s1.json", "prefix": "P", "feedback": False, "engine": "blender"})
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert "--engine" in cmd and "blender" in cmd
    # 缺省 manim
    client.post("/api/jobs/pipeline", json={"script_name": "s1.json", "prefix": "P2", "feedback": False})
    cmd2 = client.app.state.fake.calls[1]["cmd"]
    assert "--engine" not in cmd2


def test_pipeline_cmd_lecture_panel_flag(client):
    client.post("/api/jobs/pipeline", json={"script_name": "s1.json", "prefix": "P", "feedback": False, "lecture_panel": True})
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert "--lecture_panel" in cmd
    # 缺省纯净模式:不传该旗标
    client.post("/api/jobs/pipeline", json={"script_name": "s1.json", "prefix": "P2", "feedback": False})
    cmd2 = client.app.state.fake.calls[1]["cmd"]
    assert "--lecture_panel" not in cmd2


def test_regen_cmd_lecture_panel_flag(client):
    client.post("/api/jobs/regen", json={"case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1", "lecture_panel": True})
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert "--lecture_panel" in cmd


def test_review_frames_endpoint(client, tmp_path):
    # 造真小视频(2s)替换假 mp4
    video = tmp_path / "CASES" / "P1_CLAUDE" / "0-主题" / "media" / "videos" / "section_1" / "480p15" / "Section1Scene.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=2:size=320x180:rate=10",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    (tmp_path / "CASES" / "P1_CLAUDE" / "0-主题" / "narration_script.json").write_text(
        '{"topic": "T", "sections": [{"id": "section_1", "title": "t", "lines": ["行一", "行二"]}]}', encoding="utf-8")

    r = client.get("/api/cases/review", params={"path": str(tmp_path / "CASES" / "P1_CLAUDE" / "0-主题"), "section": "section_1"})
    assert r.status_code == 200
    rows = r.json()["rows"]
    assert len(rows) == 2
    assert rows[0]["line"] == "行一" and abs(rows[0]["t"] - 0.5) < 0.1
    for row in rows:
        p = tmp_path / "CASES" / row["frame_rel"]
        assert p.exists() and p.stat().st_size > 1000


def test_code_only_job_cmd(client, tmp_path):
    hand = tmp_path / "CASES" / "HAND" / "demo"
    hand.mkdir(parents=True)
    (hand / "outline.json").write_text('{"topic": "T", "engine": "remotion"}', encoding="utf-8")
    r = client.post("/api/jobs/code_only", json={"case_dir": "HAND/demo", "force": True})
    assert r.status_code == 200
    call = client.app.state.fake.calls[0]
    cmd = call["cmd"]
    assert cmd[1:4] == ["agent.py", "--code_only", "--case_dir"]
    assert cmd[4].endswith("HAND/demo")
    assert cmd[cmd.index("--engine") + 1] == "remotion"
    assert "--force_code_render" in cmd and call["mutex"] == "pipeline"


def test_code_only_job_defaults_and_404(client, tmp_path):
    hand = tmp_path / "CASES" / "HAND" / "demo"
    hand.mkdir(parents=True)
    (hand / "outline.json").write_text('{"topic": "T"}', encoding="utf-8")  # 无 engine 键
    r = client.post("/api/jobs/code_only", json={"case_dir": "HAND/demo"})
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert cmd[cmd.index("--engine") + 1] == "manim" and "--force_code_render" not in cmd
    assert client.post("/api/jobs/code_only", json={"case_dir": "HAND/ghost"}).status_code == 404


def test_pipeline_feedback_default_on(client):
    client.post("/api/jobs/pipeline", json={"script_name": "s1.json", "prefix": "PD"})
    cmd = client.app.state.fake.calls[0]["cmd"]
    assert "--use_feedback" in cmd and "--no_feedback" not in cmd   # API 默认与前端表单一致


def test_jobs_pass_settings_voice(client, tmp_path, monkeypatch):
    """A4:设置页音色须传导到管线预合成(--tts_voice)与配音(--voice),否则预算与配音语速不一致。"""
    import json
    settings = tmp_path / "gui_settings.json"
    settings.write_text(json.dumps({"tts_voice": "zh-CN-YunyangNeural"}), encoding="utf-8")
    (tmp_path / "CASES" / "HAND").mkdir(parents=True, exist_ok=True)
    (tmp_path / "CASES" / "HAND" / "demo").mkdir()
    (tmp_path / "CASES" / "HAND" / "demo" / "outline.json").write_text('{"topic": "T"}')
    from routers import jobs as rj
    monkeypatch.setattr(rj, "_settings_voice", lambda request: "zh-CN-YunyangNeural")
    r = client.post("/api/jobs/pipeline", json={"script_name": "s1.json", "prefix": "PV"})
    cmd = client.app.state.fake.calls[0]["cmd"]
    i = cmd.index("--tts_voice")
    assert cmd[i + 1] == "zh-CN-YunyangNeural"
    r2 = client.post("/api/jobs/postprocess", json={"case_dir": "HAND/demo"})
    cmd2 = client.app.state.fake.calls[1]["cmd"]
    j = cmd2.index("--voice")
    assert cmd2[j + 1] == "zh-CN-YunyangNeural"


def test_job_log_polling_endpoint(client):
    """轮询日志端点:SSE 的替代,应用层零长连接(根治多标签页占满连接槽)。"""
    r = client.get("/api/jobs/job-42/log")
    assert r.status_code == 200
    data = r.json()
    assert any(m.get("log") == "echo hi" for m in data)
    r404 = client.get("/api/jobs/nope/log")
    assert r404.status_code == 404


def test_patch_job_cmd(client):
    """B3 GUI 入口:行块局部 patch 任务(与 pipeline 共用互斥锁)。"""
    r = client.post("/api/jobs/patch", json={"case_dir": "P1_CLAUDE/0-主题", "section_id": "section_5",
                                             "line_no": 3, "instruction": "箭头应从客户端指向服务器"})
    assert r.status_code == 200 and r.json() == {"job_id": "job-42"}
    call = client.app.state.fake.calls[-1]
    assert call["mutex"] == "pipeline" and call["kind"] == "patch"
    cmd = call["cmd"]
    assert "--patch_line" in cmd and "section_5:3" in cmd
    assert "--instruction" in cmd and "客户端" in " ".join(cmd)
