"""Manim 镜头原语:基类换 MovingCameraScene,camera_focus/reset 契约,prompt 有文档。"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import Section, manim_base_source
from prompts import get_prompt3_code


def _section():
    return Section(id="section_1", title="t", lecture_lines=["a"], animations=["x"])


def test_base_class_camera_primitives():
    src = manim_base_source(True)
    assert "MovingCameraScene" in src
    assert "def camera_focus(self, target" in src and "def camera_reset(self" in src
    assert 'isinstance(target, str)' in src          # 网格串解析
    assert "_frame_w0" in src


def test_prompt3_documents_camera():
    p = get_prompt3_code("", _section(), manim_base_source(True))
    assert "camera_focus" in p and "camera_reset" in p


DRIVER_TMPL = """from manim import *
import numpy as np
{base}

class Section1Scene(TeachingScene):
    def construct(self):
        self.setup_layout("镜头测试", ["行一", "行二"])
        d = Arrow(self.grid["B2"], self.grid["D4"], buff=0)
        self.add(d)
        self.camera_focus("C3", zoom=1.3, run_time=0.5)
        self.camera_reset(run_time=0.5)
        self.wait(0.3)
"""


@pytest.mark.slow
def test_camera_primitives_render(tmp_path):
    driver = tmp_path / "cam_smoke.py"
    driver.write_text(DRIVER_TMPL.format(base=manim_base_source(True)), encoding="utf-8")
    out = tmp_path / "cam.mp4"
    r = subprocess.run(["../.venv/bin/manim".replace("../.venv", str(Path(__file__).resolve().parent.parent.parent / ".venv")),
                        "-ql", "--disable_caching", "-o", str(out),
                        str(driver), "Section1Scene"],
                       capture_output=True, text=True, cwd=tmp_path, timeout=300)
    assert out.exists() and out.stat().st_size > 5000, f"渲染失败:\n{r.stdout[-600:]}\n{r.stderr[-600:]}"
