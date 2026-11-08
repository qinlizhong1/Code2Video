"""B 区:波形 peaks + timeline 聚合端点 + override 保存 + retime 任务。"""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from timeline import merge_scene, scene_entry


@pytest.fixture
def client(tmp_path):
    from server import create_app
    from test_router_jobs import FakeManager

    cases_root = tmp_path / "CASES"
    case = cases_root / "P1_CLAUDE" / "0-主题"
    (case / "media/videos/section_1/480p15").mkdir(parents=True)
    video = case / "media/videos/section_1/480p15/Section1Scene.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "testsrc=duration=2:size=320x180:rate=15",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-pix_fmt", "yuv420p", "-shortest", str(video)], check=True)
    (case / "storyboard.json").write_text(
        '{"sections": [{"id": "section_1", "title": "t", "lecture_lines": ["行一", "行二"], '
        '"animations": ["a"]}]}', encoding="utf-8")
    (case / "outline.json").write_text('{"topic": "T"}', encoding="utf-8")
    merge_scene(case / "timeline.json", "manim", 15,
                scene_entry("section_1", "t", ["行一", "行二"], [30, 30], 69, video=str(video)))
    (case / "T.zh.srt").write_text(
        "1\n00:00:00,000 --> 00:00:02,000\n行一\n\n2\n00:00:02,000 --> 00:00:04,000\n行二\n\n",
        encoding="utf-8")

    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    fake = FakeManager()
    app = create_app(jobs=fake, store_dir=scripts_dir, cases_root=cases_root)
    app.state.fake = fake
    return TestClient(app)


def test_peaks_basic(tmp_path):
    import waveform
    video = tmp_path / "CASES/P1_CLAUDE/0-主题/media/videos/section_1/480p15/Section1Scene.mp4"
    # 直接借用 fixture 造的视频?fixture 属于 client;这里自造一个 1s 正弦
    v = tmp_path / "tone.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-af", "volume=6", "-c:a", "aac", str(v)], check=True)
    peaks = waveform.peaks(v, tmp_path / "wave.json", buckets_per_s=10)
    assert len(peaks) == 10
    assert all(0 <= p <= 100 for p in peaks)
    assert any(p > 10 for p in peaks)
    # 二次调用直接读缓存
    import json as _json
    cached = _json.loads((tmp_path / "wave.json").read_text(encoding="utf-8"))
    assert cached["peaks"] == peaks


def test_get_timeline_endpoint(client):
    r = client.get("/api/cases/timeline", params={"path": "P1_CLAUDE/0-主题"})
    assert r.status_code == 200
    data = r.json()
    assert data["timeline"]["scenes"][0]["scene_id"] == "section_1"
    assert len(data["srt"]) == 2 and data["srt"][0]["text"] == "行一"
    assert len(data["peaks"]) > 0
    assert data["overrides"] == {}


def test_post_override_valid_and_invalid(client):
    r = client.post("/api/cases/timeline-override", json={
        "case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1", "line_frames": [40, 50]})
    assert r.status_code == 200
    r2 = client.post("/api/cases/timeline-override", json={
        "case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1", "line_frames": [40]})
    assert r2.status_code == 400


def test_post_retime_job(client):
    r = client.post("/api/jobs/retime", json={
        "case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1", "line_frames": [40, 50]})
    assert r.status_code == 200
    call = client.app.state.fake.calls[0]
    cmd = call["cmd"]
    assert "--retime_section" in cmd and "section_1" in cmd
    i = cmd.index("--line_frames")
    assert cmd[i + 1] == "40,50"
    assert call["mutex"] == "pipeline"
