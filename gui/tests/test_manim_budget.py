"""Manim 帧预算:语音实测时长驱动时间窗,prompt 注入,行数错位回退。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import RunConfig, Section, TeachingVideoAgent
from prompts import get_prompt3_code
from prompts.base_class import base_class

SECTION = Section(id="section_1", title="缓存命中", lecture_lines=["CPU 先查 L1", "命中直接返回"],
                  animations=["a1", "a2"])


def _agent_with_lines(narration_lines):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig()
    inst.section_timelines = {}
    inst._section_narration_lines = lambda s: narration_lines
    return inst


def test_section_timing_from_tts(monkeypatch):
    import agent as A
    monkeypatch.setattr(A, "narration_line_seconds", lambda lines, voice=None: [2.4, 2.4])
    inst = _agent_with_lines(["CPU 先查 L1", "命中直接返回"])
    frames, frame_end = inst.section_timing(SECTION)
    assert frames == [41, 41]          # (2.4+0.35)*15 取整
    assert frame_end == 91             # 41+41 + 0.6s*15


def test_section_timing_line_mismatch_falls_back(monkeypatch):
    import agent as A
    monkeypatch.setattr(A, "narration_line_seconds", lambda lines, voice=None: [2.4])  # 只有一行语音
    inst = _agent_with_lines(["只有一行"])
    frames, frame_end = inst.section_timing(SECTION)   # SECTION 有 2 行讲义行
    assert frames is None and frame_end == 150


def test_section_timing_tts_failure_falls_back(monkeypatch):
    import agent as A

    def boom(lines):
        raise RuntimeError("tts down")

    monkeypatch.setattr(A, "narration_line_seconds", boom)
    inst = _agent_with_lines(["CPU 先查 L1", "命中直接返回"])
    frames, frame_end = inst.section_timing(SECTION)
    assert frames is None and frame_end == 150


def test_prompt3_manim_contains_timing_windows():
    p = get_prompt3_code("", SECTION, base_class, clean_mode=True,
                         line_frames=[41, 41], frame_end=91)
    assert "第 1 行" in p and "第 2 行" in p
    assert "0-41" in p and "41-82" in p            # 帧窗
    assert "91" in p                               # 总帧数注入
    assert "run_time" in p or "self.wait" in p     # 秒窗填充指引


def test_prompt3_manim_without_budget_no_timing_block():
    p = get_prompt3_code("", SECTION, base_class, clean_mode=True)
    assert "时间预算" not in p


def test_prompt3_carries_full_narration_lines():
    """D1:codegen prompt 必须逐行携带讲稿全句——画画的 LLM 此前只见 12 字要点,
    全句从未到达(画面体现不了讲解内容的结构性根因)。"""
    sec = type("S", (), {"id": "section_1", "title": "缓存",
                         "lecture_lines": ["CPU查L1"], "animations": ["画CPU和L1"]})()
    p = get_prompt3_code("", sec, "class X: pass", clean_mode=True,
                         narration_lines=["当 CPU 需要读取一个数据时,它会首先检查 L1 Cache。"])
    assert "当 CPU 需要读取一个数据时,它会首先检查 L1 Cache。" in p   # 全句在场
    assert "讲稿全句" in p                                              # 有明确标注
    assert "Lecture Line 1" in p and "全句" in p.split("Lecture Line")[1][:200]  # 标记注释带全句的指示
