import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent.parent / "src"

EXAMPLE = '''
# --- 测试驱动:调用全部原语 ---
ctx = setup_teaching_scene("向量加法", ["向量 A 沿 x 轴", "向量 B 沿 y 轴", "A+B 是对角线"])
ctx.axes_2d()
a = ctx.arrow((0.0, 0.0, 0.0), (3.0, 0.0, 0.0), color=(0.2, 0.6, 0.95))
b = ctx.arrow((0.0, 0.0, 0.0), (0.0, 0.0, 2.5), color=(0.95, 0.6, 0.2))
ctx.label("A", (3.2, 0.0, -0.3))
ctx.highlight_line(0, frame=10)
ctx.animate_move(a, (0.0, 0.0, 0.0), 40, 70)  # 原地(验证可调用)
s = ctx.sphere((4.5, 0.0, 1.5), color=(0.4, 0.8, 0.4))
ctx.highlight_line(1, frame=50)
ctx.animate_scale(s, 60, 90)
ctx.highlight_line(2, frame=95)
c = ctx.arrow((0.0, 0.0, 0.0), (3.0, 0.0, 2.5), color=(0.9, 0.3, 0.3))
ctx.finish(OUT_TEST, frame_end=120)
print("[driver] DONE")
'''


@pytest.mark.slow
def test_blender_base_renders_all_primitives(tmp_path):
    base_src = (SRC / "blender_base.py").read_text(encoding="utf-8")
    assert "setup_teaching_scene" in base_src
    for prim in ("axes_2d", "arrow", "label", "highlight_line", "animate_move", "animate_scale", "sphere", "finish"):
        assert prim in base_src, f"骨架缺少原语 {prim}"

    out = tmp_path / "prim.mp4"
    driver = tmp_path / "driver.py"
    driver.write_text(
        base_src + f'\nOUT_TEST = "{out}"\n' + EXAMPLE,
        encoding="utf-8",
    )
    r = subprocess.run(
        ["blender", "-b", "-P", str(driver)],
        capture_output=True, text=True, timeout=600,
    )
    assert "[driver] DONE" in r.stdout, f"驱动未完成:\n{r.stdout[-800:]}\n{r.stderr[-800:]}"
    assert out.exists() and out.stat().st_size > 10000

    dur = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True,
    ).stdout.strip()
    assert abs(float(dur) - 8.0) < 0.5  # 120 帧 @15fps
