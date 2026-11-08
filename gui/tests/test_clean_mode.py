"""纯净模式(无左侧讲义栏、动画区居中)配置透传:RunConfig→CLI→骨架烤制→prompt→渲染命令。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import RunConfig, Section
from prompts import get_prompt3_code, get_prompt3_code_blender, get_prompt3_code_remotion

SRC = Path(__file__).resolve().parent.parent.parent / "src"
SECTION = Section(id="section_1", title="向量加法",
                  lecture_lines=["向量 A 沿 x 轴", "A+B 是对角线"],
                  animations=["Animation step 1: 蓝色箭头", "Animation step 2: 红色箭头"])


# ---- RunConfig / CLI ---------------------------------------------------------------

def test_runconfig_clean_mode_default_on():
    assert RunConfig().clean_mode is True


def test_cli_lecture_panel_flag(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent.py", "--knowledge_point", "勾股定理", "--lecture_panel"])
    args = agent.build_and_parse_args()
    assert args.lecture_panel is True


def test_cli_default_no_lecture_panel(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent.py", "--knowledge_point", "勾股定理"])
    args = agent.build_and_parse_args()
    assert args.lecture_panel is False


# ---- 骨架烤制 -----------------------------------------------------------------------

def test_manim_base_source_bakes_flag():
    clean = agent.manim_base_source(True)
    panel = agent.manim_base_source(False)
    assert clean.count("CLEAN_MODE = True") == 1
    assert panel.count("CLEAN_MODE = False") == 1
    assert "CLEAN_MODE = True" not in panel
    for src in (clean, panel):
        assert "place_at_grid" in src and "setup_layout" in src


def test_blender_base_source_bakes_flag():
    assert agent.BLENDER_BASE_SRC.count("PANEL_ON = False") == 1  # 文件默认纯净模式
    clean = agent.blender_base_source(True)
    panel = agent.blender_base_source(False)
    assert clean.count("PANEL_ON = False") == 1
    assert panel.count("PANEL_ON = True") == 1
    assert "PANEL_ON = False" not in panel
    for src in (clean, panel):
        assert "highlight_line" in src and "setup_teaching_scene" in src


# ---- 渲染命令(Remotion props) -------------------------------------------------------

def test_render_cmd_remotion_clean_props_default():
    cmd, _ = agent.render_section_cmd("remotion", "section_1.py", "Section1Scene",
                                      output_dir="/tmp/case", entry="/abs/Section_1.tsx")
    assert "--props" in cmd
    assert json.loads(cmd[cmd.index("--props") + 1]) == {"clean": True}


def test_render_cmd_remotion_clean_props_off():
    cmd, _ = agent.render_section_cmd("remotion", "section_1.py", "Section1Scene",
                                      output_dir="/tmp/case", entry="/abs/Section_1.tsx", clean=False)
    assert json.loads(cmd[cmd.index("--props") + 1]) == {"clean": False}


# ---- prompt 备注 -------------------------------------------------------------------

def test_prompt3_manim_clean_note():
    clean_p = get_prompt3_code("", SECTION, agent.manim_base_source(True), clean_mode=True)
    panel_p = get_prompt3_code("", SECTION, agent.manim_base_source(False), clean_mode=False)
    assert "PURE MODE" in clean_p          # 纯净规则注入
    assert "PURE MODE" not in panel_p
    assert "CLEAN_MODE = True" in clean_p  # 骨架烤制同步进 prompt
    assert "CLEAN_MODE = False" in panel_p


def test_prompt3_blender_clean_note():
    clean_p = get_prompt3_code_blender("", SECTION, agent.blender_base_source(True),
                                       "media/videos/section_1/480p15/Section1Scene.mp4", clean_mode=True)
    panel_p = get_prompt3_code_blender("", SECTION, agent.blender_base_source(False),
                                       "media/videos/section_1/480p15/Section1Scene.mp4", clean_mode=False)
    assert "时间锚纪律" in clean_p         # 纯净规则注入(highlight_line 照写)
    assert "时间锚纪律" not in panel_p
    assert "PANEL_ON = False" in clean_p   # 骨架烤制同步进 prompt
    assert "PANEL_ON = True" in panel_p


def test_prompt3_remotion_clean_note():
    clean_p = get_prompt3_code_remotion("", SECTION, "Section1Scene", clean_mode=True)
    panel_p = get_prompt3_code_remotion("", SECTION, "Section1Scene", clean_mode=False)
    assert "纯净模式" in clean_p
    assert "纯净模式" not in panel_p


# ---- Remotion 骨架源码(静态断言) ----------------------------------------------------

def test_remotion_skeleton_gates_panel_and_grid():
    src = (SRC / "remotion" / "src" / "skeleton.tsx").read_text(encoding="utf-8")
    assert "getInputProps" in src  # 渲染期经 --props 读开关
    assert "GRID_CLEAN" in src and "GRID_PANEL" in src
    # 纯净网格原点按典型使用区间(col 0-3/row 0-2)居中定标
    assert "320" in src and "330" in src


# ---- Manim/Blender 骨架源码(静态断言:居中网格常量) ---------------------------------

def test_manim_skeleton_clean_grid_centered():
    src = agent.manim_base_source(True)
    assert "-1.5" in src and "2.0" in src  # 纯净网格起点(典型 B-D/A-C 区间居中)


def test_blender_skeleton_clean_grid_centered():
    # 纯净网格:典型 col 0-4 区间以相机中心 x=0.5 居中;row 0-3 区间竖向居中
    assert "(-3.5, 0.0, -1.6)" in agent.BLENDER_BASE_SRC


def test_blender_skeleton_autofit():
    # 纯净模式自适应取景:登记原语放置点,finish 前按包围盒居中相机(LLM 用格区间不可控)
    src = agent.BLENDER_BASE_SRC
    assert "_fit_pts" in src and "_autofit_camera" in src
    assert "ortho_scale" in src
    # 各原语登记取景点
    for token in ("self._track(p_from, p_to)", "self._track(pos", "self._track(to)"):
        assert token in src, f"缺取景登记 {token}"
