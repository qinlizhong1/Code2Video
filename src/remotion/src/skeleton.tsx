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
  x1: number; y1: number; x2: number; y2: number; color?: string; opacity?: number;
}> = ({ x1, y1, x2, y2, color = "#4a90e2", opacity = 1 }) => {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len, uy = dy / len;
  const tip = Math.min(10, len * 0.4);
  const bx = x2 - ux * tip, by = y2 - uy * tip;
  const px = -uy, py = ux;
  return (
    <g opacity={opacity}>
      <line x1={x1} y1={y1} x2={bx} y2={by} stroke={color} strokeWidth={4} strokeLinecap="round" />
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
