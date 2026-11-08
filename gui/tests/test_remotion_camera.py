"""Remotion 镜头原语:Cam 变换组源码契约 + prompt 文档。"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import Section
from prompts import get_prompt3_code_remotion

REMOTION_DIR = Path(__file__).resolve().parent.parent.parent / "src" / "remotion"


def test_skeleton_exports_cam():
    src = (REMOTION_DIR / "src" / "skeleton.tsx").read_text(encoding="utf-8")
    assert "export const Cam" in src
    assert "transform" in src and "scale" in src


def test_prompt_documents_cam():
    s = Section(id="section_1", title="t", lecture_lines=["a"], animations=["x"])
    p = get_prompt3_code_remotion("", s, "Section1Scene")
    assert "<Cam" in p


ENTRY = """
import React from "react";
import { Composition, registerRoot } from "remotion";
import { Teach, useTeach, Arrow, Axes2d, Cam, Label } from "./skeleton";

const LINES = ["镜头推近", "复位"];
const LINE_FRAMES = [20, 20];

const TestCam = () => {
  const t = useTeach(LINE_FRAMES);
  const [gx, gy] = t.grid(1, 1);
  return (
    <Teach title="镜头测试" lines={LINES} lineSpec={LINE_FRAMES}>
      <Cam t0={5} t1={15} x0={427} y0={240} z0={1} x1={gx} y1={gy} z1={1.4}>
        <Axes2d />
        <Arrow x1={gx} y1={gy} x2={gx + 120} y2={gy} color="#4a90e2" />
        <Label x={gx} y={gy + 20} text="A" />
      </Cam>
    </Teach>
  );
};

registerRoot(() => (
  <Composition id="TestCam" component={TestCam} width={854} height={480} fps={15} durationInFrames={40} />
));
"""


@pytest.mark.slow
def test_cam_renders(tmp_path):
    entry = REMOTION_DIR / "src" / "test_entry_cam.tsx"
    entry.write_text(ENTRY, encoding="utf-8")
    out = tmp_path / "cam.mp4"
    try:
        r = subprocess.run(
            ["node", "node_modules/.bin/remotion", "render", "src/test_entry_cam.tsx", "TestCam",
             str(out), "--codec=h264", "--log=error"],
            cwd=REMOTION_DIR, capture_output=True, text=True, timeout=600,
        )
        assert out.exists() and out.stat().st_size > 5000, f"渲染失败:\n{r.stdout[-600:]}\n{r.stderr[-600:]}"
    finally:
        entry.unlink(missing_ok=True)
