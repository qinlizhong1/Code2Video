"""B4 组件真实渲染冒烟:manim 五组件一场景 + Remotion 三组件一合成(零 LLM)。

组件是给 LLM 用的 API,自己没渲染过就不算存在——语法/布局错误只能靠真渲染暴露。
"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "prompts"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

ROOT = Path(__file__).resolve().parent.parent.parent
VENV = ROOT / ".venv" / "bin" / "python"

MANIM_SCENE = '''
from manim import *
import numpy as np
{base}

class B4Smoke(TeachingScene):
    def construct(self):
        self.setup_layout("B4", ["组件冒烟"])
        c = self.place_at_grid(self.node_box("Client", "#4C8BF5"), "B2")
        s = self.place_at_grid(self.node_box("Server", "#2A9D8F"), "B5")
        self.play(FadeIn(c), FadeIn(s))
        pkt = self.packet("GET")
        self.send_packet(pkt, c, s)
        self.play(FadeOut(pkt))
        stack = self.place_at_grid(self.level_stack(["L1", "L2", "L3", "DRAM"]), "D2", 0.6)
        bars = self.place_at_grid(self.array_bars([3, 1, 2], ["a", "b", "c"]), "E5", 0.7)
        self.play(FadeIn(stack), FadeIn(bars))
        self.wait(0.3)
'''


@pytest.mark.slow
def test_manim_components_render(tmp_path):
    from base_class import base_class
    scene = tmp_path / "b4_smoke.py"
    scene.write_text(MANIM_SCENE.format(base=base_class), encoding="utf-8")
    r = subprocess.run([str(VENV), "-m", "manim", "-ql", "--disable_caching", str(scene), "B4Smoke"],
                       capture_output=True, text=True, timeout=300, cwd=str(tmp_path))
    out = tmp_path / "media" / "videos" / "b4_smoke" / "480p15" / "B4Smoke.mp4"
    assert r.returncode == 0 and out.exists() and out.stat().st_size > 10000, \
        f"manim 组件渲染失败:\n{r.stderr[-1200:]}"


REMOTION_ENTRY = '''
import { registerRoot, Composition } from "remotion";
import { SequenceDiagram, ArrayBars, TreeLayout } from "./skeleton";

const B4 = () => (
  <>
    <SequenceDiagram actors={["客户端", "服务器"]}
      events={[{ from: 0, to: 1, label: "SYN", progress: 1 },
               { from: 1, to: 0, label: "SYN-ACK", progress: 1 }]} />
    <ArrayBars values={[3, 1, 2]} highlights={[1]} y={180} />
    <TreeLayout y={300}
      nodes={[{ id: "r", label: "根", level: 0 }, { id: "a", label: "A", level: 1 }, { id: "b", label: "B", level: 1 }]}
      edges={[{ from: "r", to: "a" }, { from: "r", to: "b" }]} />
  </>
);
registerRoot(() => (
  <Composition id="B4Smoke" component={B4} durationInFrames={30} fps={15} width={854} height={480} />
));
'''


@pytest.mark.slow
def test_remotion_components_render(tmp_path):
    entry = ROOT / "src" / "remotion" / "src" / "__b4_smoke.tsx"
    entry.write_text(REMOTION_ENTRY, encoding="utf-8")
    try:
        r = subprocess.run(["node", "node_modules/.bin/remotion", "render",
                            "src/__b4_smoke.tsx", "B4Smoke", str(tmp_path / "b4.mp4")],
                           capture_output=True, text=True, timeout=300, cwd=str(ROOT / "src" / "remotion"))
        out = tmp_path / "b4.mp4"
        assert r.returncode == 0 and out.exists() and out.stat().st_size > 1000, \
            f"remotion 组件渲染失败:\n{r.stderr[-1200:]}"
    finally:
        entry.unlink(missing_ok=True)
