import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import Section
from prompts import get_prompt3_code_remotion

SECTION = Section(
    id="section_3",
    title="向量加法",
    lecture_lines=["向量 A 沿 x 轴", "A+B 是对角线"],
    animations=["Animation step 1: 蓝色箭头沿 x 轴", "Animation step 2: 红色箭头指向终点"],
)


def test_prompt_contains_api_rules_and_data():
    p = get_prompt3_code_remotion(regenerate_note="NOTE-R", section=SECTION, scene_id="Section3Scene",
                                 line_frames=[28, 36], frame_end=70)
    for token in ("Teach", "useTeach", "Arrow", "Axes2d", "Square", "Circle", "Label",
                  "t.lerp", "t.win", "registerRoot", "durationInFrames", "./skeleton"):
        assert token in p, f"prompt 缺 {token}"
    assert "向量加法" in p and "向量 A 沿 x 轴" in p and "Animation step 1" in p
    assert "NOTE-R" in p
    assert '"Section3Scene"' in p          # Composition id 注入
    assert "禁止内联" in p                  # 骨架只 import 不内联


def test_prompt_contains_line_frames_budget():
    p = get_prompt3_code_remotion(regenerate_note="", section=SECTION, scene_id="Section3Scene",
                                  line_frames=[28, 36], frame_end=70)
    assert "LINE_FRAMES = [28, 36]" in p
    assert "durationInFrames={70}" in p or "durationInFrames={ 70 }" in p or "70" in p.split("durationInFrames")[1][:12]
