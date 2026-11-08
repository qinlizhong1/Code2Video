import React from "react";
import { Composition, registerRoot } from "remotion";
import { Teach, useTeach, Arrow, Axes2d, Square, Circle, Label } from "./skeleton";

const LINES = [
  "角不变，放大缩小得相似三角形",
  "对应边成比例，比值记为 k",
  "两角相等即可判定相似（AA）",
  "周长比 = k，面积比 = k²",
  "地图比例尺、影子测高都靠它",
];

// Helper to build triangle path string from centroid + scale
const triPts = (cx: number, cy: number, scale: number) => {
  // base triangle vertices around centroid
  const pts = [
    [0, -60],
    [-50, 40],
    [50, 40],
  ];
  return pts.map(([x, y]) => `${cx + x * scale},${cy + y * scale}`);
};

// Safe lerp wrapper: ensures inputRange is strictly increasing
const safeLerp = (
  frame: number,
  range: [number, number],
  output: [number, number]
) => {
  const [r0, r1] = range;
  if (r1 <= r0) {
    return output[1];
  }
  return (frame <= r0
    ? output[0]
    : frame >= r1
    ? output[1]
    : output[0] + ((frame - r0) / (r1 - r0)) * (output[1] - output[0])) as number;
};

const Section3Scene = () => {
  const t = useTeach(LINES.length);

  // Animation area center-ish
  const cx = 420;
  const cy = 320;

  // Step 1: scale from 0.6 to 1.3
  const [a0, a1] = t.win(0);
  const growStart = Math.min(a0 + 2, a1 - 4);
  const growEnd = Math.max(a0 + 2, a1 - 4);
  const grow = safeLerp(t.frame, [growStart, growEnd], [0.6, 1.3]);
  const ghostPts = triPts(cx, cy, 0.6).join(" ");
  const livePts = triPts(cx, cy, grow).join(" ");
  const similarOpacity = safeLerp(t.frame, [a1 - 20, a1 - 4], [0, 1]);

  // Step 2: brackets a, b, c
  const [b0, b1] = t.win(1);
  const showBrackets = safeLerp(t.frame, [b0, b0 + 8], [0, 1]);
  const kChipOpacity = safeLerp(t.frame, [b1 - 25, b1 - 6], [0, 1]);
  const arrowStretch = safeLerp(t.frame, [b0 + 4, b0 + 20], [1, 1.15]);

  // Step 3: AA
  const [c0, c1] = t.win(2);
  const aaOpacity = safeLerp(t.frame, [c0, c0 + 8], [0, 1]);
  const pulse = 0.7 + 0.3 * Math.sin((t.frame / 5) * Math.PI);
  const stampOpacity = safeLerp(t.frame, [c1 - 22, c1 - 6], [0, 1]);

  // Step 4: perimeter/area
  const [d0, d1] = t.win(3);
  const tileProg = safeLerp(t.frame, [d0 + 2, d0 + 35], [0, 1]);
  const gridProg = safeLerp(t.frame, [d0 + 35, d1 - 20], [0, 1]);
  const areaChip = safeLerp(t.frame, [d1 - 20, d1 - 4], [0, 1]);

  // Step 5: real-world
  const [e0, e1] = t.win(4);
  const mapOpacity = safeLerp(t.frame, [e0, e0 + 8], [0, 1]);
  const shadowOpacity = safeLerp(t.frame, [e0 + 8, e0 + 20], [0, 1]);
  const ratioLabelOpacity = safeLerp(t.frame, [e1 - 20, e1 - 4], [0, 1]);

  return (
    <Teach title="Sec 3: 相似三角形与比例" lines={LINES}>
      <Axes2d x={cx - 200} y={cy + 100} size={120} color="#334" />

      {/* ========== Step 1: Similar triangles (always visible lightly) ========== */}
      <polygon points={ghostPts} fill="none" stroke="#ffffff" strokeDasharray="5 4" strokeWidth={1.5} opacity={0.7} />
      <polygon points={livePts} fill="#4A90D9" fillOpacity={0.3} stroke="#4A90D9" strokeWidth={2} />
      {/* angle arcs - 3 small circles at vertices */}
      {triPts(cx, cy, grow).map((p, i) => {
        const [px, py] = p.split(",").map(Number);
        return <Circle key={`arc${i}`} x={px} y={py} r={6} color="#FFFFFF" opacity={0.6} />;
      })}
      <Label x={cx} y={cy - 100} text="相似 (similar)" color="#4A90D9" fontSize={16} opacity={similarOpacity} />

      {/* ========== Step 2: Brackets & ratio chip ========== */}
      <Arrow x1={cx + 50 * grow} y1={cy + 40 * grow} x2={cx + 50 * grow + 60 * arrowStretch} y2={cy + 40 * grow + 40} color="#FFD700" opacity={showBrackets} />
      <Label x={cx - 90} y={cy - 20} text="a" color="#FFD700" fontSize={14} opacity={showBrackets} />
      <Label x={cx + 100} y={cy - 10} text="a'" color="#FFD700" fontSize={14} opacity={showBrackets} />
      <Label x={cx - 40} y={cy + 70} text="b" color="#FFD700" fontSize={14} opacity={showBrackets} />
      <Label x={cx + 60} y={cy + 75} text="b'" color="#FFD700" fontSize={14} opacity={showBrackets} />
      <Label x={cx - 80} y={cy - 40} text="c" color="#FFD700" fontSize={14} opacity={showBrackets} />
      <Label x={cx + 110} y={cy - 50} text="c'" color="#FFD700" fontSize={14} opacity={showBrackets} />
      {/* Ratio chip */}
      <rect x={cx + 130} y={cy - 180} width={180} height={36} rx={8} fill="#FFD700" fillOpacity={kChipOpacity} stroke="#333" strokeWidth={1} />
      <Label x={cx + 220} y={cy - 168} text="k = a'/a = b'/b = c'/c" color="#1a1a1a" fontSize={12} opacity={kChipOpacity} />

      {/* ========== Step 3: Two triangles with AA ========== */}
      <g opacity={aaOpacity}>
        {/* Triangle 1 (left) */}
        <polygon points={`${cx - 260},${cy - 120} ${cx - 330},${cy + 80} ${cx - 200},${cy + 80}`} fill="#4A90D9" fillOpacity={0.2} stroke="#4A90D9" strokeWidth={2} />
        {/* Triangle 2 (right) */}
        <polygon points={`${cx - 60},${cy - 140} ${cx - 160},${cy + 100} ${cx + 20},${cy + 100}`} fill="#4A90D9" fillOpacity={0.2} stroke="#4A90D9" strokeWidth={2} />
        {/* Arc red pair (top-left vertices) */}
        <Circle x={cx - 260} y={cy - 120} r={8} color="#FF4D4D" opacity={pulse} />
        <Circle x={cx - 60} y={cy - 140} r={8} color="#FF4D4D" opacity={pulse} />
        {/* Arc blue pair (bottom) */}
        <Circle x={cx - 330} y={cy + 80} r={8} color="#4A90D9" opacity={pulse} />
        <Circle x={cx - 160} y={cy + 100} r={8} color="#4A90D9" opacity={pulse} />
      </g>
      <g opacity={stampOpacity}>
        <rect x={cx + 20} y={cy - 60} width={140} height={44} rx={6} fill="#2E8B57" stroke="#1a5c37" strokeWidth={2} />
        <Label x={cx + 90} y={cy - 40} text="AA 判定" color="#FFFFFF" fontSize={18} />
      </g>

      {/* ========== Step 4: perimeter bar + area grid ========== */}
      {/* Perimeter bar: draw k tiles of the smaller side along the bigger side */}
      {[0, 1, 2].map((i) => {
        const seg = Math.min(1, Math.max(0, tileProg * 3 - i));
        const x0 = cx - 200 + i * 40;
        return (
          <rect
            key={`tile${i}`}
            x={x0}
            y={cy + 140}
            width={38 * seg}
            height={22}
            fill="#FFD700"
            fillOpacity={0.6}
            stroke="#333"
            strokeWidth={1}
          />
        );
      })}
      <Label x={cx - 120} y={cy + 175} text="周长比 = k" color="#FFD700" fontSize={13} opacity={tileProg > 0.5 ? 1 : 0.4} />
      {/* Area grid of squares inside big triangle (approximated with a small grid block) */}
      {[0, 1, 2].map((r) =>
        [0, 1, 2].map((c) => {
          const idx = r * 3 + c;
          const appear = Math.min(1, Math.max(0, gridProg * 9 - idx));
          return (
            <rect
              key={`cell${r}-${c}`}
              x={cx + 60 + c * 22}
              y={cy + 40 + r * 22}
              width={20}
              height={20}
              fill="#4A90D9"
              fillOpacity={0.35 * appear}
              stroke="#4A90D9"
              strokeWidth={1}
              opacity={appear}
            />
          );
        })
      )}
      <g opacity={areaChip}>
        <rect x={cx + 60} y={cy + 125} width={140} height={32} rx={6} fill="#2E8B57" />
        <Label x={cx + 130} y={cy + 140} text="面积比 = k²" color="#FFFFFF" fontSize={14} />
      </g>

      {/* ========== Step 5: Real-world map + shadow ========== */}
      <g opacity={mapOpacity}>
        {/* Map icon (left) */}
        <rect x={cx - 380} y={cy - 160} width={80} height={60} fill="#EEE" stroke="#666" strokeWidth={1.5} />
        <Label x={cx - 340} y={cy - 135} text="地图" color="#333" fontSize={12} />
        <Label x={cx - 340} y={cy - 110} text="1:1000" color="#4A90D9" fontSize={11} />
        {/* Dashed connector */}
        <line x1={cx - 300} y1={cy - 130} x2={cx - 200} y2={cy - 130} stroke="#4A90D9" strokeWidth={1.5} strokeDasharray="4 3" />
        {/* Building silhouette (real) */}
        <rect x={cx - 190} y={cy - 180} width={50} height={100} fill="#4A90D9" fillOpacity={0.5} stroke="#4A90D9" strokeWidth={2} />
        <polygon points={`${cx - 195},${cy - 180} ${cx - 165},${cy - 200} ${cx - 135},${cy - 180}`} fill="#4A90D9" fillOpacity={0.6} stroke="#4A90D9" strokeWidth={2} />
      </g>
      <g opacity={shadowOpacity}>
        {/* Stick + shadow (yellow) */}
        <line x1={cx + 100} y1={cy - 20} x2={cx + 100} y2={cy + 60} stroke="#FFD700" strokeWidth={3} />
        <line x1={cx + 100} y1={cy + 60} x2={cx + 180} y2={cy + 60} stroke="#FFD700" strokeWidth={2} strokeDasharray="4 2" />
        {/* Building + shadow (blue) */}
        <line x1={cx + 220} y1={cy - 60} x2={cx + 220} y2={cy + 60} stroke="#4A90D9" strokeWidth={4} />
        <line x1={cx + 220} y1={cy + 60} x2={cx + 380} y2={cy + 60} stroke="#4A90D9" strokeWidth={3} strokeDasharray="4 2" />
        <Label x={cx + 140} y={cy + 90} text="影长比" color="#FFD700" fontSize={12} opacity={ratioLabelOpacity} />
        <Label x={cx + 300} y={cy + 90} text="Δ 相似" color="#4A90D9" fontSize={12} opacity={ratioLabelOpacity} />
      </g>
    </Teach>
  );
};

registerRoot(() => (
  <Composition id="Section3Scene" component={Section3Scene} width={854} height={480} fps={15} durationInFrames={150} />
));