"""timeline v2:audio_actual/words/manual 字段 + overrides 读写 + section_timing 优先级。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import RunConfig, Section, TeachingVideoAgent
from timeline import (load_overrides, merge_scene, record_audio_actual,
                      save_override, scene_entry)


def _mk_timeline(tmp_path):
    p = tmp_path / "timeline.json"
    merge_scene(p, "manim", 15, scene_entry("section_1", "t", ["a", "b"], [30, 40], 70))
    return p


def test_record_audio_actual_merges(tmp_path):
    p = _mk_timeline(tmp_path)
    words = [[{"t": "CPU", "s": 0.1, "e": 0.4}], [{"t": "L1", "s": 0.0, "e": 0.3}]]
    ok = record_audio_actual(p, "section_1", [(0.0, 2.1), (2.45, 5.3)], 5.9, words=words)
    assert ok is True
    s = json.loads(p.read_text(encoding="utf-8"))["scenes"][0]
    assert s["audio_actual"][1] == {"start_s": 2.45, "end_s": 5.3, "dur_s": 2.85}
    assert s["visual_actual_s"] == 5.9
    assert s["words"][0][0]["t"] == "CPU"


def test_record_audio_actual_skips_unknown_scene(tmp_path):
    p = _mk_timeline(tmp_path)
    assert record_audio_actual(p, "section_9", [(0, 1)], 1.0) is False


def test_merge_scene_preserves_audio_truth(tmp_path):
    p = _mk_timeline(tmp_path)
    record_audio_actual(p, "section_1", [(0.0, 2.1)], 2.2, words=[[{"t": "a", "s": 0, "e": 2}]])
    # retime/regen 场景:新 scene 覆盖,音频三键必须保留
    merge_scene(p, "manim", 15, scene_entry("section_1", "t", ["a", "b"], [50, 60], 119, manual=True))
    s = json.loads(p.read_text(encoding="utf-8"))["scenes"][0]
    assert s["audio_actual"][0]["end_s"] == 2.1
    assert s["words"][0][0]["t"] == "a"
    assert s["line_frames"] == [50, 60] and s["manual"] is True


def test_override_roundtrip_and_guard(tmp_path):
    save_override(tmp_path, "section_1", [20, 30], n_lines=2, note="人工")
    assert load_overrides(tmp_path) == {"section_1": {"line_frames": [20, 30], "note": "人工"}}
    with pytest.raises(ValueError):
        save_override(tmp_path, "section_1", [20], n_lines=2)


def test_section_timing_prefers_override(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "narration_line_seconds", lambda lines, voice=None: [2.4, 2.4])
    save_override(tmp_path, "section_1", [45, 44], n_lines=2)  # 89 帧 vs TTS 预算 82 帧(+9%,过对账)
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path; inst.section_timelines = {}
    inst._section_narration_lines = lambda s: ["a", "b"]
    sec = Section(id="section_1", title="t", lecture_lines=["a", "b"], animations=["x"])
    frames, frame_end = inst.section_timing(sec)
    assert frames == [45, 44] and frame_end == 98  # 45+44 + 0.6s*15 尾巴(同 frame_budget)
    assert inst.section_timelines["section_1"]["manual"] is True


def test_section_timing_stale_override_ignored(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "narration_line_seconds", lambda lines, voice=None: [2.4, 2.4])
    save_override(tmp_path, "section_1", [20], n_lines=1)  # 行数过期
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path; inst.section_timelines = {}
    inst._section_narration_lines = lambda s: ["a", "b"]
    sec = Section(id="section_1", title="t", lecture_lines=["a", "b"], animations=["x"])
    frames, frame_end = inst.section_timing(sec)
    assert frames == [41, 41]  # 回退 TTS 预算
