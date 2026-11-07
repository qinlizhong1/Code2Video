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
                  animations=["a1", "a2"])
    fb = inst.get_mllm_feedback(sec, "/tmp/v.mp4", round_number=1)

    assert "向量 A 沿 x 轴" in captured["prompt"]
    assert fb.has_issues is True
    assert any("A+B 是对角线" in s and "SEMANTIC" in s for s in fb.suggested_improvements)
