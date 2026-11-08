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
