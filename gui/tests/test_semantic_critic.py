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
        return _Resp('{"matches": [true, false], "issues": ["", "画面没有展示向量相加的过程"]}')

    monkeypatch.setattr(agent, "request_vlm_images", fake_vlm)
    monkeypatch.setattr(agent, "semantic_frame_times", lambda duration_s, n_lines: [0.5] * n_lines)
    monkeypatch.setattr(agent, "extract_frames", lambda video_path, times: ["/tmp/f1.png"] * len(times))
    monkeypatch.setattr(agent, "ffprobe_duration", lambda p: 10.0)

    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.learning_topic = "测试"
    inst.feedback_rounds = 2
    inst.section_codes = {"section_1": "code"}
    inst.video_feedbacks = {}
    inst.extractor = type("E", (), {"extract_grid_positions": lambda s, c: {}, "generate_position_table": lambda s, p: ""})()
    inst.narration_script = None

    sec = Section(id="section_1", title="t",
                  lecture_lines=["向量 A 沿 x 轴", "A+B 是对角线"],
                  animations=["Animation step 1: 蓝箭头沿x轴", "Animation step 2: 红箭头指向终点"])
    fb = inst.get_mllm_feedback(sec, "/tmp/v.mp4", round_number=1)

    assert "向量 A 沿 x 轴" in captured["prompt"]
    assert fb.has_issues is True
    assert any("A+B 是对角线" in s and "SEMANTIC" in s for s in fb.suggested_improvements)
    # 结构化:建议须携带该行动画描述原文
    assert any("红箭头指向终点" in s for s in fb.suggested_improvements)


def test_sampling_aligns_lines_with_frames(monkeypatch, tmp_path):
    """10 行节:prompt 只应包含被采样的 5 行,行帧一一对应(防「无证据误报」)。"""
    captured = {}

    def fake_vlm(prompt, image_paths, max_tokens=800, max_retries=3):
        captured["prompt"] = prompt
        captured["n_images"] = len(image_paths)
        return _Resp('{"matches": [true, true, true, true, true], "issues": ["", "", "", "", ""]}')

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

    ten = [f"第{i+1}行内容" for i in range(10)]
    sec = Section(id="s", title="t", lecture_lines=ten, animations=[])
    fb = inst.get_mllm_feedback(sec, "/tmp/v.mp4", round_number=1)

    body_lines = [l for l in ten if l in captured["prompt"]]
    assert len(body_lines) == 5, f"prompt 应只含 5 行采样,实际 {len(body_lines)}"
    assert captured["n_images"] == 5
    assert fb.has_issues is False


def test_semantic_prompt_requires_element_inventory():
    p = get_prompt4_semantic(["向量 A 沿 x 轴"])
    assert "元素" in p and ("先列出" in p or "清单" in p)   # 先列画面元素再判 match
    assert "missing" in p                                    # 指出讲稿提到但画面缺失的概念
