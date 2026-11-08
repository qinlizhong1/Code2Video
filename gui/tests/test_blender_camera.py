"""Blender 镜头原语:camera_move 关键帧 + _camera_authored 与 autofit 互斥。"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from prompts import get_prompt3_code_blender

SRC = Path(__file__).resolve().parent.parent.parent / "src"


def test_blender_camera_primitive_contract():
    src = agent.BLENDER_BASE_SRC
    assert "def camera_move(self, to, f0, f1, zoom=None)" in src
    assert "self._camera_authored = True" in src
    # autofit 早退检查 _camera_authored
    autofit_body = src.split("def _autofit_camera")[1].split("def ")[0]
    assert "self._camera_authored" in autofit_body
    # __init__ 初始化标志
    init_body = src.split("def __init__")[1].split("def ")[0]
    assert "self._camera_authored = False" in init_body


def test_blender_prompt_documents_camera():
    from agent import Section
    s = Section(id="section_1", title="t", lecture_lines=["a"], animations=["x"])
    p = get_prompt3_code_blender("", s, agent.blender_base_source(True), "media/out.mp4")
    assert "camera_move" in p


DRIVER = '''
# --- 测试驱动:镜头原语 ---
ctx = setup_teaching_scene("镜头测试", ["行一", "行二"])
ctx.axes_2d()
a = ctx.arrow(ctx.grid(0, 0), ctx.grid(2, 1), color=(0.2, 0.6, 0.95))
ctx.label("A", ctx.grid(2, 1))
ctx.camera_move((0.5, 0.6), 10, 40, zoom=12.0)
ctx.finish(OUT_TEST, frame_end=60)
print("[driver] DONE")
'''


@pytest.mark.slow
def test_camera_move_renders(tmp_path):
    base_src = agent.blender_base_source(True)
    out = tmp_path / "cam.mp4"
    driver = tmp_path / "driver.py"
    driver.write_text(base_src + f'\nOUT_TEST = "{out}"\n' + DRIVER, encoding="utf-8")
    r = subprocess.run(["blender", "-b", "-P", str(driver)],
                       capture_output=True, text=True, timeout=600)
    assert "[driver] DONE" in r.stdout, f"驱动未完成:\n{r.stdout[-600:]}\n{r.stderr[-600:]}"
    assert out.exists() and out.stat().st_size > 10000
