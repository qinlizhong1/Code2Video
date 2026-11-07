import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";

/**
 * 教学骨架 PoC —— 复刻 TeachingScene 布局:左侧讲义栏 + 右侧动画区。
 * 原语组件(LecturePanel/Arrow/Axes2d/Square)即未来 stage3_remotion 的生成约束。
 */

const LINES = [
  "向量 A 沿 x 轴前进",
  "向量 B 竖直向上",
  "首尾相接得 A+B",
];

const LINE_WINDOW = 50; // 每行 50 帧(150 帧 / 3 行)

const LecturePanel: React.FC<{ title: string; lines: string[]; active: number }> = ({ title, lines, active }) => (
  <div style={{ position: "absolute", left: 24, top: 40, width: 260 }}>
    <div style={{ fontSize: 22, fontWeight: 700, color: "#fff", marginBottom: 18 }}>{title}</div>
    {lines.map((l, i) => (
      <div
        key={i}
        style={{
          fontSize: 15,
          color: i === active ? "#f5b83d" : "#d8dce4",
          marginBottom: 10,
          paddingLeft: 8,
          borderLeft: i === active ? "3px solid #f5b83d" : "3px solid transparent",
          transition: "none",
        }}
      >
        {l}
      </div>
    ))}
  </div>
);

const Arrow: React.FC<{ x1: number; y1: number; x2: number; y2: number; color: string; opacity?: number }> = ({
  x1, y1, x2, y2, color, opacity = 1,
}) => {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len, uy = dy / len;
  const tip = 10;
  const bx = x2 - ux * tip, by = y2 - uy * tip;
  const px = -uy, py = ux;
  return (
    <g opacity={opacity}>
      <line x1={x1} y1={y1} x2={bx} y2={by} stroke={color} strokeWidth={4} />
      <polygon
        points={`${x2},${y2} ${bx + px * 5},${by + py * 5} ${bx - px * 5},${by - py * 5}`}
        fill={color}
      />
    </g>
  );
};

const Axes2d: React.FC<{ ox: number; oy: number; size: number }> = ({ ox, oy, size }) => (
  <g>
    <line x1={ox} y1={oy} x2={ox + size} y2={oy} stroke="#7a8291" strokeWidth={2} />
    <line x1={ox} y1={oy} x2={ox} y2={oy - size} stroke="#7a8291" strokeWidth={2} />
  </g>
);

export const TeachingScene: React.FC = () => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  // 当前行高亮:按时间窗推进
  const active = Math.min(Math.floor((frame - 10) / LINE_WINDOW), LINES.length - 1);

  // 动画区坐标(SVG 画布覆盖右侧)
  const OX = 420, OY = 380;

  // 动画 1(行 0):蓝箭头在第 10~40 帧从原点长到 (200, 0)
  const growA = interpolate(frame, [10, 40], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  // 动画 2(行 1):橙箭头在第 60~90 帧长到 (0, -160)
  const growB = interpolate(frame, [60, 90], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  // 动画 3(行 2):红箭头在第 110~135 帧长到 (200, -160);同时方块淡入
  const growC = interpolate(frame, [110, 135], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fadeIn = interpolate(frame, [115, 130], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <div style={{ flex: 1, backgroundColor: "#101319" }}>
      <LecturePanel title="Sec 1: 向量加法" lines={LINES} active={Math.max(active, 0)} />
      <svg width={854} height={480} style={{ position: "absolute", top: 0, left: 0 }}>
        <Axes2d ox={OX} oy={OY} size={240} />
        <Arrow x1={OX} y1={OY} x2={OX + 200 * growA} y2={OY} color="#4a90e2" />
        <Arrow x1={OX + 200} y1={OY} x2={OX + 200} y2={OY - 160 * growB} color="#e2954a" />
        <Arrow x1={OX} y1={OY} x2={OX + 200 * growC} y2={OY - 160 * growC} color="#e25a5a" />
        <rect x={OX + 210} y={OY - 60} width={40} height={40} fill="#4a9d6f" opacity={fadeIn} rx={4} />
      </svg>
    </div>
  );
};
