import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import Section
from prompts import get_prompt3_code_blender

SECTION = Section(
    id="section_1",
    title="向量加法",
    lecture_lines=["向量 A 沿 x 轴", "向量 B 沿 y 轴"],
    animations=["Animation step 1: 画蓝色箭头沿 x 轴", "Animation step 2: 画橙色箭头竖直向上"],
)
BASE_SRC = (Path(__file__).resolve().parent.parent.parent / "src" / "blender_base.py").read_text(encoding="utf-8")


def test_prompt_contains_primitives_rules_and_data():
    p = get_prompt3_code_blender(regenerate_note="NOTE-X", section=SECTION, base_src=BASE_SRC,
                                 out_path="media/videos/section_1/480p15/Section1Scene.mp4",
                                 line_frames=[30, 40], frame_end=76)
    for prim in ("setup_teaching_scene", "grid", "axes_2d", "arrow", "sphere", "cube", "label",
                 "highlight_line", "animate_move", "animate_scale", "finish"):
        assert prim in p, f"prompt 缺少原语 {prim}"
    assert "highlight_line" in p  # 每行动画必须先高亮该行
    assert "向量加法" in p and "向量 A 沿 x 轴" in p
    assert "Animation step 1" in p
    assert "NOTE-X" in p
    assert "OUT_DEFAULT" in p          # 骨架源码已嵌入
    assert "Section1Scene.mp4" in p    # 输出路径已注入


def test_prompt_contains_frame_budget():
    p = get_prompt3_code_blender(regenerate_note="", section=SECTION, base_src=BASE_SRC,
                                 out_path="media/videos/section_1/480p15/Section1Scene.mp4",
                                 line_frames=[30, 40], frame_end=76)
    assert "第 1 行:第 0-30 帧" in p and "第 2 行:第 30-70 帧" in p
    assert "frame_end=76" in p
