"""E2E:manim 真实重生成一节 → timeline.json 落盘且校验通过 → 成片时长在容差内。

真实消耗 DeepSeek + edge-tts + manim 渲染(约 1-3 分钟)。
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from timeline import validate_timeline

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "src"
CASE = SRC / "CASES" / "BM-MANIM_CLAUDE" / "0-三角形的世界从内角和到相似"


def _ffprobe_dur(p):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
        capture_output=True, text=True,
    ).stdout.strip()
    return float(out)


@pytest.mark.slow
def test_manim_budget_e2e():
    assert CASE.exists(), f"基准案例缺失: {CASE}"
    (CASE / "timeline.json").unlink(missing_ok=True)

    r = subprocess.run(
        [str(ROOT / ".venv" / "bin" / "python"), "agent.py",
         "--regen_section", "section_1", "--case_dir", str(CASE),
         "--no_feedback", "--engine", "manim"],
        cwd=SRC, capture_output=True, text=True, timeout=2400,
    )
    assert r.returncode == 0, f"regen 失败:\n{r.stdout[-1500:]}\n{r.stderr[-800:]}"

    tl_path = CASE / "timeline.json"
    assert tl_path.exists(), "timeline.json 未落盘"
    data = json.loads(tl_path.read_text(encoding="utf-8"))
    violations = validate_timeline(data)
    assert violations == [], violations

    scene = next(s for s in data["scenes"] if s["scene_id"] == "section_1")
    assert scene["line_frames"] and scene["video"]
    video = Path(scene["video"])
    assert video.exists()

    budget = scene["frame_end"] / data["fps"]
    actual = _ffprobe_dur(video)
    assert abs(actual - budget) <= max(2.0, 0.15 * budget), \
        f"时长超差: 实测 {actual:.2f}s vs 预算 {budget:.2f}s"
