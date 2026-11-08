"""timeline.json:构建/校验/合并;违规必须全部报出。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from timeline import build_timeline, merge_scene, scene_entry, validate_timeline


def mk_scene(sid="scene_1", frames=(30, 40), frame_end=79, video="/v.mp4"):
    return scene_entry(sid, "标题", ["行一", "行二"], list(frames), frame_end, video=video)


def test_build_and_validate_ok():
    t = build_timeline("manim", 15, [mk_scene()])
    assert t["engine"] == "manim" and t["fps"] == 15 and t["resolution"] == "854x480"
    assert validate_timeline(t) == []
    s = t["scenes"][0]
    assert s["windows"][0] == {"start_frame": 0, "end_frame": 30, "start_s": 0.0, "end_s": 2.0}


def test_validate_reports_all_violations():
    bad = build_timeline("vue", 0, [mk_scene(frames=(0, 40), frame_end=30),
                                    mk_scene(sid="scene_1")])  # 引擎/fps/零帧/越界/重复 id
    v = validate_timeline(bad)
    for frag in ("engine", "fps", "帧数", "frame_end", "scene_id"):
        assert any(frag in msg for msg in v), v


def test_line_frame_length_mismatch_flagged():
    bad = scene_entry("s", "t", ["一行"], [10, 10], 20)
    assert any("行数" in m for m in validate_timeline(build_timeline("manim", 15, [bad])))


def test_merge_scene_roundtrip_and_replace(tmp_path):
    p = tmp_path / "timeline.json"
    merge_scene(p, "blender", 15, mk_scene("scene_1", (10, 10), 20))
    merge_scene(p, "blender", 15, mk_scene("scene_2", (10, 10), 20))
    merge_scene(p, "blender", 15, mk_scene("scene_1", (49, 50), 99))  # 覆盖 scene_1
    data = json.loads(p.read_text(encoding="utf-8"))
    assert [s["scene_id"] for s in data["scenes"]] == ["scene_1", "scene_2"]
    assert data["scenes"][0]["line_frames"] == [49, 50]


def test_merge_scene_invalid_raises(tmp_path):
    p = tmp_path / "timeline.json"
    with pytest.raises(RuntimeError):
        merge_scene(p, "manim", 15, mk_scene(frames=(0, 5), frame_end=3))
