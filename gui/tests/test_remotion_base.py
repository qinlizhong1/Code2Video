import subprocess
from pathlib import Path

import pytest

REMOTION_DIR = Path(__file__).resolve().parent.parent.parent / "src" / "remotion"

ENTRY = """
import React from "react";
import { Composition, registerRoot } from "remotion";
import { Teach, useTeach, Arrow, Axes2d, Square, Circle, Label } from "./skeleton";

const LINES = ["向量 A 沿 x 轴", "向量 B 竖直向上", "A+B 合成"];
// 逐行帧预算(口播时长换算)——生产管线路径
const LINE_FRAMES = [14, 10, 11];

const TestR1 = () => {
  const t = useTeach(LINE_FRAMES);
  const [a0, a1] = t.win(0);
  const growA = t.lerp(t.frame, [a0, a1 - 2], [0, 1]);
  const [b0, b1] = t.win(1);
  const growB = t.lerp(t.frame, [b0, b1 - 2], [0, 1]);
  const [c0, c1] = t.win(2);
  const growC = t.lerp(t.frame, [c0, c1 - 2], [0, 1]);
  const [gx, gy] = t.grid(0, 0);
  return (
    <Teach title="骨架冒烟" lines={LINES} lineSpec={LINE_FRAMES}>
      <Axes2d />
      <Arrow x1={gx} y1={gy} x2={gx + 150 * growA} y2={gy} color="#4a90e2" />
      <Arrow x1={gx + 150} y1={gy} x2={gx + 150} y2={gy - 120 * growB} color="#e2954a" />
      <Arrow x1={gx} y1={gy} x2={gx + 150 * growC} y2={gy - 120 * growC} color="#e25a5a" />
      <Square x={gx + 170} y={gy - 60} opacity={growC} />
      <Circle x={gx + 230} y={gy - 100} opacity={growB} />
      <Label x={gx + 152} y={gy + 20} text="A" />
    </Teach>
  );
};

registerRoot(() => (
  <Composition id="TestR1" component={TestR1} width={854} height={480} fps={15} durationInFrames={37} />
));
"""


@pytest.mark.slow
def test_skeleton_renders(tmp_path):
    entry = REMOTION_DIR / "src" / "test_entry_r1.tsx"
    entry.write_text(ENTRY, encoding="utf-8")
    out = tmp_path / "r1.mp4"
    try:
        r = subprocess.run(
            ["node", "node_modules/.bin/remotion", "render", "src/test_entry_r1.tsx", "TestR1",
             str(out), "--codec=h264", "--log=error"],
            cwd=REMOTION_DIR, capture_output=True, text=True, timeout=600,
        )
        assert out.exists() and out.stat().st_size > 5000, f"渲染失败:\n{r.stdout[-600:]}\n{r.stderr[-600:]}"
        dur = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
            capture_output=True, text=True,
        ).stdout.strip()
        assert abs(float(dur) - 37 / 15) < 0.3  # 37 帧 @15fps(逐行预算)
    finally:
        entry.unlink(missing_ok=True)
