import React from "react";
import { Composition, registerRoot } from "remotion";
import { Teach, useTeach, Arrow, Axes2d, Square, Circle, Label } from "./skeleton";

const LINES = [
  "内角和定理：三角之和恒为180°",
  "关键一步：过顶点作平行线",
  "平行线内错角相等，角可迁移",
  "三角拼成直线，即180°，证毕",
  "推论：最多一个直角或钝角",
];

// Triangle vertices (center-left)
const Ax = 240;
const Ay = 340;
const Bx = 380;
const By = 340;
const Cx = 300;
const Cy = 220;

const Section2Scene = () => {
  const t = useTeach(LINES.length);

  // Line 0: triangle + angle sectors + chips + equation
  const [a0, a1] = t.win(0);
  const draw = t.lerp(t.frame, [a0, a0 + 8], [0, 1]);
  const sectorsIn = t.lerp(t.frame, [a0 + 6, a0 + 12], [0, 1]);
  const chipsOut = t.lerp(t.frame, [a0 + 15, a0 + 22], [0, 1]);
  const eqIn = t.lerp(t.frame, [a0 + 20, a1], [0, 1]);

  // Line 1: parallel line through top vertex
  const [b0, b1] = t.win(1);
  const parIn = t.lerp(t.frame, [b0 + 2, b1 - 2], [0, 1]);

  // Line 2: migrate angles to parallel line (alternate interior)
  const [c0, c1] = t.win(2);
  const migA = t.lerp(t.frame, [c0 + 2, c1 - 2], [0, 1]);
  const eqSign = t.lerp(t.frame, [c0 + 6, c1], [0, 1]);

  // Line 3: three sectors tile half-plane + protractor arc + check
  const [d0, d1] = t.win(3);
  const tile = t.lerp(t.frame, [d0 + 2, d0 + 10], [0, 1]);
  const arcIn = t.lerp(t.frame, [d0 + 8, d1 - 2], [0, 1]);
  const checkIn = t.lerp(t.frame, [d1 - 5, d1], [0, 1]);

  // Line 4: obtuse warning + text
  const [e0, e1] = t.win(4);
  const obtuse = t.lerp(t.frame, [e0 + 2, e0 + 8], [0, 1]);
  const warnIn = t.lerp(t.frame, [e0 + 6, e1 - 3], [0, 1]);
  const textIn = t.lerp(t.frame, [e0 + 8, e1], [0, 1]);

  // Helper: triangle sides
  const side = (x1: number, y1: number, x2: number, y2: number) => {
    const ex = x1 + (x2 - x1) * draw;
    const ey = y1 + (y2 - y1) * draw;
    return <line x1={x1} y1={y1} x2={ex} y2={ey} stroke="#8B5A2B" strokeWidth={3} />;
  };

  // Sector path (wedge) helper
  const wedge = (cx: number, cy: number, r: number, a1d: number, a2d: number, color: string, op: number) => {
    if (op <= 0.01) return null;
    const a1r = (a1d * Math.PI) / 180;
    const a2r = (a2d * Math.PI) / 180;
    const x1 = cx + r * Math.cos(a1r);
    const y1 = cy + r * Math.sin(a1r);
    const x2 = cx + r * Math.cos(a2r);
    const y2 = cy + r * Math.sin(a2r);
    const large = Math.abs(a2d - a1d) > 180 ? 1 : 0;
    const sweep = a2d > a1d ? 1 : 0;
    const d = `M ${cx} ${cy} L ${x1} ${y1} A ${r} ${r} 0 ${large} ${sweep} ${x2} ${y2} Z`;
    return <path d={d} fill={color} opacity={op * 0.5} stroke={color} strokeWidth={1.5} />;
  };

  // Angles (SVG y-down): A at (240,340), B at (380,340), C at (300,220)
  const angleA1 = Math.atan2(Cy - Ay, Cx - Ax) * (180 / Math.PI); // ~ -155.7
  const angleA2 = Math.atan2(By - Ay, Bx - Ax) * (180 / Math.PI); // ~ 0
  const angleB1 = Math.atan2(Ay - By, Ax - Bx) * (180 / Math.PI); // ~ 180
  const angleB2 = Math.atan2(Cy - By, Cx - Bx) * (180 / Math.PI); // ~ -122.5
  const angleC1 = Math.atan2(Ay - Cy, Ax - Cx) * (180 / Math.PI); // ~ 41.6
  const angleC2 = Math.atan2(By - Cy, Bx - Cx) * (180 / Math.PI); // ~ 41.6... actually opposite
  // C angles to A and B
  const cToA = Math.atan2(Ay - Cy, Ax - Cx) * (180 / Math.PI);
  const cToB = Math.atan2(By - Cy, Bx - Cx) * (180 / Math.PI);

  // Equation position
  const eqX = 620;
  const eqY = 250;

  // Parallel line (through C, horizontal)
  const parY = Cy;
  const parX1 = 160;
  const parX2 = 440;

  return (
    <Teach title="Sec 2: 内角和为何是180°" lines={LINES}>
      <Axes2d x={420} y={380} size={180} color="#2a2a3a" />

      {/* Triangle sides */}
      {draw > 0 && (
        <g>
          {side(Ax, Ay, Bx, By)}
          {side(Bx, By, Cx, Cy)}
          {side(Cx, Cy, Ax, Ay)}
        </g>
      )}

      {/* Angle sectors at A, B, C */}
      {sectorsIn > 0 && (
        <g>
          {wedge(Ax, Ay, 32, angleA2 - 22 * sectorsIn, angleA2, "#FF6B6B", sectorsIn)}
          {wedge(Bx, By, 32, angleB2, angleB2 + 22 * sectorsIn, "#4A90D9", sectorsIn)}
          {wedge(Cx, Cy, 32, cToA, cToA + (cToB - cToA) * sectorsIn, "#FFA500", sectorsIn)}
        </g>
      )}

      {/* Chips */}
      {chipsOut > 0 && (
        <g opacity={chipsOut}>
          <Square x={eqX - 30} y={eqY - 40} size={26} color="#FF6B6B" />
          <Label x={eqX - 30} y={eqY - 37} text="∠A" color="#fff" fontSize={12} />
          <Square x={eqX} y={eqY - 40} size={26} color="#4A90D9" />
          <Label x={eqX} y={eqY - 37} text="∠B" color="#fff" fontSize={12} />
          <Square x={eqX + 30} y={eqY - 40} size={26} color="#FFA500" />
          <Label x={eqX + 30} y={eqY - 37} text="∠C" color="#fff" fontSize={12} />
        </g>
      )}

      {/* Equation */}
      {eqIn > 0 && (
        <Label
          x={eqX}
          y={eqY}
          text="∠A+∠B+∠C = 180°"
          color="#ffffff"
          fontSize={16}
          opacity={eqIn}
        />
      )}

      {/* Parallel line through top vertex */}
      {parIn > 0 && (
        <g opacity={parIn}>
          <line x1={parX1} y1={parY} x2={parX2} y2={parY} stroke="#ffffff" strokeWidth={2} strokeDasharray="6,4" />
          {/* Parallel tick marks '//' */}
          <text x={parX1 + 4} y={parY - 6} fill="#FFD700" fontSize={12}>//</text>
          <text x={parX2 - 12} y={parY - 6} fill="#FFD700" fontSize={12}>//</text>
        </g>
      )}

      {/* Migration arrows in line 2 */}
      {migA > 0 && (
        <g opacity={migA}>
          <Arrow x1={Bx - 10} y1={By - 12} x2={Cx + 20} y2={Cy + 8} color="#4A90D9" />
          <Arrow x1={Ax + 10} y1={Ay - 12} x2={Cx - 20} y2={Cy + 8} color="#FFA500" />
          {eqSign > 0.5 && (
            <g opacity={eqSign}>
              <Label x={Cx + 32} y={Cy + 30} text="=" color="#FFD700" fontSize={16} />
              <Label x={Cx - 32} y={Cy + 30} text="=" color="#FFD700" fontSize={16} />
            </g>
          )}
        </g>
      )}

      {/* Line 3: tile three sectors along line + protractor arc */}
      {tile > 0 && (
        <g>
          {wedge(Cx - 60, parY, 40, 180, 180 + 40 * tile, "#FF6B6B", tile)}
          {wedge(Cx - 20, parY, 40, 180, 180 + 40 * tile, "#4A90D9", tile)}
          {wedge(Cx + 20, parY, 40, 180 + 20 * tile, 180 + 40 * tile, "#FFA500", tile)}
        </g>
      )}

      {/* Protractor arc sweeping */}
      {arcIn > 0 && (
        <g opacity={arcIn}>
          <path
            d={`M ${Cx - 80} ${parY} A 80 80 0 0 0 ${Cx + 80} ${parY}`}
            fill="none"
            stroke="#2E8B57"
            strokeWidth={3}
          />
          <Label x={Cx} y={parY + 28} text="180°" color="#2E8B57" fontSize={16} />
        </g>
      )}

      {/* Green check mark */}
      {checkIn > 0 && (
        <g opacity={checkIn}>
          <path
            d={`M ${Cx + 60} ${parY + 50} L ${Cx + 75} ${parY + 65} L ${Cx + 100} ${parY + 40}`}
            fill="none"
            stroke="#2E8B57"
            strokeWidth={5}
            strokeLinecap="round"
          />
        </g>
      )}

      {/* Line 4: obtuse angle morph + warning bar + text */}
      {obtuse > 0 && (
        <g>
          {/* Enlarge angle at A toward obtuse */}
          {wedge(Ax, Ay, 32 + 10 * obtuse, angleA2 - 22, angleA2 - 22 + 40 * obtuse, "#FF6B6B", 0.8)}
          {warnIn > 0 && (
            <g opacity={warnIn}>
              <rect x={480} y={300} width={220} height={26} rx={4} fill="#ff3333" opacity={0.85} />
              <Label x={590} y={317} text="超过 180°" color="#ffffff" fontSize={14} />
            </g>
          )}
          {textIn > 0 && (
            <Label
              x={590}
              y={360}
              text="最多一个直角/钝角"
              color="#ffffff"
              fontSize={14}
              opacity={textIn}
            />
          )}
        </g>
      )}
    </Teach>
  );
};

registerRoot(() => (
  <Composition
    id="Section2Scene"
    component={Section2Scene}
    width={854}
    height={480}
    fps={15}
    durationInFrames={150}
  />
));