"""retime:契约改写后直渲染路径(渲染本身由 E2E 覆盖,此处测编排逻辑)。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import RunConfig, TeachingVideoAgent


def _agent(tmp_path, monkeypatch, renders_ok=True):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}
    inst._timing_retried = set(); inst.learning_topic = "t"
    (tmp_path / "storyboard.json").write_text(
        '{"sections": [{"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], '
        '"animations": ["x"]}], "topic": "t"}', encoding="utf-8")
    (tmp_path / "section_1.py").write_text(
        "LINE_FRAMES = [30, 40]\nFRAME_END = 79\nFPS = 15\n# anim\n", encoding="utf-8")

    def fake_run(cmd, **kw):
        class R:
            returncode = 0 if renders_ok else 1
            stdout = ""; stderr = "boom" if not renders_ok else ""
        out = tmp_path / "media/videos/section_1/480p15/Section1Scene.mp4"
        if renders_ok:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"\x00" * 3000)
        return R()

    monkeypatch.setattr(agent.subprocess, "run", fake_run)
    monkeypatch.setattr(agent, "check_section_timing",
                        lambda v, f, fps=15: {"ok": True, "budget_s": 8, "actual_s": 8, "frozen": []})
    return inst


def test_retime_rewrites_and_records(tmp_path, monkeypatch):
    inst = _agent(tmp_path, monkeypatch)
    video = inst.retime_section("section_1", [50, 60])
    assert video and video.exists()
    assert "LINE_FRAMES = [50, 60]" in (tmp_path / "section_1.py").read_text(encoding="utf-8")
    from timeline import load_overrides
    assert load_overrides(tmp_path)["section_1"]["line_frames"] == [50, 60]
    import json
    tl = json.loads((tmp_path / "timeline.json").read_text(encoding="utf-8"))
    assert tl["scenes"][0]["manual"] is True and tl["scenes"][0]["line_frames"] == [50, 60]


def test_retime_without_contract_raises(tmp_path, monkeypatch):
    inst = _agent(tmp_path, monkeypatch)
    (tmp_path / "section_1.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="契约"):
        inst.retime_section("section_1", [50, 60])


def test_retime_render_failure_raises(tmp_path, monkeypatch):
    inst = _agent(tmp_path, monkeypatch, renders_ok=False)
    with pytest.raises(RuntimeError):
        inst.retime_section("section_1", [50, 60])


def test_cli_retime_args(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent.py", "--knowledge_point", "x",
                                      "--retime_section", "section_1",
                                      "--case_dir", "/tmp/c", "--line_frames", "30,40"])
    a = agent.build_and_parse_args()
    assert a.retime_section == "section_1" and a.line_frames == "30,40"


def _timing_agent(tmp_path, override_frames):
    import json
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}
    inst.learning_topic = "t"; inst._timing_retried = set()
    (tmp_path / "storyboard.json").write_text(
        '{"sections": [{"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], '
        '"animations": ["x"]}], "topic": "t"}', encoding="utf-8")
    (tmp_path / "timeline_overrides.json").write_text(
        json.dumps({"section_1": {"line_frames": override_frames}}), encoding="utf-8")
    return inst


def test_section_timing_rejects_poisoned_override(tmp_path, monkeypatch):
    """override 与 TTS 预算偏差超 25% 视为污染,回退 TTS 预算(防跨轮残留劫持)。"""
    inst = _timing_agent(tmp_path, [40, 492])          # 492 帧巨窗 = 污染形状
    monkeypatch.setattr(agent, "narration_line_seconds", lambda lines, voice=None: [3.0, 3.0])
    frames, _ = inst.section_timing(
        type("S", (), {"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], "animations": []})())
    assert frames == [max(1, round(3.35 * 15))] * 2    # TTS 预算(3.0+0.35 gap)
    assert "section_1" not in inst.section_timelines or \
        inst.section_timelines["section_1"].get("manual") is not True


def test_section_timing_accepts_sane_override(tmp_path, monkeypatch):
    inst = _timing_agent(tmp_path, [50, 48])           # 与 TTS 预算 ~±10%
    monkeypatch.setattr(agent, "narration_line_seconds", lambda lines, voice=None: [3.0, 3.0])
    frames, _ = inst.section_timing(
        type("S", (), {"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], "animations": []})())
    assert frames == [50, 48]
    assert inst.section_timelines["section_1"]["manual"] is True


def test_section_timing_keeps_override_when_tts_fails(tmp_path, monkeypatch):
    def boom(lines, voice=None):
        raise RuntimeError("tts down")
    inst = _timing_agent(tmp_path, [50, 48])
    monkeypatch.setattr(agent, "narration_line_seconds", boom)
    frames, _ = inst.section_timing(
        type("S", (), {"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], "animations": []})())
    assert frames == [50, 48]                          # 对账失败不破坏 override 权威


def test_section_narration_lines_loads_case_script_for_worker(tmp_path):
    """--parallel spawn 子进程实例无 narration_script:应从 case 目录惰性加载,
    否则预算回退 storyboard 要点(半长)致音画脱节。"""
    import json
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.narration_script = None            # worker 子进程的真实状态
    (tmp_path / "narration_script.json").write_text(json.dumps(
        {"topic": "t", "sections": [{"id": "section_1", "title": "一",
         "lines": ["当 CPU 需要读取一个数据时,它会首先检查 L1 Cache。"]}]}, ensure_ascii=False))
    sec = type("S", (), {"id": "section_1", "title": "一",
                         "lecture_lines": ["CPU 查 L1(要点)"], "animations": []})()
    got = inst._section_narration_lines(sec)
    assert got == ["当 CPU 需要读取一个数据时,它会首先检查 L1 Cache。"]   # 全句,非要点
    assert inst.narration_script is not None                                 # 已加载并缓存


def test_semantic_feedback_bypasses_rule_modifier(tmp_path, monkeypatch):
    """A1:[SEMANTIC] 反馈必须走 LLM 重写——GridCodeModifier 只认排版型 Solution,
    原实现把原代码原样写回(语义重写自始空转)。"""
    import agent as a
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}
    inst.learning_topic = "t"; inst._timing_retried = set()
    inst.max_code_token_length = 10000
    inst.section_codes = {"section_1": "LINE_FRAMES = [30, 40]\nclass Old: pass"}
    (tmp_path / "section_1.py").write_text("LINE_FRAMES = [30, 40]\nclass Old: pass", encoding="utf-8")
    sec = type("S", (), {"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], "animations": ["x", "y"]})()

    calls = {"llm": 0}

    class Resp:
        def __init__(self, text):
            class M: content = text
            class C: message = M()
            self.choices = [C()]

    def fake_api(prompt, max_tokens=10000):
        calls["llm"] += 1
        assert "SEMANTIC" in prompt or "画面不匹配" in prompt   # 语义问题必须进 LLM prompt
        return Resp("```python\nLINE_FRAMES = [30, 40]\nFRAME_END = 99\n"
                    "_w = sum(LINE_FRAMES)\n"
                    "# === Animation for Lecture Line 1: a ===\nclass New1: pass\n"
                    "# === Animation for Lecture Line 2: b ===\nclass New2: pass\n```")

    inst.API = fake_api
    monkeypatch.setattr(a.TeachingVideoAgent, "_request_api_and_track_tokens",
                        lambda self, prompt, max_tokens=10000, effort=None: fake_api(prompt))
    out = inst.generate_section_code(sec, attempt=1, feedback_improvements=[
        "[SEMANTIC] Problem: 第1行讲稿「a」画面不匹配; Solution: 按讲稿语义重写这一段动画"])
    assert "class New1" in out and "class Old" not in out        # 真的重写了
    assert calls["llm"] >= 1


def test_optimize_rechecks_timing_after_rewrite(monkeypatch, tmp_path):
    """B3:语义改写渲染成功后须复查 timing 并刷新 timeline(改写可能破坏时间契约)。"""
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.section_timelines = {"section_1": {"lines": ["a", "b"], "line_frames": [30, 40],
                                            "frame_end": 79, "fps": 15}}
    inst.section_videos = {}; inst.section_codes = {"section_1": "x"}
    inst.learning_topic = "t"; inst._timing_retried = set()
    inst.max_feedback_gen_code_tries = 1; inst.max_mllm_fix_bugs_tries = 1
    inst.video_feedbacks = {}

    calls = {"gen": 0, "fix": 0, "timing": 0, "record": 0}

    monkeypatch.setattr(TeachingVideoAgent, "generate_section_code",
                        lambda self, section, attempt=1, feedback_improvements=None: calls.__setitem__("gen", calls["gen"] + 1) or "new")
    monkeypatch.setattr(TeachingVideoAgent, "debug_and_fix_code",
                        lambda self, sid, max_fix_attempts=3: calls.__setitem__("fix", calls["fix"] + 1) or True)
    monkeypatch.setattr(agent, "check_section_timing",
                        lambda v, f, fps=15: calls.__setitem__("timing", calls["timing"] + 1) or {"ok": True})
    monkeypatch.setattr(TeachingVideoAgent, "_record_timeline",
                        lambda self, sid, video: calls.__setitem__("record", calls["record"] + 1))
    inst.section_videos["section_1"] = str(tmp_path / "v.mp4")
    (tmp_path / "v.mp4").write_bytes(b"v")

    class FB:
        has_issues = True
        suggested_improvements = ["[SEMANTIC] x"]

    sec = type("S", (), {"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], "animations": []})()
    ok = inst.optimize_with_feedback(sec, FB())
    assert ok is True
    assert calls["gen"] == 1 and calls["fix"] == 1
    assert calls["timing"] == 1        # 改写后复查(旧实现不复查)
    assert calls["record"] == 1        # timeline 刷新


def test_codegen_prompt_receives_full_narration(tmp_path, monkeypatch):
    """D1 集成:generate_section_code 的 LLM prompt 必须含讲稿全句(不止 12 字要点)。"""
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}; inst.section_codes = {}
    inst.learning_topic = "t"; inst._timing_retried = set()
    inst.max_code_token_length = 10000; inst.max_regenerate_tries = 10
    inst.narration_script = {"sections": [{"id": "section_1", "title": "一",
        "lines": ["当 CPU 需要读取一个数据时,它会首先检查 L1 Cache。"]}]}
    (tmp_path / "narration_script.json").write_text("{}", encoding="utf-8")
    sec = type("S", (), {"id": "section_1", "title": "一",
                         "lecture_lines": ["CPU查L1"], "animations": ["画CPU"]})()

    class Resp:
        def __init__(self, text):
            class M: content = text
            class C: message = M()
            self.choices = [C()]

    monkeypatch.setattr(TeachingVideoAgent, "_request_api_and_track_tokens",
                        lambda self, prompt, max_tokens=10000, effort=None: Resp(
                            "```python\nLINE_FRAMES = [90]\nFRAME_END = 99\n_w = sum(LINE_FRAMES)\n"
                            "# === Animation for Lecture Line 1 ===\nclass A: pass\n```"))
    inst.generate_section_code(sec, attempt=1)
    # 从 section_timelines 侧验证 prompt 组装走通即可;严格断言用捕获:
    captured = {}
    def cap(self, prompt, max_tokens=10000, effort=None):
        captured["p"] = prompt
        return Resp("```python\nLINE_FRAMES = [90]\nFRAME_END = 99\n_w = sum(LINE_FRAMES)\n"
                    "# === Animation for Lecture Line 1 ===\nclass A: pass\n```")
    monkeypatch.setattr(TeachingVideoAgent, "_request_api_and_track_tokens", cap)
    # attempt=2 绕过"复用已落盘代码"的早退(契约自动改写后首次调用已落盘)
    inst.generate_section_code(sec, attempt=2)
    assert "当 CPU 需要读取一个数据时,它会首先检查 L1 Cache。" in captured["p"]
    assert "讲稿全句" in captured["p"]
