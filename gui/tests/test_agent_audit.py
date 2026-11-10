"""P0-2:渲染前确定性代码审计。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import audit_section_code

LINES3 = ["行一", "行二", "行三"]


def _code(markers, use_const=True):
    head = "LINE_FRAMES = [30, 40, 50]\nFRAME_END = 99\n"
    use = "t = sum(LINE_FRAMES[:1]) / FPS\n" if use_const else ""
    body = "".join(f"# === Animation for Lecture Line {n}: x ===\n" for n in markers)
    return head + use + body


def test_audit_all_pass():
    assert audit_section_code("manim", _code([1, 2, 3]), LINES3) == []
    assert audit_section_code("remotion", "LINE_FRAMES = [1]\nuseTeach(LINE_FRAMES)", ["a"]) == []


def test_audit_missing_marker_block():
    v = audit_section_code("manim", _code([1, 3]), LINES3)   # 缺第 2 行标记
    assert v and any("2" in x for x in v)


def test_audit_remotion_skips_markers():
    assert audit_section_code("remotion", "const LINE_FRAMES = [1, 2, 3]\nuseTeach(LINE_FRAMES)\n", LINES3) == []


def test_audit_const_declared_but_unused():
    v = audit_section_code("manim", _code([1, 2, 3], use_const=False), LINES3)
    assert any("LINE_FRAMES" in x for x in v)
