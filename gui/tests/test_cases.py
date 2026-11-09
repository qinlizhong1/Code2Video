import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cases as cases_mod


def _make_case(case: Path):
    (case / "media" / "videos" / "section_1" / "480p15").mkdir(parents=True)
    (case / "media" / "videos" / "section_1" / "480p15" / "Section1Scene.mp4").write_bytes(b"\x00" * 1024)
    (case / "storyboard.json").write_text(
        '{"sections": [{"id": "section_1", "title": "甲", "lecture_lines": ["行一"], "animations": ["A1"]}]}',
        encoding="utf-8",
    )
    (case / "outline.json").write_text('{"topic": "主题", "target_audience": "x", "sections": []}', encoding="utf-8")
    (case / "主题_voiced_subbed.mp4").write_bytes(b"\x00" * 2048)
    return case


def test_list_cases_summary(tmp_path):
    _make_case(tmp_path / "P1_CLAUDE" / "0-主题")
    items = cases_mod.list_cases(tmp_path)
    assert len(items) == 1
    item = items[0]
    assert item["prefix"] == "P1_CLAUDE"
    assert item["topic"] == "主题"
    assert item["sections"] == 1
    assert item["final_video"].endswith(".mp4")


def test_case_detail_sections(tmp_path):
    case = _make_case(tmp_path / "P1_CLAUDE" / "0-主题")
    detail = cases_mod.case_detail(case)
    assert detail["sections"][0]["id"] == "section_1"
    assert detail["sections"][0]["video"].endswith("Section1Scene.mp4")
    assert detail["final_video"] is not None


def test_list_cases_alignment_score(tmp_path):
    case = _make_case(tmp_path / "P1_CLAUDE" / "0-主题")
    (case / "alignment.json").write_text(json.dumps({
        "section_1": {"checked": 4, "matched": 4, "score": 1.0, "rewrites": 0, "rows": []},
        "section_2": {"checked": 4, "matched": 2, "score": 0.5, "rewrites": 1, "rows": []},
    }), encoding="utf-8")
    items = cases_mod.list_cases(tmp_path)
    assert items[0]["alignment_score"] == 0.75   # 行数加权:6/8
    assert items[0]["alignment_rewrites"] == 1


def test_engine_detection(tmp_path):
    # manim
    c1 = _make_case(tmp_path / "PM_CLAUDE" / "0-a")
    (c1 / "section_1.py").write_text("from manim import *\nclass S(Scene): pass", encoding="utf-8")
    # blender(骨架含 bpy)
    c2 = _make_case(tmp_path / "PB_CLAUDE" / "0-b")
    (c2 / "section_1.py").write_text("import bpy\nctx = setup_teaching_scene('t', [])", encoding="utf-8")
    # remotion
    c3 = _make_case(tmp_path / "PR_CLAUDE" / "0-c")
    (c3 / "section_1.tsx").write_text('import { Teach } from "./skeleton";', encoding="utf-8")
    items = {i["dir_name"]: i for i in cases_mod.list_cases(tmp_path)}
    assert items["0-a"]["engine"] == "manim"
    assert items["0-b"]["engine"] == "blender"
    assert items["0-c"]["engine"] == "remotion"


def test_list_cases_filters_non_case_dirs(tmp_path):
    # 真 case:含 outline;假目录:voice_work/__pycache__/media 等工作子目录
    real = tmp_path / "P_CLAUDE" / "0-主题"
    real.mkdir(parents=True)
    (real / "outline.json").write_text('{"topic": "T"}')
    for junk in ("voice_work", "__pycache__", "media"):
        (tmp_path / "P_CLAUDE" / junk).mkdir()
    items = cases_mod.list_cases(tmp_path)
    assert [i["dir_name"] for i in items] == ["0-主题"]


def test_case_detail_tolerates_missing_storyboard(tmp_path):
    # HAND/code_only case 可能没有 storyboard.json(未渲染未绑定):详情不应 500
    case = tmp_path / "H" / "0-x"
    case.mkdir(parents=True)
    (case / "outline.json").write_text('{"topic": "x"}')
    d = cases_mod.case_detail(case)
    assert d["sections"] == [] and d["topic"] == "x"
