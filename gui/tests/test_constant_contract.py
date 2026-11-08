"""常量契约:prompt 要求 + 代码守卫 + 常量改写。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import Section
from prompts import get_prompt3_code, get_prompt3_code_blender
from prompts.base_class import base_class

SEC = Section(id="section_1", title="t", lecture_lines=["a", "b"], animations=["x"])


def test_prompt3_manim_constant_contract():
    p = get_prompt3_code("", SEC, base_class, line_frames=[30, 40], frame_end=79)
    assert "LINE_FRAMES" in p and "FRAME_END" in p
    assert "sum(LINE_FRAMES" in p            # 表达式推导要求


def test_prompt3_blender_constant_contract():
    p = get_prompt3_code_blender("", SEC, agent.blender_base_source(True), "media/o.mp4",
                                 line_frames=[30, 40], frame_end=79)
    assert "LINE_FRAMES" in p and "FRAME_END" in p


def test_code_has_line_frames_constant():
    good = "class S(TeachingScene):\n    LINE_FRAMES = [30, 40]\n    FRAME_END = 79\n"
    assert agent.code_has_line_frames_constant(good, [30, 40]) is True
    spaces = "LINE_FRAMES  =  [30, 40]"
    assert agent.code_has_line_frames_constant(spaces, [30, 40]) is True
    wrong = "LINE_FRAMES = [1, 2]"
    assert agent.code_has_line_frames_constant(wrong, [30, 40]) is False
    none_ = "x = 1"
    assert agent.code_has_line_frames_constant(none_, [30, 40]) is False


def test_rewrite_line_frames_constant():
    code = "LINE_FRAMES = [30, 40]\nFRAME_END = 79\nFPS = 15\n"
    out = agent.rewrite_line_frames_constant(code, [50, 60])
    assert "LINE_FRAMES = [50, 60]" in out and "FRAME_END = 119" in out  # 110+0.6*15 尾巴
    tsx = "const LINE_FRAMES = [30, 40];"
    out2 = agent.rewrite_line_frames_constant(tsx, [50, 60])
    assert "const LINE_FRAMES = [50, 60];" in out2
