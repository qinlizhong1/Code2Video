import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";

/**
 * Code2Video Remotion 教学骨架。
 * 生成代码只 import 本模块并组合原语;时间窗与讲义高亮由 Teach/useTeach 自动管理。
 *
 * useTeach 接受两种行规格:
 *   - number(n):总时长均分 n 行(简单场景/测试)
 *   - number[](每行帧数):由口播真实时长换算的逐行预算(生产管线),与配音严格对齐
 */

export const FPS = 15;
export const WIDTH = 854;
export const HEIGHT = 480;

// 右侧动画区网格(与 Manim/Blender 版语义一致)
const GRID_OX = 420, GRID_OY = 380, GRID_DX = 70, GRID_DY = 60;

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
  const grid = (col: number, row: number): [number, number] => [GRID_OX + col * GRID_DX, GRID_OY - row * GRID_DY];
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
      <LecturePanel title={title} lines={lines} active={active} />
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
  x = GRID_OX, y = GRID_OY, size = 240, color = "#7a8291",
}) => (
  <g>
    <line x1={x} y1={y} x2={x + size} y2={y} stroke={color} strokeWidth={2} />
    <line x1={x} y1={y} x2={x} y2={y - size} stroke={color} strokeWidth={2} />
  </g>
);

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
