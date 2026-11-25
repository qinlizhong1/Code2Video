"""--code_only:编排与纯函数(真实渲染由 E2E 覆盖,参照 test_retime.py)。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import parse_line_frames_constant, synthesize_storyboard_from_code, find_section_video


def test_parse_line_frames():
    assert parse_line_frames_constant("LINE_FRAMES = [30, 40, 55]\nFRAME_END = 129\n") == [30, 40, 55]
    assert parse_line_frames_constant("LINE_FRAMES = [30, 40,]") == [30, 40]        # 尾逗号
    assert parse_line_frames_constant("LINE_FRAMES = [30, x]") is None              # 非整数
    assert parse_line_frames_constant("FRAME_END = 100\n") is None                  # 无常量


def test_synthesize_numeric_order(tmp_path):
    for sid in ("section_2", "section_10", "section_1"):
        (tmp_path / f"{sid}.py").write_text("x=1\n", encoding="utf-8")
    sb = synthesize_storyboard_from_code(tmp_path, "manim")
    assert [s["id"] for s in sb["sections"]] == ["section_1", "section_2", "section_10"]
    sec = sb["sections"][0]
    assert sec["title"] == "section_1" and sec["lecture_lines"] == [] and sec["animations"] == []


def test_synthesize_remotion_ignores_py(tmp_path):
    (tmp_path / "section_1.tsx").write_text("x\n", encoding="utf-8")
    (tmp_path / "section_2.py").write_text("x\n", encoding="utf-8")  # manim 残留,应被忽略
    sb = synthesize_storyboard_from_code(tmp_path, "remotion")
    assert [s["id"] for s in sb["sections"]] == ["section_1"]


def test_find_section_video_quality_loop(tmp_path):
    p = tmp_path / "media/videos/section_1/480p15/Section1Scene.mp4"
    p.parent.mkdir(parents=True); p.write_bytes(b"v")
    assert find_section_video(tmp_path, "section_1") == p
    assert find_section_video(tmp_path, "section_2") is None


import json
import agent as agent_mod
from agent import RunConfig, TeachingVideoAgent


def _inst(tmp_path):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(engine="manim"); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}
    inst.learning_topic = tmp_path.name; inst._timing_retried = set()
    (tmp_path / "storyboard.json").write_text(json.dumps(
        {"sections": [{"id": "section_1", "title": "一", "lecture_lines": ["行一", "行二"], "animations": []},
                      {"id": "section_2", "title": "二", "lecture_lines": [], "animations": []}]},
        ensure_ascii=False), encoding="utf-8")
    for sid in ("section_1", "section_2"):
        (tmp_path / f"{sid}.py").write_text(
            f"LINE_FRAMES = [30, 40]\nFRAME_END = 79\n# {sid}\n", encoding="utf-8")
    return inst


def test_code_only_renders_and_merges(tmp_path, monkeypatch):
    inst, renders = _inst(tmp_path), []
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"merged"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        sid = Path(cmd[2]).stem                                # manim -ql <file> <Scene>
        renders.append(sid)
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"v" * 3000)
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    video = inst.code_only_run()
    assert video.exists() and video.name.endswith("_silent.mp4")
    assert renders == ["section_1", "section_2"]              # 两节都渲了,storyboard 序
    tl = json.loads((tmp_path / "timeline.json").read_text(encoding="utf-8"))
    assert [s["scene_id"] for s in tl["scenes"]] == ["section_1"]   # section_2 空 lines 跳过入册
    assert tl["scenes"][0]["manual"] is True and tl["scenes"][0]["line_frames"] == [30, 40]
    assert (tmp_path / ".code_only_engine").read_text(encoding="utf-8") == "manim"


def test_code_only_incremental_skip(tmp_path, monkeypatch):
    inst = _inst(tmp_path)
    (tmp_path / ".code_only_engine").write_text("manim", encoding="utf-8")  # 标记匹配→增量生效
    fresh = tmp_path / "media/videos/section_1/480p15/Section1Scene.mp4"
    fresh.parent.mkdir(parents=True); fresh.write_bytes(b"v")
    import os, time
    os.utime(fresh, (time.time() + 10, time.time() + 10))     # mp4 比代码新 → 跳过
    calls = []
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        calls.append(Path(cmd[2]).stem)
        sid = Path(cmd[2]).stem
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"v")
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    inst.code_only_run()
    assert calls == ["section_2"]                              # section_1 被跳过


def test_code_only_engine_change_forces_full(tmp_path, monkeypatch):
    inst = _inst(tmp_path)
    (tmp_path / ".code_only_engine").write_text("remotion", encoding="utf-8")  # 标记不符
    for sid in ("section_1", "section_2"):                    # 两节都有新鲜 mp4
        p = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        p.parent.mkdir(parents=True); p.write_bytes(b"v")
    calls = []
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        sid = Path(cmd[2]).stem
        calls.append(sid)
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.write_bytes(b"v2"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    inst.code_only_run()
    assert len(calls) == 2                                     # 标记不符 → 全渲
    inst.code_only_run(force=True)                             # force 同样忽略增量
    assert len(calls) == 4


def test_code_only_missing_code_fails_fast(tmp_path):
    inst = _inst(tmp_path); (tmp_path / "section_2.py").unlink()
    import pytest
    with pytest.raises(ValueError, match="section_2"):
        inst.code_only_run()


def test_code_only_render_failure_raises(tmp_path, monkeypatch):
    inst = _inst(tmp_path)
    monkeypatch.setattr(agent_mod.subprocess, "run",
        lambda cmd, **kw: type("R", (), {"returncode": 1, "stderr": "boom", "stdout": ""})())
    import pytest
    with pytest.raises(RuntimeError, match="boom"):
        inst.code_only_run()


def test_merge_silent_safe_name(tmp_path, monkeypatch):
    v = tmp_path / "a.mp4"; v.write_bytes(b"v")
    def fake_run(cmd, **kw):
        Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    out = agent_mod.merge_silent(tmp_path, [v], "傅里叶 级数/入门")
    assert out.exists() and " " not in out.name and "/" not in out.name and out.name.endswith("_silent.mp4")


def test_code_only_synthesizes_storyboard_when_absent(tmp_path, monkeypatch):
    inst = _inst(tmp_path); (tmp_path / "storyboard.json").unlink()
    (tmp_path / "section_10.py").write_text(                  # 数字序钉子:10 > 2
        "LINE_FRAMES = [30]\nFRAME_END = 39\n", encoding="utf-8")
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        sid = Path(cmd[2]).stem
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"v")
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    video = inst.code_only_run()
    assert video.exists()
    sb = json.loads((tmp_path / "storyboard.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in sb["sections"]] == ["section_1", "section_2", "section_10"]


def test_cli_code_only_args(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent.py", "--code_only", "--case_dir", "/tmp/c",
                                      "--engine", "remotion", "--force_code_render"])
    a = agent_mod.build_and_parse_args()
    assert a.code_only is True and a.force_code_render is True


def test_validate_code_only_args_mutual_exclusion():
    import argparse, pytest
    ns = argparse.Namespace(code_only=True, script_file="x.json",
                            regen_section=None, retime_section=None, patch_line=None, case_dir="/tmp")
    with pytest.raises(SystemExit, match="互斥|script_file"):
        agent_mod.validate_code_only_args(ns)
    ns.script_file = None
    agent_mod.validate_code_only_args(ns)          # 合法组合不抛
    ns.case_dir = None
    with pytest.raises(SystemExit, match="case_dir"):
        agent_mod.validate_code_only_args(ns)


def test_code_only_empty_storyboard_fails_fast(tmp_path):
    """空 sections 的 storyboard 应在编排期报清楚,而非跑到 ffmpeg 合并才报错。"""
    import pytest
    inst = _inst(tmp_path)
    (tmp_path / "section_1.py").unlink(); (tmp_path / "section_2.py").unlink()  # 无代码文件也不该走到合并
    (tmp_path / "storyboard.json").write_text('{"sections": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="sections|没有节"):
        inst.code_only_run()


def test_merge_silent_escapes_single_quote(tmp_path, monkeypatch):
    """concat 清单中的单引号必须转义,否则 ffmpeg 解析破格式。"""
    q = tmp_path / "a'b.mp4"; q.write_bytes(b"v")
    def fake_run(cmd, **kw):
        Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    agent_mod.merge_silent(tmp_path, [q], "t")
    line = (tmp_path / "video_list_code_only.txt").read_text(encoding="utf-8").strip()
    assert line == "file 'a'\\''b.mp4'"


def test_code_only_writes_outline_when_absent(tmp_path, monkeypatch):
    """postprocess 硬依赖 outline.json 取 topic;code_only 应替手工 case 补一份最小的。"""
    inst = _inst(tmp_path)
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        sid = Path(cmd[2]).stem
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"v")
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    video = inst.code_only_run()
    outline = json.loads((tmp_path / "outline.json").read_text(encoding="utf-8"))
    assert outline["topic"] == tmp_path.name and video.name.startswith(tmp_path.name)


def test_code_only_preserves_existing_outline(tmp_path, monkeypatch):
    (tmp_path / "outline.json").write_text('{"topic": "已有主题"}', encoding="utf-8")
    inst = _inst(tmp_path)
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        sid = Path(cmd[2]).stem
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"v")
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    video = inst.code_only_run()
    assert "已有主题" in video.name
    assert json.loads((tmp_path / "outline.json").read_text(encoding="utf-8"))["topic"] == "已有主题"
