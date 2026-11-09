"""E2E:code_only 真实渲染(manim+ffmpeg):无 storyboard 自动合成 → 无声合并 → 增量跳过。"""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent as agent_mod
from agent import RunConfig, TeachingVideoAgent

ROOT = Path(__file__).resolve().parent.parent.parent
VENV_BIN = ROOT / ".venv" / "bin"

CODE_1 = '''LINE_FRAMES = [90, 90]
FRAME_END = 189

from manim import *

class Section1Scene(Scene):
    def construct(self):
        c = Circle(radius=1.5, color="#FFD700")
        self.play(Create(c), run_time=1)
        self.wait(2)
'''

CODE_2 = '''from manim import *

class Section2Scene(Scene):
    def construct(self):
        s = Square(side_length=2.0, color="#6FC3FF")
        self.play(Create(s), run_time=1)
        self.wait(2)
'''


def _agent(case_dir):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(engine="manim")
    inst.output_dir = case_dir
    inst.section_timelines = {}
    inst.section_videos = {}
    inst.learning_topic = "code_only_e2e"
    inst._timing_retried = set()
    return inst


@pytest.mark.slow
def test_code_only_e2e(tmp_path):
    os.environ["PATH"] = f"{VENV_BIN}{os.pathsep}{os.environ.get('PATH', '')}"
    (tmp_path / "section_1.py").write_text(CODE_1, encoding="utf-8")
    (tmp_path / "section_2.py").write_text(CODE_2, encoding="utf-8")

    video = _agent(tmp_path).code_only_run()

    # 1. storyboard 自动合成(数字序)
    sb = json.loads((tmp_path / "storyboard.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in sb["sections"]] == ["section_1", "section_2"]

    # 2. 无声片存在且时长 ≈ 两节和(各 ~3s)
    assert video.exists() and video.name.endswith("_silent.mp4")
    total = agent_mod.ffprobe_duration(video)
    v1 = agent_mod.find_section_video(tmp_path, "section_1")
    v2 = agent_mod.find_section_video(tmp_path, "section_2")
    assert v1 and v2
    assert abs(total - (agent_mod.ffprobe_duration(v1) + agent_mod.ffprobe_duration(v2))) <= 2.0

    # 3. 空 lecture_lines → 不入册 timeline 且不崩
    assert not (tmp_path / "timeline.json").exists()

    # 4. 重跑:增量跳过(两节 mp4 mtime 不变)
    m1, m2 = v1.stat().st_mtime_ns, v2.stat().st_mtime_ns
    video2 = _agent(tmp_path).code_only_run()
    assert v1.stat().st_mtime_ns == m1 and v2.stat().st_mtime_ns == m2
    assert video2.exists()
