"""G1:排版反馈空转必须降级 LLM 重写 + 反馈改写 prompt 引擎感知。
G2:三引擎 codegen prompt 注入排版纪律(预布局表/标签归属/生命周期/箭头锚点/密度上限)。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent as a
from agent import RunConfig, Section, TeachingVideoAgent
from prompts import get_prompt3_code, get_prompt3_code_blender, get_prompt3_code_remotion, get_feedback_improve_code

ROOT = Path(__file__).resolve().parent.parent.parent
BASE_SRC = (ROOT / "src" / "blender_base.py").read_text(encoding="utf-8")
MANIM_BASE = "class TeachingScene:\n    pass\n"

SECTION = Section(
    id="section_1",
    title="向量加法",
    lecture_lines=["向量 A 沿 x 轴", "向量 B 沿 y 轴"],
    animations=["Animation step 1: 画蓝色箭头", "Animation step 2: 画橙色箭头"],
)


def _feedback_agent(tmp_path, code):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig()
    inst.output_dir = tmp_path
    inst.section_timelines = {}
    inst.section_videos = {}
    inst.section_codes = {"section_1": code}
    inst.learning_topic = "t"
    inst._timing_retried = set()
    inst.max_code_token_length = 10000
    (tmp_path / "section_1.py").write_text(code, encoding="utf-8")
    return inst


def _llm_response():
    class M:
        content = ("```python\nLINE_FRAMES = [30, 40]\nFRAME_END = 70\n_w = sum(LINE_FRAMES)\n"
                   "# === Animation for Lecture Line 1: a ===\nclass New1: pass\n"
                   "# === Animation for Lecture Line 2: b ===\nclass New2: pass\n```")
    class C:
        message = M()
    class R:
        choices = [C()]
    return R()


# ---------------------------------------------------------------- G1 路由

def test_layout_feedback_noop_falls_to_llm(tmp_path, monkeypatch):
    """G1/F1:排版反馈无可解析的 place_at_grid 方案时,GridCodeModifier 原样返回(空转)——
    必须降级到 LLM 重写,否则排版反馈静默无效(与 A1 同族)。"""
    inst = _feedback_agent(tmp_path, "LINE_FRAMES = [30, 40]\nclass Old: pass")
    calls = {"llm": 0}

    def fake_api(prompt, max_tokens=10000):
        calls["llm"] += 1
        assert "读取标签" in prompt          # 排版问题必须进 LLM prompt
        return _llm_response()

    monkeypatch.setattr(TeachingVideoAgent, "_request_api_and_track_tokens",
                        lambda self, prompt, max_tokens=10000, effort=None: fake_api(prompt))
    out = inst.generate_section_code(SECTION, attempt=1, feedback_improvements=[
        "[LAYOUT] Problem: 读取标签压在箭头上; Solution: 把读取标签移到箭头中点旁,不要遮挡图形"])
    assert calls["llm"] >= 1                                    # 不再静默空转
    assert "class New1" in out and "class Old" not in out       # 真的走了重写


def test_layout_feedback_parseable_still_uses_rule_modifier(tmp_path, monkeypatch):
    """G1 不误伤:能解析出 place_at_grid 方案时仍走规则改写,不花 LLM。"""
    code = "class A: pass\nold_line = 2\nthird = 3\n"
    inst = _feedback_agent(tmp_path, code)
    calls = {"llm": 0}

    def fake_api(prompt, max_tokens=10000):
        calls["llm"] += 1
        return _llm_response()

    monkeypatch.setattr(TeachingVideoAgent, "_request_api_and_track_tokens",
                        lambda self, prompt, max_tokens=10000, effort=None: fake_api(prompt))
    out = inst.generate_section_code(SECTION, attempt=1, feedback_improvements=[
        "[LAYOUT] Problem: 方块重叠; Solution: Line 2: self.place_at_grid(box, 'C3')"])
    assert calls["llm"] == 0                                    # 规则改写,零 LLM
    assert "self.place_at_grid(box, 'C3')" in out
    assert "old_line = 2" not in out                            # 第 2 行被替换


def test_layout_feedback_out_of_range_line_falls_to_llm(tmp_path, monkeypatch):
    """方案里的行号越界时 modifications 被跳过→空转,同样必须降级 LLM。"""
    inst = _feedback_agent(tmp_path, "LINE_FRAMES = [30, 40]\nclass Old: pass")
    calls = {"llm": 0}

    def fake_api(prompt, max_tokens=10000):
        calls["llm"] += 1
        return _llm_response()

    monkeypatch.setattr(TeachingVideoAgent, "_request_api_and_track_tokens",
                        lambda self, prompt, max_tokens=10000, effort=None: fake_api(prompt))
    out = inst.generate_section_code(SECTION, attempt=1, feedback_improvements=[
        "[LAYOUT] Problem: 标签出画; Solution: Line 999: self.place_at_grid(lab, 'B2')"])
    assert calls["llm"] >= 1
    assert "class New1" in out


# ------------------------------------------------- G1 改写 prompt 引擎感知

def test_feedback_improve_prompt_engine_personas():
    p_man = get_feedback_improve_code(feedback="[SEMANTIC] x", code="LINE_FRAMES=[30]\nclass A: pass")
    assert "Manim" in p_man and "LINE_FRAMES" in p_man and "FRAME_END" in p_man   # manim 默认不回归

    p_rem = get_feedback_improve_code(feedback="[LAYOUT] x", code="const LINE_FRAMES=[30];", engine="remotion")
    assert "Remotion" in p_rem and "TypeScript" in p_rem
    assert "// === Animation for Lecture Line" in p_rem      # TSX 用行注释标记(# 会语法错误)
    assert "durationInFrames" in p_rem                        # Composition 时长保留
    assert "./skeleton" in p_rem                              # 骨架 import 保留,禁止内联

    p_bld = get_feedback_improve_code(feedback="[LAYOUT] x", code="LINE_FRAMES=[30]", engine="blender")
    assert "Blender" in p_bld
    assert "骨架原语" in p_bld or "ctx." in p_bld             # 只准用骨架原语
    assert "# === Animation for Lecture Line" in p_bld


def test_feedback_improve_prompt_carries_layout_discipline():
    for engine in ("manim", "blender", "remotion"):
        p = get_feedback_improve_code(feedback="[LAYOUT] x", code="x", engine=engine)
        assert "排版纪律" in p, engine
        for kw in ("箭头", "退场", "6"):
            assert kw in p, (engine, kw)


# ---------------------------------------------------------------- G2 注入

def test_manim_prompt_contains_layout_discipline():
    p = get_prompt3_code(regenerate_note="", section=SECTION, base_class=MANIM_BASE,
                         line_frames=[30, 40], frame_end=70)
    assert "排版纪律" in p or "LAYOUT DISCIPLINE" in p
    assert "预布局表" in p                          # 全局规划先行
    assert "FadeOut" in p                           # 生命周期退场(manim 原生)
    assert "get_edge_center" in p                   # 箭头/标签锚在形状边缘
    assert "6" in p                                 # 密度上限


def test_blender_prompt_contains_layout_discipline():
    p = get_prompt3_code_blender(regenerate_note="", section=SECTION, base_src=BASE_SRC,
                                 out_path="media/videos/section_1/480p15/Section1Scene.mp4",
                                 line_frames=[30, 40], frame_end=70)
    assert "排版纪律" in p
    assert "预布局表" in p
    assert "animate_scale" in p                     # 退场用缩小(无淡出原语)
    assert "箭头" in p and "密度" in p


def test_remotion_prompt_contains_layout_discipline():
    p = get_prompt3_code_remotion(regenerate_note="", section=SECTION, scene_id="Section1Scene",
                                  line_frames=[28, 36], frame_end=64)
    assert "排版纪律" in p
    assert "预布局表" in p
    assert "opacity" in p                           # 退场=opacity 收 0
    assert "箭头" in p and "密度" in p
