"""retime:契约改写后直渲染路径(渲染本身由 E2E 覆盖,此处测编排逻辑)。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import RunConfig, TeachingVideoAgent


def _agent(tmp_path, monkeypatch, renders_ok=True):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}
    inst._timing_retried = set(); inst.learning_topic = "t"
    (tmp_path / "storyboard.json").write_text(
        '{"sections": [{"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], '
        '"animations": ["x"]}], "topic": "t"}', encoding="utf-8")
    (tmp_path / "section_1.py").write_text(
        "LINE_FRAMES = [30, 40]\nFRAME_END = 79\nFPS = 15\n# anim\n", encoding="utf-8")

    def fake_run(cmd, **kw):
        class R:
            returncode = 0 if renders_ok else 1
            stdout = ""; stderr = "boom" if not renders_ok else ""
        out = tmp_path / "media/videos/section_1/480p15/Section1Scene.mp4"
        if renders_ok:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"\x00" * 3000)
        return R()

    monkeypatch.setattr(agent.subprocess, "run", fake_run)
    monkeypatch.setattr(agent, "check_section_timing",
                        lambda v, f, fps=15: {"ok": True, "budget_s": 8, "actual_s": 8, "frozen": []})
    return inst


def test_retime_rewrites_and_records(tmp_path, monkeypatch):
    inst = _agent(tmp_path, monkeypatch)
    video = inst.retime_section("section_1", [50, 60])
    assert video and video.exists()
    assert "LINE_FRAMES = [50, 60]" in (tmp_path / "section_1.py").read_text(encoding="utf-8")
    from timeline import load_overrides
    assert load_overrides(tmp_path)["section_1"]["line_frames"] == [50, 60]
    import json
    tl = json.loads((tmp_path / "timeline.json").read_text(encoding="utf-8"))
    assert tl["scenes"][0]["manual"] is True and tl["scenes"][0]["line_frames"] == [50, 60]


def test_retime_without_contract_raises(tmp_path, monkeypatch):
    inst = _agent(tmp_path, monkeypatch)
    (tmp_path / "section_1.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="契约"):
        inst.retime_section("section_1", [50, 60])


def test_retime_render_failure_raises(tmp_path, monkeypatch):
    inst = _agent(tmp_path, monkeypatch, renders_ok=False)
    with pytest.raises(RuntimeError):
        inst.retime_section("section_1", [50, 60])


def test_cli_retime_args(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent.py", "--knowledge_point", "x",
                                      "--retime_section", "section_1",
                                      "--case_dir", "/tmp/c", "--line_frames", "30,40"])
    a = agent.build_and_parse_args()
    assert a.retime_section == "section_1" and a.line_frames == "30,40"
