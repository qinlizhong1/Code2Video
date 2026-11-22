"""CS 域原语:TopologyGraph/StackedLayers/BufferQueue 真实渲染冒烟 + codegen prompt 契约。"""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
REMOTION_DIR = ROOT / "src" / "remotion"

ENTRY = """
import React from "react";
import { Composition, registerRoot } from "remotion";
import { Teach, useTeach, TopologyGraph, StackedLayers, BufferQueue } from "./skeleton";

const LINES = ["生产者把消息发送到 Broker", "CPU 逐级查缓存", "批次在缓冲区累积"];
const LINE_FRAMES = [15, 15, 15];

const TestCs = () => {
  const t = useTeach(LINE_FRAMES);
  const [a0, a1] = t.win(0);
  const send = t.lerp(t.frame, [a0 + 1, a1 - 1], [0, 1]);
  const [b0, b1] = t.win(1);
  const flash = t.lerp(t.frame, [b0 + 1, b1 - 1], [0, 1]);
  const [c0, c1] = t.win(2);
  const fill = Math.round(t.lerp(t.frame, [c0 + 1, c1 - 1], [0, 4]));
  return (
    <Teach title="CS 原语冒烟" lines={LINES} lineSpec={LINE_FRAMES}>
      <TopologyGraph opacity={send < 1 ? 1 : 0.55} highlight={send >= 1 ? "b2" : undefined}
        nodes={[
          { id: "p", label: "Producer", kind: "client" },
          { id: "b1", label: "Broker 1", kind: "server", slots: ["P0", "P1", "P2"] },
          { id: "b2", label: "Broker 2", kind: "server", slots: ["P0", "P1", "P2"] },
          { id: "b3", label: "Broker 3", kind: "server", slots: ["P0", "P1", "P2"] },
        ]}
        edges={[
          { from: "p", to: "b2", label: "发送消息", packet: send },
          { from: "b2", to: "b1", label: "副本同步", packet: Math.max(0, send * 2 - 1), dashed: true },
        ]} />
      <StackedLayers x={190} y={240} width={260} highlight={flash < 1 ? 1 : 2}
        layers={[{ label: "L1 Cache", sub: "~1ns" }, { label: "L2 Cache", sub: "~4ns" }, { label: "内存", sub: "~100ns" }]}
        opacity={t.frame >= b0 ? 1 : 0} />
      <BufferQueue x={640} y={110} title="记录累加器" capacity={5}
        items={["m1", "m2", "m3", "m4"].slice(0, Math.max(1, fill))}
        highlight={fill >= 4 ? 3 : undefined} opacity={t.frame >= c0 ? 1 : 0} />
    </Teach>
  );
};

registerRoot(() => (
  <Composition id="TestCs" component={TestCs} width={854} height={480} fps={15} durationInFrames={45} />
));
"""


def test_prompt_doc_carries_cs_primitives():
    """codegen 契约:API 文档必须收录三个 CS 原语并强制优先使用(否则 LLM 永远手拼坐标)。"""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from prompts.stage3_remotion import API_DOC
    for token in ("TopologyGraph", "StackedLayers", "BufferQueue", "packet"):
        assert token in API_DOC, f"API_DOC 缺 {token}"
    p = API_DOC
    assert "CS 域原语" in p and "优先" in p


@pytest.mark.slow
def test_cs_primitives_render(tmp_path):
    entry = REMOTION_DIR / "src" / "test_entry_cs.tsx"
    entry.write_text(ENTRY, encoding="utf-8")
    out = tmp_path / "cs.mp4"
    try:
        r = subprocess.run(
            ["node", "node_modules/.bin/remotion", "render", "src/test_entry_cs.tsx", "TestCs",
             str(out), "--codec=h264", "--log=error"],
            cwd=REMOTION_DIR, capture_output=True, text=True, timeout=600,
        )
        assert out.exists() and out.stat().st_size > 5000, f"渲染失败:\n{r.stdout[-800:]}\n{r.stderr[-800:]}"
        dur = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
            capture_output=True, text=True,
        ).stdout.strip()
        assert abs(float(dur) - 3.0) < 0.3
    finally:
        entry.unlink(missing_ok=True)
