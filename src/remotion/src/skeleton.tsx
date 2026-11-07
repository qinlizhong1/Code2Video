import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";

/**
 * Code2Video Remotion 教学骨架。
 * 生成代码只 import 本模块并组合原语;时间窗与讲义高亮由 Teach/useTeach 自动管理。
 *
 * 用法(生成的 section entry 结构):
 *   const t = useTeach(LINES.length);          // {frame,total,active,win(i),lerp,grid}
 *   <Teach title=".." lines={LINES}> ...SVG 原语... </Teach>
 */

export const FPS = 15;
export const WIDTH = 854;
export const HEIGHT = 480;

// 右侧动画区网格(与 Manim/Blender 版语义一致)
const GRID_OX = 420, GRID_OY = 380, GRID_DX = 70, GRID_DY = 60;

export function useTeach(nLines: number) {
  const frame = useCurrentFrame();
  const { durationInFrames: total } = useVideoConfig();
  const pad = Math.round(total * 0.05);
  const span = total - pad * 2;
  const win = (i: number): [number, number] => {
    const f0 = pad + Math.round((span * i) / nLines);
    const f1 = pad + Math.round((span * (i + 1)) / nLines);
    return [f0, f1];
  };
  const active = Math.max(0, Math.min(nLines - 1, Math.floor(((frame - pad) * nLines) / span)));
  const lerp = (f: number, range: [number, number], output: [number, number]) =>
    interpolate(f, range, output, { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const grid = (col: number, row: number): [number, number] => [GRID_OX + col * GRID_DX, GRID_OY - row * GRID_DY];
  return { frame, total, active, win, lerp, grid };
}

export const Teach: React.FC<{ title: string; lines: string[]; children?: React.ReactNode }> = ({
  title, lines, children,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames: total } = useVideoConfig();
  const n = lines.length;
  const pad = Math.round(total * 0.05);
  const span = total - pad * 2;
  const active = Math.max(0, Math.min(n - 1, Math.floor(((frame - pad) * n) / span)));

  return (
    <div style={{ flex: 1, backgroundColor: "#101319", fontFamily: '"PingFang SC", system-ui, sans-serif' }}>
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
