import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import Section, semantic_frame_times
from prompts import get_prompt4_semantic


def test_semantic_prompt_contains_lines():
    p = get_prompt4_semantic(["向量 A 沿 x 轴", "A+B 是对角线"])
    assert "向量 A 沿 x 轴" in p and "A+B 是对角线" in p
    assert "match" in p  # 输出 JSON 契约


def test_frame_times_sliced_per_line():
    times = semantic_frame_times(duration_s=10.0, n_lines=5)
    assert len(times) == 5
    # 每行窗口中点: (i+0.5)*10/5
    assert times == [1.0, 3.0, 5.0, 7.0, 9.0]


def test_frame_times_capped_at_five():
    times = semantic_frame_times(duration_s=10.0, n_lines=8)
    assert len(times) == 5  # glm-4v-flash 最多 5 图


class _Resp:
    def __init__(self, text):
        class M:
            content = text
        class C:
            message = M()
        self.choices = [C()]


def test_semantic_mismatch_triggers_rewrite(monkeypatch, tmp_path):
    """round 1 语义轮:VLM 返回不匹配 → VideoFeedback 携带讲稿原文的建议。"""
    captured = {}

    def fake_vlm(prompt, image_paths, max_tokens=800, max_retries=3):
        captured["prompt"] = prompt
        return _Resp('{"match": [true, false], "missing": ["", "画面没有展示向量相加的过程"]}')

    monkeypatch.setattr(agent, "request_vlm_images", fake_vlm)
    monkeypatch.setattr(agent, "semantic_line_times", lambda lf, duration_s, n: [0.5] * n)
    monkeypatch.setattr(agent, "extract_frames", lambda video_path, times: ["/tmp/f1.png"] * len(times))
    monkeypatch.setattr(agent, "ffprobe_duration", lambda p: 10.0)

    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.learning_topic = "测试"
    inst.feedback_rounds = 2
    inst.section_codes = {"section_1": "code"}
    inst.video_feedbacks = {}
    inst.extractor = type("E", (), {"extract_grid_positions": lambda s, c: {}, "generate_position_table": lambda s, p: ""})()
    inst.narration_script = None
    inst.section_timelines = {}

    sec = Section(id="section_1", title="t",
                  lecture_lines=["向量 A 沿 x 轴", "A+B 是对角线"],
                  animations=["Animation step 1: 蓝箭头沿x轴", "Animation step 2: 红箭头指向终点"])
    fb = inst.get_mllm_feedback(sec, "/tmp/v.mp4", round_number=1)

    assert "向量 A 沿 x 轴" in captured["prompt"]
    assert fb.has_issues is True
    assert any("A+B 是对角线" in s and "SEMANTIC" in s for s in fb.suggested_improvements)
    # 结构化:建议须携带该行动画描述原文
    assert any("红箭头指向终点" in s for s in fb.suggested_improvements)


def test_full_coverage_batches_align_lines_with_frames(monkeypatch, tmp_path):
    """10 行节:分批全覆盖(5+5),批内行帧一一对应,不再采样丢弃。"""
    prompts = []
    images = []

    def fake_vlm(prompt, image_paths, max_tokens=800, max_retries=3):
        prompts.append(prompt)
        images.append(len(image_paths))
        return _Resp('{"matches": [true] * len(image_paths), "issues": [""] * len(image_paths)}')

    monkeypatch.setattr(agent, "request_vlm_images", fake_vlm)
    monkeypatch.setattr(agent, "extract_frames", lambda video_path, times: ["/tmp/f.png"] * len(times))
    monkeypatch.setattr(agent, "ffprobe_duration", lambda p: 20.0)

    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.learning_topic = "T"
    inst.feedback_rounds = 2
    inst.section_codes = {"s": "c"}
    inst.video_feedbacks = {}
    inst.extractor = type("E", (), {"extract_grid_positions": lambda s, c: {}, "generate_position_table": lambda s, p: ""})()
    inst.narration_script = None
    inst.section_timelines = {}

    ten = [f"第{i+1}行内容" for i in range(10)]
    sec = Section(id="s", title="t", lecture_lines=ten, animations=[])
    fb = inst.get_mllm_feedback(sec, "/tmp/v.mp4", round_number=1)

    assert len(prompts) == 2 and images == [5, 5]              # 5+5 两批全覆盖
    covered = [l for l in ten if any(l in p for p in prompts)]
    assert len(covered) == 10                                   # 每行都被检查
    assert fb.has_issues is False


def test_semantic_prompt_requires_element_inventory():
    p = get_prompt4_semantic(["向量 A 沿 x 轴"])
    assert "元素" in p and ("先列出" in p or "清单" in p)   # 先列画面元素再判 match
    assert "missing" in p                                    # 指出讲稿提到但画面缺失的概念


def test_feedback_loops_semantic_retry_budget(monkeypatch, tmp_path):
    """闭环加深:语义不符→重写→复检,至多 max_semantic_rewrites 次;排版轮不受扰。"""
    calls = {"semantic": 0, "layout": 0, "optimize": 0}

    class FB:
        def __init__(self, has_issues, imp):
            self.has_issues = has_issues
            self.suggested_improvements = imp

    def fake_get_fb(self, section, video_path, round_number=1):
        if round_number == 1:
            calls["semantic"] += 1
            if calls["semantic"] <= 2:   # 前两次不符,第三次通过
                return FB(True, ["[SEMANTIC] x"])
            return FB(False, [])
        calls["layout"] += 1
        return FB(False, [])

    def fake_optimize(self, section, feedback):
        if feedback.has_issues:      # 只统计真正的重写(排版轮无 issues 也会调 optimize,no-op)
            calls["optimize"] += 1
        return True

    monkeypatch.setattr(agent.TeachingVideoAgent, "get_mllm_feedback", fake_get_fb)
    monkeypatch.setattr(agent.TeachingVideoAgent, "optimize_with_feedback", fake_optimize)

    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.learning_topic = "T"
    inst.feedback_rounds = 2
    inst.max_semantic_rewrites = 2
    inst.section_videos = {"section_1": "/tmp/v.mp4"}
    inst.video_feedbacks = {}
    inst.output_dir = tmp_path
    (tmp_path / "alignment.json").write_text(
        '{"section_1": {"checked": 1, "matched": 0, "score": 0.0, "rewrites": 0, "rows": []}}', encoding="utf-8")

    sec = Section(id="section_1", title="t", lecture_lines=["a"], animations=["x"])
    inst._run_feedback_loops(sec, "section_1")

    import json as _json
    al = _json.loads((tmp_path / "alignment.json").read_text(encoding="utf-8"))
    assert al["section_1"]["rewrites"] == 2  # 闭环次数入档

    assert calls["semantic"] == 3      # 两次不符 + 一次复检通过
    assert calls["optimize"] == 2      # 恰好用满预算
    assert calls["layout"] == 1        # 排版轮照常一轮


def test_semantic_writes_alignment_json(monkeypatch, tmp_path):
    import json as _json

    def fake_vlm(prompt, image_paths, max_tokens=800, max_retries=3):
        return _Resp('{"match": [true, false], "missing": ["", "相加过程"]}')

    monkeypatch.setattr(agent, "request_vlm_images", fake_vlm)
    monkeypatch.setattr(agent, "semantic_line_times", lambda lf, d, n: [0.5] * n)
    monkeypatch.setattr(agent, "extract_frames", lambda v, t: ["/tmp/f.png"] * len(t))
    monkeypatch.setattr(agent, "ffprobe_duration", lambda p: 10.0)

    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.learning_topic = "T"; inst.feedback_rounds = 2
    inst.section_codes = {"s": "c"}; inst.video_feedbacks = {}
    inst.extractor = type("E", (), {"extract_grid_positions": lambda s, c: {}, "generate_position_table": lambda s, p: ""})()
    inst.narration_script = None
    inst.section_timelines = {}
    inst.output_dir = tmp_path

    sec = Section(id="s", title="t", lecture_lines=["行一", "行二"], animations=["a1", "a2"])
    fb = inst.get_mllm_feedback(sec, "/tmp/v.mp4", round_number=1)

    data = _json.loads((tmp_path / "alignment.json").read_text(encoding="utf-8"))
    assert "s" in data
    entry = data["s"]
    assert entry["checked"] == 2 and entry["matched"] == 1
    assert abs(entry["score"] - 0.5) < 1e-9
    assert entry["rows"][1]["match"] is False and "相加过程" in entry["rows"][1]["missing"]


def test_parse_failure_writes_nothing(monkeypatch, tmp_path):
    def fake_vlm(prompt, image_paths, max_tokens=800, max_retries=3):
        return _Resp("这不是JSON")

    monkeypatch.setattr(agent, "request_vlm_images", fake_vlm)
    monkeypatch.setattr(agent, "semantic_line_times", lambda lf, d, n: [0.5] * n)
    monkeypatch.setattr(agent, "extract_frames", lambda v, t: ["/tmp/f.png"] * len(t))
    monkeypatch.setattr(agent, "ffprobe_duration", lambda p: 10.0)

    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.learning_topic = "T"; inst.feedback_rounds = 2
    inst.section_codes = {"s": "c"}; inst.video_feedbacks = {}
    inst.extractor = type("E", (), {"extract_grid_positions": lambda s, c: {}, "generate_position_table": lambda s, p: ""})()
    inst.narration_script = None
    inst.section_timelines = {}
    inst.output_dir = tmp_path

    sec = Section(id="s", title="t", lecture_lines=["行一"], animations=["a"])
    fb = inst.get_mllm_feedback(sec, "/tmp/v.mp4", round_number=1)
    assert fb.has_issues is False
    assert not (tmp_path / "alignment.json").exists()   # 解析失败不得写虚假满分


def test_semantic_line_times_precise_windows():
    t = agent.semantic_line_times([30, 40, 50], duration_s=8.0, n_lines=3)
    assert t == [15 / 15, 50 / 15, 95 / 15]                      # 各窗中点(累计帧/fps)


def test_semantic_line_times_fallback():
    assert agent.semantic_line_times(None, 6.0, 3) == [1.0, 3.0, 5.0]
    assert agent.semantic_line_times([30, 40], 9.0, n_lines=3) == [1.5, 4.5, 7.5]  # 行数不符→等分


def test_semantic_feedback_batches_all_lines(monkeypatch):
    """6 行 → 2 批(5+1)全覆盖;批判定按全局行号合并。"""
    calls = []

    def fake_vlm(prompt, image_paths, max_tokens=800, max_retries=3):
        calls.append(prompt)
        if "第1行" in prompt:                                     # 批 1(行 1-5)
            return _Resp('{"match": [true, true, true, true, false], "missing": ["", "", "", "", "缺对象X"]}')
        return _Resp('{"match": [false], "missing": ["缺对象Y"]}')

    monkeypatch.setattr(agent, "request_vlm_images", fake_vlm)
    monkeypatch.setattr(agent, "semantic_line_times", lambda lf, d, n: [0.5] * n)
    monkeypatch.setattr(agent, "extract_frames", lambda v, t: ["/tmp/f.png"] * len(t))
    monkeypatch.setattr(agent, "ffprobe_duration", lambda p: 10.0)

    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.learning_topic = "批测"; inst.feedback_rounds = 2
    inst.section_codes = {"section_1": "code"}; inst.video_feedbacks = {}
    inst.extractor = type("E", (), {"extract_grid_positions": lambda s, c: {}, "generate_position_table": lambda s, p: ""})()
    inst.narration_script = None
    inst.section_timelines = {"section_1": {"line_frames": [30] * 6}}
    inst.output_dir = None

    sec = Section(id="section_1", title="t",
                  lecture_lines=[f"行{i}" for i in range(1, 7)], animations=["a"] * 6)
    fb = inst._semantic_feedback(sec, "/tmp/v.mp4")
    assert len(calls) == 2                                           # 5+1 两批
    assert fb.has_issues
    probs = fb.suggested_improvements
    assert any("第5行" in p and "对象X" in p for p in probs)         # 全局行号回映射
    assert any("第6行" in p and "对象Y" in p for p in probs)
    assert [r["i"] for r in inst._last_sem_rows] == list(range(6))   # 全覆盖不采样


def test_feedback_improve_prompt_carries_contract():
    """B1:反馈改写 prompt 必须携带常量契约+标记块+时间窗——否则改写产物被
    渲染前审计丢弃,语义重写再度空转(单测假 LLM 恰好合规掩盖了此洞)。"""
    from prompts import get_feedback_improve_code
    p = get_feedback_improve_code(feedback="[SEMANTIC] x", code="LINE_FRAMES = [30]\nclass A: pass")
    assert "LINE_FRAMES" in p and "FRAME_END" in p               # 常量契约
    assert "Lecture Line" in p                                    # 标记块结构
    assert "时间" in p or "帧" in p                                # 时间窗约束
