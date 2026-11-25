import React from "react";
import { getInputProps, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

/**
 * Code2Video Remotion 教学骨架。
 * 生成代码只 import 本模块并组合原语;时间窗与讲义高亮由 Teach/useTeach 自动管理。
 *
 * useTeach 接受两种行规格:
 *   - number(n):总时长均分 n 行(简单场景/测试)
 *   - number[](每行帧数):由口播真实时长换算的逐行预算(生产管线),与配音严格对齐
 *
 * 纯净模式(默认):不渲染左侧讲义栏,动画网格居中全屏。
 * 渲染命令经 --props='{"clean":false} 切回讲义栏+右置网格。
 */

export const FPS = 15;
export const WIDTH = 854;
export const HEIGHT = 480;

const isClean = (): boolean => {
  const p = getInputProps() as { clean?: boolean };
  return p.clean !== false;
};

// 动画区网格(与 Manim/Blender 版语义一致):PANEL=讲义栏模式右置;CLEAN=居中全屏
// CLEAN 原点按典型使用区间(col 0-3 / row 0-2)居中定标,而非整张点阵几何居中
const GRID_PANEL = { ox: 420, oy: 380, dx: 70, dy: 60 };
const GRID_CLEAN = { ox: 320, oy: 330, dx: 70, dy: 60 };
const gridLayout = () => (isClean() ? GRID_CLEAN : GRID_PANEL);

function lineWindows(total: number, spec: number | number[]): { starts: number[]; ends: number[] } {
  const starts: number[] = [], ends: number[] = [];
  if (Array.isArray(spec)) {
    let acc = 0;
    for (const f of spec) { starts.push(acc); acc += Math.max(1, Math.round(f)); ends.push(acc); }
    return { starts, ends };
  }
  const pad = Math.round(total * 0.05);
  const span = total - pad * 2;
  for (let i = 0; i < spec; i++) {
    starts.push(pad + Math.round((span * i) / spec));
    ends.push(pad + Math.round((span * (i + 1)) / spec));
  }
  return { starts, ends };
}

export function useTeach(lineSpec: number | number[]) {
  const frame = useCurrentFrame();
  const { durationInFrames: total } = useVideoConfig();
  const { starts, ends } = lineWindows(total, lineSpec);
  let active = 0;
  for (let i = 0; i < starts.length; i++) if (frame >= starts[i]) active = i;
  const win = (i: number): [number, number] => [starts[i], ends[i]];
  const lerp = (f: number, range: [number, number], output: [number, number]) =>
    interpolate(f, range, output, { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const g = gridLayout();
  const grid = (col: number, row: number): [number, number] => [g.ox + col * g.dx, g.oy - row * g.dy];
  return { frame, total, active, win, lerp, grid };
}

const LecturePanel: React.FC<{ title: string; lines: string[]; active: number }> = ({ title, lines, active }) => (
  <div style={{ position: "absolute", left: 24, top: 40, width: 300 }}>
    <div style={{ fontSize: 22, fontWeight: 700, color: "#fff", marginBottom: 18 }}>{title}</div>
    {lines.map((l, i) => (
      <div
        key={i}
        style={{
          fontSize: 15,
          lineHeight: 1.5,
          color: i === active ? "#f5b83d" : "#d8dce4",
          marginBottom: 10,
          paddingLeft: 8,
          borderLeft: i === active ? "3px solid #f5b83d" : "3px solid transparent",
        }}
      >
        {l}
      </div>
    ))}
  </div>
);

export const Teach: React.FC<{
  title: string; lines: string[]; lineSpec?: number | number[]; children?: React.ReactNode;
}> = ({ title, lines, lineSpec, children }) => {
  const frame = useCurrentFrame();
  const { durationInFrames: total } = useVideoConfig();
  const { starts } = lineWindows(total, lineSpec ?? lines.length);
  let active = 0;
  for (let i = 0; i < starts.length; i++) if (frame >= starts[i]) active = i;

  return (
    <div style={{ flex: 1, backgroundColor: "#101319", fontFamily: '"PingFang SC", system-ui, sans-serif' }}>
      {isClean() ? null : <LecturePanel title={title} lines={lines} active={active} />}
      <svg width={WIDTH} height={HEIGHT} style={{ position: "absolute", top: 0, left: 0 }}>
        {children}
      </svg>
    </div>
  );
};

export const Arrow: React.FC<{
  x1: number; y1: number; x2: number; y2: number; color?: string; opacity?: number; dashed?: boolean;
}> = ({ x1, y1, x2, y2, color = "#4a90e2", opacity = 1, dashed = false }) => {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len, uy = dy / len;
  const tip = Math.min(10, len * 0.4);
  const bx = x2 - ux * tip, by = y2 - uy * tip;
  const px = -uy, py = ux;
  return (
    <g opacity={opacity}>
      <line x1={x1} y1={y1} x2={bx} y2={by} stroke={color} strokeWidth={4} strokeLinecap="round"
            strokeDasharray={dashed ? "7 6" : undefined} />
      <polygon points={`${x2},${y2} ${bx + px * 5},${by + py * 5} ${bx - px * 5},${by - py * 5}`} fill={color} />
    </g>
  );
};

export const Axes2d: React.FC<{ x?: number; y?: number; size?: number; color?: string }> = ({
  x, y, size = 240, color = "#7a8291",
}) => {
  const g = gridLayout();
  const ox = x ?? g.ox, oy = y ?? g.oy;
  return (
    <g>
      <line x1={ox} y1={oy} x2={ox + size} y2={oy} stroke={color} strokeWidth={2} />
      <line x1={ox} y1={oy} x2={ox} y2={oy - size} stroke={color} strokeWidth={2} />
    </g>
  );
};

export const Square: React.FC<{ x: number; y: number; size?: number; color?: string; opacity?: number }> = ({
  x, y, size = 44, color = "#4a9d6f", opacity = 1,
}) => <rect x={x - size / 2} y={y - size / 2} width={size} height={size} rx={4} fill={color} opacity={opacity} />;

export const Circle: React.FC<{ x: number; y: number; r?: number; color?: string; opacity?: number }> = ({
  x, y, r = 22, color = "#4a90e2", opacity = 1,
}) => <circle cx={x} cy={y} r={r} fill={color} opacity={opacity} />;

export const Label: React.FC<{ x: number; y: number; text: string; color?: string; fontSize?: number; opacity?: number }> = ({
  x, y, text, color = "#e8eaf0", fontSize = 16, opacity = 1,
}) => (
  <text x={x} y={y} fill={color} fontSize={fontSize} fontFamily='"PingFang SC", system-ui' opacity={opacity}>
    {text}
  </text>
);

// 镜头原语:以画布中心为支点的移动+缩放变换组(包住动画元素)
export const Cam: React.FC<{
  t0: number; t1: number; x0: number; y0: number; z0: number;
  x1: number; y1: number; z1: number; children?: React.ReactNode;
}> = ({ t0, t1, x0, y0, z0, x1, y1, z1, children }) => {
  const frame = useCurrentFrame();
  const k = interpolate(frame, [t0, t1], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const cx = x0 + (x1 - x0) * k, cy = y0 + (y1 - y0) * k, z = z0 + (z1 - z0) * k;
  return <g transform={`translate(${WIDTH / 2 - cx * z}, ${HEIGHT / 2 - cy * z}) scale(${z})`}>{children}</g>;
};

// ───────── CS 域原语:拓扑图 / 层级堆叠 / 缓冲队列 ─────────
// 声明式:只描述"有什么"(数据),坐标、避让、标签归属由组件内部计算;
// 动画值(packet/opacity/highlight)仍由外部 t.lerp 驱动,保持纯函数渲染。

type TGNode = {
  id: string;
  label: string;
  col?: number;                                   // 列号(0 起,同列自动竖排)
  kind?: "client" | "server" | "store" | "plain"; // 配色语义
  slots?: string[];                               // 节点内小格子(分区/分片)
};

type TGEdge = {
  from: string;
  to: string;
  label?: string;
  packet?: number;                                // 0..1 消息包沿边位置(t.lerp 驱动)
  color?: string;
  dashed?: boolean;
};

const KIND_COLORS: Record<string, string> = {
  client: "#4a90e2", server: "#e2954a", store: "#4a9d6f", plain: "#8a93a6",
};

const NODE_W = 104;
const nodeBoxH = (slots?: string[]) => 36 + (slots && slots.length ? 16 + Math.ceil(slots.length / 4) * 18 : 0);

// 线段与节点边框交点:箭头永远锚在形状边缘,不穿入内部(排版纪律的构造性实现)
function borderPoint(cx: number, cy: number, w: number, h: number, tx: number, ty: number): [number, number] {
  const dx = tx - cx, dy = ty - cy;
  if (dx === 0 && dy === 0) return [cx + w / 2, cy];
  const sx = dx !== 0 ? (w / 2) / Math.abs(dx) : Infinity;
  const sy = dy !== 0 ? (h / 2) / Math.abs(dy) : Infinity;
  const s = Math.min(sx, sy);
  return [cx + dx * s, cy + dy * s];
}

export const TopologyGraph: React.FC<{
  nodes: TGNode[];
  edges: TGEdge[];
  x?: number; y?: number; width?: number; height?: number;
  highlight?: string;
  opacity?: number;
}> = ({ nodes, edges, x = WIDTH / 2, y = HEIGHT / 2, width = 760, height = 400, highlight, opacity = 1 }) => {
  const colOf = (n: TGNode) => n.col ?? 0;
  const nCols = Math.max(1, ...nodes.map((n) => colOf(n) + 1));
  const colX = (c: number) => x - width / 2 + (width * (c + 0.5)) / nCols;

  const layout: Record<string, { cx: number; cy: number; h: number }> = {};
  for (let c = 0; c < nCols; c++) {
    const members = nodes.filter((n) => colOf(n) === c);
    const gap = members.length > 1 ? Math.max(18, (height - members.reduce((s, n) => s + nodeBoxH(n.slots), 0)) / (members.length - 1)) : 0;
    const totalH = members.reduce((s, n) => s + nodeBoxH(n.slots), 0) + gap * (members.length - 1);
    let cursor = y - totalH / 2;
    for (const n of members) {
      const h = nodeBoxH(n.slots);
      layout[n.id] = { cx: colX(c), cy: cursor + h / 2, h };
      cursor += h + gap;
    }
  }

  return (
    <g opacity={opacity}>
      {edges.map((e, i) => {
        const a = layout[e.from], b = layout[e.to];
        if (!a || !b) return null;
        const color = e.color ?? "#9aa5b8";
        const [x1, y1] = borderPoint(a.cx, a.cy, NODE_W, a.h, b.cx, b.cy);
        const [x2, y2] = borderPoint(b.cx, b.cy, NODE_W, b.h, a.cx, a.cy);
        const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
        const len = Math.hypot(x2 - x1, y2 - y1) || 1;
        const px = -(y2 - y1) / len, py = (x2 - x1) / len;
        // 边标签选点:中点垂直偏移多档候选,避开两端节点盒(短边时 +14 会压进格子)
        const inBox = (qx: number, qy: number) =>
          [a, b].some((n) => Math.abs(qx - n.cx) < NODE_W / 2 + 10 && Math.abs(qy - n.cy) < n.h / 2 + 10);
        let lx = mx + px * 16, ly = my + py * 16;
        for (const d of [16, -16, 30, -30, 44]) {
          const qx = mx + px * d, qy = my + py * d;
          if (!inBox(qx, qy)) { lx = qx; ly = qy; break; }
        }
        const k = e.packet ?? -1;
        return (
          <g key={`e${i}`}>
            <Arrow x1={x1} y1={y1} x2={x2} y2={y2} color={color} dashed={e.dashed} />
            {e.label ? (
              <text x={lx} y={ly + 4} fill="#c8d0dc" fontSize={12}
                    fontFamily='"PingFang SC", system-ui' textAnchor="middle">{e.label}</text>
            ) : null}
            {k >= 0 && k <= 1 ? (
              <g>
                <circle cx={x1 + (x2 - x1) * k} cy={y1 + (y2 - y1) * k} r={9} fill={color} opacity={0.25} />
                <circle cx={x1 + (x2 - x1) * k} cy={y1 + (y2 - y1) * k} r={5} fill={color} />
              </g>
            ) : null}
          </g>
        );
      })}
      {nodes.map((n) => {
        const p = layout[n.id];
        const color = KIND_COLORS[n.kind ?? "plain"];
        const h = nodeBoxH(n.slots);
        const rows = n.slots && n.slots.length ? Math.ceil(n.slots.length / 4) : 0;
        return (
          <g key={n.id}>
            <rect x={p.cx - NODE_W / 2} y={p.cy - h / 2} width={NODE_W} height={h} rx={8}
                  fill={color} fillOpacity={0.12} stroke={color} strokeWidth={2} />
            {highlight === n.id ? (
              <rect x={p.cx - NODE_W / 2 - 4} y={p.cy - h / 2 - 4} width={NODE_W + 8} height={h + 8} rx={11}
                    fill="none" stroke="#f5b83d" strokeWidth={2.5} />
            ) : null}
            <text x={p.cx} y={p.cy - h / 2 + (rows ? 17 : h / 2 + 5)} fill="#e8eaf0" fontSize={14}
                  fontFamily='"PingFang SC", system-ui' textAnchor="middle">{n.label}</text>
            {(n.slots ?? []).map((s, j) => {
              const row = Math.floor(j / 4), idx = j % 4;
              const rowCount = Math.min(4, n.slots!.length - row * 4);
              const cw = 22, cg = 4;
              const rowW = rowCount * cw + (rowCount - 1) * cg;
              const sx = p.cx - rowW / 2 + idx * (cw + cg);
              const sy = p.cy - h / 2 + 30 + row * 18;
              return (
                <g key={j}>
                  <rect x={sx} y={sy} width={cw} height={13} rx={2.5}
                        fill={color} fillOpacity={0.25} stroke={color} strokeWidth={1} />
                  <text x={sx + cw / 2} y={sy + 10.5} fill="#dfe4ee" fontSize={9}
                        fontFamily='"PingFang SC", system-ui' textAnchor="middle">{s}</text>
                </g>
              );
            })}
          </g>
        );
      })}
    </g>
  );
};

export const StackedLayers: React.FC<{
  layers: (string | { label: string; sub?: string })[];
  x?: number; y?: number; width?: number; layerH?: number; gap?: number;
  highlight?: number;
  opacity?: number;
}> = ({ layers, x = WIDTH / 2, y = HEIGHT / 2, width = 300, layerH = 36, gap = 10, highlight, opacity = 1 }) => {
  const items = layers.map((l) => (typeof l === "string" ? { label: l } : l));
  const totalH = items.length * layerH + (items.length - 1) * gap;
  return (
    <g opacity={opacity}>
      {items.map((l, i) => {
        const cy = y - totalH / 2 + i * (layerH + gap) + layerH / 2;
        const hot = highlight === i;
        return (
          <g key={i}>
            <rect x={x - width / 2} y={cy - layerH / 2} width={width} height={layerH} rx={7}
                  fill="#4a90e2" fillOpacity={hot ? 0.3 : 0.12}
                  stroke={hot ? "#f5b83d" : "#5b8dd6"} strokeWidth={hot ? 2.5 : 1.6} />
            <text x={x} y={cy + (l.sub ? 0 : 5)} fill="#e8eaf0" fontSize={14}
                  fontFamily='"PingFang SC", system-ui' textAnchor="middle">{l.label}</text>
            {l.sub ? (
              <text x={x} y={cy + 12} fill="#aab3c2" fontSize={10}
                    fontFamily='"PingFang SC", system-ui' textAnchor="middle">{l.sub}</text>
            ) : null}
          </g>
        );
      })}
    </g>
  );
};

export const BufferQueue: React.FC<{
  items: string[];
  capacity?: number;
  title?: string;
  x?: number; y?: number; cellW?: number; cellH?: number;
  highlight?: number;
  opacity?: number;
}> = ({ items, capacity, title, x = WIDTH / 2, y = HEIGHT / 2, cellW = 58, cellH = 34, highlight, opacity = 1 }) => {
  const cells = Math.max(items.length, capacity ?? 0);
  const totalW = cells * cellW + (cells - 1) * 6;
  const x0 = x - totalW / 2;
  return (
    <g opacity={opacity}>
      {title ? (
        <text x={x} y={y - cellH / 2 - 14} fill="#aab3c2" fontSize={13}
              fontFamily='"PingFang SC", system-ui' textAnchor="middle">{title}</text>
      ) : null}
      {Array.from({ length: cells }).map((_, i) => {
        const cx = x0 + i * (cellW + 6) + cellW / 2;
        const filled = i < items.length;
        const hot = highlight === i;
        return (
          <g key={i}>
            <rect x={cx - cellW / 2} y={y - cellH / 2} width={cellW} height={cellH} rx={5}
                  fill={filled ? "#e2954a" : "none"} fillOpacity={0.16}
                  stroke={hot ? "#f5b83d" : filled ? "#e2954a" : "#6b7688"}
                  strokeWidth={hot ? 2.5 : 1.6}
                  strokeDasharray={filled ? undefined : "5 4"} />
            {filled ? (
              <text x={cx} y={y + 5} fill="#e8eaf0" fontSize={12}
                    fontFamily='"PingFang SC", system-ui' textAnchor="middle">{items[i]}</text>
            ) : null}
          </g>
        );
      })}
      <Arrow x1={x + totalW / 2 + 10} y1={y} x2={x + totalW / 2 + 42} y2={y} color="#9aa5b8" />
    </g>
  );
};

export const SequenceDiagram: React.FC<{
  actors: string[];
  events: { from: number; to: number; label: string; color?: string; progress?: number }[];
  x?: number; y?: number; width?: number; rowH?: number;
  opacity?: number;
}> = ({ actors, events, x = WIDTH / 2, y = HEIGHT / 2 + 20, width = 560, rowH = 64, opacity = 1 }) => {
  const n = Math.max(actors.length, 2);
  const laneX = (i: number) => x - width / 2 + (width * (i + 0.5)) / n;
  const topY = y - (events.length * rowH) / 2;
  const boxH = 34;
  return (
    <g opacity={opacity}>
      {actors.map((a, i) => (
        <g key={i}>
          <rect x={laneX(i) - 62} y={topY} width={124} height={boxH} rx={7}
                fill="#4a90e2" fillOpacity={0.16} stroke="#5b8dd6" strokeWidth={1.6} />
          <text x={laneX(i)} y={topY + 21} fill="#e8eaf0" fontSize={13}
                fontFamily='"PingFang SC", system-ui' textAnchor="middle">{a}</text>
          <line x1={laneX(i)} y1={topY + boxH} x2={laneX(i)} y2={topY + boxH + events.length * rowH + 8}
                stroke="#46506a" strokeWidth={1.2} strokeDasharray="6 5" />
        </g>
      ))}
      {events.map((e, i) => {
        const y0 = topY + boxH + (i + 0.5) * rowH;
        const p = Math.max(0, Math.min(1, e.progress ?? 1));
        const x1 = laneX(e.from), x2 = laneX(e.to);
        const xe = x1 + (x2 - x1) * p;
        const dir = Math.sign(x2 - x1) || 1;
        const color = e.color ?? "#e2954a";
        return (
          <g key={i}>
            <line x1={x1} y1={y0} x2={xe} y2={y0} stroke={color} strokeWidth={2.2} />
            {p > 0.98 ? (
              <polygon points={`${x2},${y0} ${x2 - dir * 10},${y0 - 5} ${x2 - dir * 10},${y0 + 5}`} fill={color} />
            ) : null}
            <text x={(x1 + x2) / 2} y={y0 - 8} fill="#dfe4ee" fontSize={12}
                  fontFamily='"PingFang SC", system-ui' textAnchor="middle">{e.label}</text>
          </g>
        );
      })}
    </g>
  );
};

export const ArrayBars: React.FC<{
  values: number[];
  labels?: string[];
  highlights?: number[];
  x?: number; y?: number; width?: number; maxH?: number;
  opacity?: number;
}> = ({ values, labels, highlights = [], x = WIDTH / 2, y = HEIGHT / 2 + 40, width = 440, maxH = 150, opacity = 1 }) => {
  const vmax = Math.max(...values, 1);
  const n = Math.max(values.length, 1);
  const bw = width / n - 8;
  const x0 = x - width / 2;
  const baseY = y + maxH / 2;
  return (
    <g opacity={opacity}>
      {values.map((v, i) => {
        const h = Math.max(18, (maxH * v) / vmax);
        const cx = x0 + i * (width / n) + bw / 2;
        const hot = highlights.includes(i);
        return (
          <g key={i}>
            <rect x={cx - bw / 2} y={baseY - h} width={bw} height={h} rx={3}
                  fill={hot ? "#f5b83d" : "#4a90e2"} fillOpacity={hot ? 0.5 : 0.35}
                  stroke={hot ? "#f5b83d" : "#5b8dd6"} strokeWidth={hot ? 2.2 : 1.4} />
            <text x={cx} y={baseY + 14} fill="#aab3c2" fontSize={11}
                  fontFamily='"PingFang SC", system-ui' textAnchor="middle">{labels ? labels[i] : v}</text>
          </g>
        );
      })}
      <line x1={x0 - 10} y1={baseY} x2={x0 + width + 10} y2={baseY} stroke="#46506a" strokeWidth={1.5} />
    </g>
  );
};

export const TreeLayout: React.FC<{
  nodes: { id: string; label: string; level: number; slots?: string[] }[];
  edges: { from: string; to: string; color?: string }[];
  x?: number; y?: number; width?: number; levelH?: number; nodeW?: number;
  highlight?: string;
  opacity?: number;
}> = ({ nodes, edges, x = WIDTH / 2, y = HEIGHT / 2, width = 520, levelH = 74, nodeW = 92, highlight, opacity = 1 }) => {
  const byLevel = new Map<number, typeof nodes>();
  for (const nd of nodes) {
    const arr = byLevel.get(nd.level) ?? [];
    arr.push(nd);
    byLevel.set(nd.level, arr);
  }
  const levels = [...byLevel.keys()].sort((a, b) => a - b);
  const maxCount = Math.max(1, ...levels.map((l) => byLevel.get(l)!.length));
  const totalH = (levels.length - 1) * levelH + 34;
  const posOf = (nd: (typeof nodes)[number]) => {
    const li = levels.indexOf(nd.level);
    const members = byLevel.get(nd.level)!;
    const order = members.indexOf(nd);
    const rowW = (width * members.length) / maxCount;
    return { cx: x - width / 2 + rowW * (order + 0.5), cy: y - totalH / 2 + li * levelH + 17 };
  };
  return (
    <g opacity={opacity}>
      {edges.map((e, i) => {
        const a = nodes.find((nd) => nd.id === e.from);
        const b = nodes.find((nd) => nd.id === e.to);
        if (!a || !b) return null;
        const pa = posOf(a), pb = posOf(b);
        return <line key={i} x1={pa.cx} y1={pa.cy + 16} x2={pb.cx} y2={pb.cy - 16}
                     stroke={e.color ?? "#5b8dd6"} strokeWidth={1.6} />;
      })}
      {nodes.map((nd) => {
        const p = posOf(nd);
        const hot = highlight === nd.id;
        return (
          <g key={nd.id}>
            <rect x={p.cx - nodeW / 2} y={p.cy - 16} width={nodeW} height={32} rx={6}
                  fill="#4a90e2" fillOpacity={hot ? 0.32 : 0.13}
                  stroke={hot ? "#f5b83d" : "#5b8dd6"} strokeWidth={hot ? 2.4 : 1.5} />
            <text x={p.cx} y={p.cy + 4} fill="#e8eaf0" fontSize={12}
                  fontFamily='"PingFang SC", system-ui' textAnchor="middle">{nd.label}</text>
            {nd.slots ? (
              <text x={p.cx} y={p.cy + 14} fill="#aab3c2" fontSize={9}
                    fontFamily='"PingFang SC", system-ui' textAnchor="middle">{nd.slots.join(" | ")}</text>
            ) : null}
          </g>
        );
      })}
    </g>
  );
};
