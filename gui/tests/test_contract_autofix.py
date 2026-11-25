"""契约守卫三分支:值不符自动改写(零 LLM),真缺失才作废。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import enforce_line_frames_contract


def test_exact_match_passes():
    code = "LINE_FRAMES = [50, 38, 134]\nFRAME_END = 222\n"
    out, action = enforce_line_frames_contract(code, [50, 38, 134])
    assert action is None and out == code                    # 逐字通过,零改动


def test_wrong_values_autorewritten():
    """思考模型改了数字(或加行内注释):数组整体替换为预算值,FRAME_END 同步。"""
    code = ("LINE_FRAMES = [45, 40, 130,  # 我觉得这样更合理]\n"
            "FRAME_END = 999\nrest = 'code'\n")
    out, action = enforce_line_frames_contract(code, [50, 38, 134])
    assert action == "rewritten"
    assert "LINE_FRAMES = [50, 38, 134]" in out              # 预算值强制对齐
    assert "FRAME_END = 231" in out                          # sum+9 重算
    assert "rest = 'code'" in out                            # 其余代码不动
    assert "我觉得" not in out                               # 行内注释随整段替换消失


def test_multiline_and_commented_array_rewritten():
    code = "LINE_FRAMES = [\n    1, 2,  # 注释\n    3,\n]\nFRAME_END = 15\n"
    out, action = enforce_line_frames_contract(code, [10, 20, 30])
    assert action == "rewritten"
    assert "LINE_FRAMES = [10, 20, 30]" in out


def test_truly_missing_returns_missing():
    code = "class A: pass\n"
    out, action = enforce_line_frames_contract(code, [50, 38])
    assert action == "missing" and out == code               # 真缺:交由上层作废重试


def test_generate_section_autofix_instead_of_discard(tmp_path, monkeypatch):
    """集成:值不符不再作废返回空串,而是改写后照常落盘。"""
    import agent as a
    from agent import RunConfig, Section, TeachingVideoAgent

    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}
    inst.section_codes = {"section_1": "old"}
    inst.learning_topic = "t"; inst._timing_retried = set()
    inst.max_code_token_length = 32000
    sec = Section(id="section_1", title="t", lecture_lines=["a", "b"], animations=["x", "y"])

    class Resp:
        def __init__(self, text):
            class M: content = text
            class C: message = M()
            self.choices = [C()]

    wrong = Resp("```python\nLINE_FRAMES = [1, 2]\nFRAME_END = 99\n# === Animation for Lecture Line 1: a ===\nclass A: pass\n"
                 "# === Animation for Lecture Line 2: b ===\nclass B: pass\n_w = LINE_FRAMES\n```")
    monkeypatch.setattr(TeachingVideoAgent, "_request_api_and_track_tokens",
                        lambda self, prompt, max_tokens=32000, effort=None: wrong)
    monkeypatch.setattr(TeachingVideoAgent, "section_timing",
                        lambda self, s: ([50, 38], 97))
    monkeypatch.setattr(TeachingVideoAgent, "_section_narration_lines",
                        lambda self, s: ["a", "b"])
    out = inst.generate_section_code(sec, attempt=1, feedback_improvements=None)
    assert out != ""                                          # 不再作废
    assert "LINE_FRAMES = [50, 38]" in out                    # 自动改写为预算注入值
