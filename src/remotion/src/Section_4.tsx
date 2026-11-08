import React from "react";
import { Composition, registerRoot } from "remotion";
import {
  Teach,
  useTeach,
  Arrow,
  Axes2d,
  Square,
  Circle,
  Label,
} from "./skeleton";

const LINES = [
  "把三角形放进平面直角坐标系",
  "两点距离用勾股定理算出",
  "底固定，高随横坐标变化",
  "面积是横坐标的线性函数",
  "斜率与三角函数让三角形活起来",
];

const Section4Scene = () => {
  const t = useTeach(LINES.length);

  // ---- Anim 1: triangle flies in, vertices get dots & labels ----
  const [a0, a1] = t.win(0);
  const p1 = t.lerp(t.frame, [a0, a1 - 2], [0, 1]);
  // triangle base points (target positions in plane coords)
  const A = { x: -120, y: 60 };
  const B = { x: 140, y: 60 };
  const C = { x: 40, y: -110 };
  // start at center, fly out
  const cx = 0,
    cy = 0;
  const Ax = cx + (A.x - cx) * p1;
  const Ay = cy + (A.y - cy) * p1;
  const Bx = cx + (B.x - cx) * p1;
  const By = cy + (B.y - cy) * p1;
  const Cx = cx + (C.x - cx) * p1;
  const Cy = cy + (C.y - cy) * p1;

  const vdot = t.lerp(t.frame, [a1 - 10, a1 - 2], [0, 1]);
  const vlab = t.lerp(t.frame, [a1 - 6, a1 - 1], [0, 1]);

  // ---- Anim 2: right triangle dashed legs, hypotenuse, formula ----
  const [b0, b1] = t.win(1);
  const p2 = t.lerp(t.frame, [b0, b1 - 6], [0, 1]);
  const pulse = t.lerp(t.frame, [b1 - 20, b1 - 12, b1 - 4], [0.5, 1, 0.7]);
  const formulaOp = t.lerp(t.frame, [b1 - 12, b1 - 2], [0, 1]);

  // ---- Anim 3: AB pinned on axis, height tracking ----
  const [c0, c1] = t.win(2);
  const p3 = t.lerp(t.frame, [c0, c1 - 8], [0, 1]);
  // C x oscillates with progress
  const CxMove = 40 + 70 * Math.sin(p3 * Math.PI * 2);

  // ---- Anim 4: area fill + linear graph ----
  const [d0, d1] = t.win(3);
  const p4 = t.lerp(t.frame, [d0, d1 - 4], [0, 1]);
  // graph line grows
  const graphGrow = p4;

  // ---- Anim 5: slope rise/run + unit circle sines/cos ----
  const [e0, e1] = t.win(4);
  const p5 = t.lerp(t.frame, [e0, e1 - 4], [0, 1]);
  const angle = Math.PI / 3 * Math.min(1, p5 * 1.2);
  const sinV = Math.sin(angle);
  const cosV = Math.cos(angle);

  return (
    <Teach title="Sec 4: 函数坐标看三角形" lines={LINES}>
      <Axes2d x={0} y={0} size={260} color="#888888" />

      {/* reference lines light gray */}
      <Arrow x1={-200} y1={0} x2={200} y2={0} color="#CCCCCC" opacity={0.6} />
      <Arrow x1={0} y1={-180} x2={0} y2={180} color="#CCCCCC" opacity={0.6} />
      <Label x={-8} y={12} text="O" color="#666666" fontSize={14} />

      {/* triangle */}
      <polygon
        points={`${Ax},${Ay} ${Bx},${By} ${Cx},${Cy}`}
        fill="#AEEEEE"
        fillOpacity={0.55}
        stroke="#5F9EA0"
        strokeWidth={2}
      />

      {/* vertex dots */}
      <Circle x={Ax} y={Ay} r={5} color="#ffffff" opacity={vdot} />
      <Circle x={Bx} y={By} r={5} color="#ffffff" opacity={vdot} />
      <Circle x={Cx} y={Cy} r={5} color="#ffffff" opacity={vdot} />

      {/* vertex labels */}
      <Label x={Ax - 24} y={Ay - 10} text="A(x₁,y₁)" color="#222" fontSize={12} opacity={vlab} />
      <Label x={Bx + 8} y={By - 10} text="B(x₂,y₂)" color="#222" fontSize={12} opacity={vlab} />
      <Label x={Cx + 8} y={Cy - 10} text="C(x₃,y₃)" color="#222" fontSize={12} opacity={vlab} />

      {/* Anim2: right triangle legs dashed white + orange hypotenuse between A and B (offset) */}
      {p2 > 0.01 && (
        <>
          <line
            x1={Ax}
            y1={Ay}
            x2={Bx}
            y2={Ay}
            stroke="#ffffff"
            strokeWidth={2}
            strokeDasharray="6 4"
            opacity={p2}
          />
          <line
            x1={Bx}
            y1={Ay}
            x2={Bx}
            y2={By}
            stroke="#ffffff"
            strokeWidth={2}
            strokeDasharray="6 4"
            opacity={p2}
          />
          <line
            x1={Ax}
            y1={Ay}
            x2={Bx}
            y2={By}
            stroke="#FFA500"
            strokeWidth={3}
            opacity={p2}
          />
        </>
      )}
      {/* leg labels pulsing */}
      {p2 > 0.01 && (
        <>
          <Label
            x={(Ax + Bx) / 2}
            y={Ay + 16}
            text="Δx"
            color="#fff"
            fontSize={12 * pulse + 2}
            opacity={p2}
          />
          <Label
            x={Bx + 14}
            y={(Ay + By) / 2}
            text="Δy"
            color="#fff"
            fontSize={12 * pulse + 2}
            opacity={p2}
          />
          <Label
            x={Bx + 20}
            y={By - 4}
            text="AB = √(Δx²+Δy²)"
            color="#FFA500"
            fontSize={12}
            opacity={formulaOp}
          />
        </>
      )}

      {/* Anim3: pinned base highlighted green on horizontal axis */}
      {p3 > 0.01 && (
        <line
          x1={Ax}
          y1={0}
          x2={Bx}
          y2={0}
          stroke="#2E8B57"
          strokeWidth={5}
          opacity={p3}
        />
      )}
      {/* dashed guide for C horizontally */}
      {p3 > 0.01 && (
        <line
          x1={-200}
          y1={Cy}
          x2={200}
          y2={Cy}
          stroke="#999"
          strokeWidth={1}
          strokeDasharray="4 4"
          opacity={p3 * 0.7}
        />
      )}
      {/* height vertical orange from x-axis to C */}
      {p3 > 0.01 && (
        <>
          <line
            x1={CxMove}
            y1={0}
            x2={CxMove}
            y2={Cy}
            stroke="#FFA500"
            strokeWidth={3}
            opacity={p3}
          />
          <Label
            x={CxMove + 10}
            y={Cy / 2}
            text="h"
            color="#FFA500"
            fontSize={13}
            opacity={p3}
          />
        </>
      )}
      {/* sliding C dot */}
      {p3 > 0.01 && (
        <Circle x={CxMove} y={Cy} r={6} color="#2E8B57" opacity={p3} />
      )}

      {/* Anim4: translucent area fill for triangle (S = ½ b h) */}
      {p4 > 0.01 && (
        <>
          <polygon
            points={`${Ax},0 ${Bx},0 ${CxMove},${Cy}`}
            fill="#ADD8E6"
            fillOpacity={0.45 * p4}
            stroke="none"
          />
          {/* right side mini graph: S = ½ b h as yellow line */}
          {
            (() => {
              const gx0 = 160;
              const gy0 = 130;
              const gw = 120;
              const gh = 70;
              const xEnd = gx0 + gw * graphGrow;
              return (
                <g>
                  <line x1={gx0} y1={gy0} x2={gx0} y2={gy0 - gh} stroke="#666" strokeWidth={1} />
                  <line x1={gx0} y1={gy0} x2={gx0 + gw} y2={gy0} stroke="#666" strokeWidth={1} />
                  <line
                    x1={gx0}
                    y1={gy0}
                    x2={xEnd}
                    y2={gy0 - (gh * graphGrow)}
                    stroke="#FFD700"
                    strokeWidth={2.5}
                  />
                  <Circle
                    x={xEnd}
                    y={gy0 - gh * graphGrow}
                    r={4}
                    color="#FFD700"
                    opacity={graphGrow > 0 ? 1 : 0}
                  />
                  <Label
                    x={gx0 + gw / 2}
                    y={gy0 + 14}
                    text="x"
                    color="#666"
                    fontSize={10}
                  />
                  <Label
                    x={gx0 - 12}
                    y={gy0 - gh / 2}
                    text="S"
                    color="#666"
                    fontSize={10}
                  />
                  <Label
                    x={gx0 + gw + 6}
                    y={gy0 - gh - 6}
                    text="S = ½·b·h"
                    color="#FFD700"
                    fontSize={11}
                  />
                </g>
              );
            })()
          }
        </>
      )}

      {/* Anim5: slope rise/run at right side, unit circle at A */}
      {p5 > 0.01 && (
        <>
          {/* rise/run step diagram near AB (tilted side) using A->B */}
          <line
            x1={Ax}
            y1={Ay}
            x2={Bx}
            y2={Ay}
            stroke="#4a90e2"
            strokeWidth={2}
            strokeDasharray="4 3"
            opacity={p5}
          />
          <line
            x1={Bx}
            y1={Ay}
            x2={Bx}
            y2={By}
            stroke="#4a90e2"
            strokeWidth={2}
            strokeDasharray="4 3"
            opacity={p5}
          />
          <Label
            x={(Ax + Bx) / 2}
            y={Ay - 6}
            text="run"
            color="#4a90e2"
            fontSize={10}
            opacity={p5}
          />
          <Label
            x={Bx + 16}
            y={(Ay + By) / 2}
            text="rise"
            color="#4a90e2"
            fontSize={10}
            opacity={p5}
          />

          {/* unit circle near C vertex */}
          <Circle x={Cx} y={Cy} r={50} color="#888" opacity={p5 * 0.5} />
          {/* sin bar vertical (up) and cos bar horizontal (right) */}
          <line
            x1={Cx + 50 * cosV}
            y1={Cy}
            x2={Cx + 50 * cosV}
            y2={Cy - 50 * sinV}
            stroke="#e05a5a"
            strokeWidth={3}
            opacity={p5}
          />
          <line
            x1={Cx}
            y1={Cy}
            x2={Cx + 50 * cosV}
            y2={Cy}
            stroke="#2E8B57"
            strokeWidth={3}
            opacity={p5}
          />
          <line
            x1={Cx}
            y1={Cy}
            x2={Cx + 50 * cosV}
            y2={Cy - 50 * sinV}
            stroke="#FFA500"
            strokeWidth={2}
            opacity={p5}
          />
          <Label
            x={Cx + 50 * cosV + 4}
            y={Cy - 25 * sinV}
            text="sin θ"
            color="#e05a5a"
            fontSize={10}
            opacity={p5}
          />
          <Label
            x={Cx + 25 * cosV}
            y={Cy + 12}
            text="cos θ"
            color="#2E8B57"
            fontSize={10}
            opacity={p5}
          />
          <Label
            x={Cx + 14}
            y={Cy - 56}
            text="θ"
            color="#FFA500"
            fontSize={11}
            opacity={p5}
          />
        </>
      )}
    </Teach>
  );
};

registerRoot(() => (
  <Composition
    id="Section4Scene"
    component={Section4Scene}
    width={854}
    height={480}
    fps={15}
    durationInFrames={150}
  />
));