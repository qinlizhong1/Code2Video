import React from "react";
import { Composition, registerRoot } from "remotion";
import { Teach, useTeach, Arrow, Axes2d, Square, Circle, Label } from "./skeleton";

const LINES = [
  "三根木棍两两相接成三角形",
  "四边形会塌，三角形稳固",
  "三角形最直观的特征：三个角",
  "角度只描述张开程度，单位是度",
  "疑问：角的和是否随边长变化？",
];
const LINE_FRAMES = [50, 50, 50, 50, 51];

const Section1Scene = () => {
  const t = useTeach(LINE_FRAMES);

  // Line 0: three sticks forming triangle
  const [a0, a1] = t.win(0);
  const slideIn = t.lerp(t.frame, [a0, a0 + 20], [0, 1]);
  const traceGrow = t.lerp(t.frame, [a0 + 20, a1 - 2], [0, 1]);

  // Triangle vertices (equilateral, centered ~ (420, 280))
  const cx = 420, cy = 280;
  const R = 100;
  const A: [number, number] = [cx, cy - R];
  const B: [number, number] = [cx - R * Math.sqrt(3) / 2, cy + R / 2];
  const C: [number, number] = [cx + R * Math.sqrt(3) / 2, cy + R / 2];

  // Line 1: rigid left, sheared square right
  const [b0, b1] = t.win(1);
  const push = t.lerp(t.frame, [b0, b1 - 5], [0, 1]);
  const checkPop = t.lerp(t.frame, [b0 + 10, b0 + 25], [0, 1]);

  // Line 2: arcs at vertices
  const [c0, c1] = t.win(2);
  const arcGrow = t.lerp(t.frame, [c0, c0 + 20], [0, 1]);
  const pulse = 0.7 + 0.3 * Math.abs(Math.sin((t.frame - c0) * 0.25));

  // Line 3: side stretch, arcs keep shape
  const [d0, d1] = t.win(3);
  const stretch = t.lerp(t.frame, [d0, d0 + 20], [0, 1]);
  const unitFade = t.lerp(t.frame, [d0 + 10, d1 - 2], [0, 1]);

  // Line 4: question mark and jitter
  const [e0, e1] = t.win(4);
  const qGrow = t.lerp(t.frame, [e0, e0 + 15], [0, 1]);
  const jitter = Math.sin(t.frame * 0.5) * 3;
  const dashedFade = t.lerp(t.frame, [e0 + 12, e1 - 2], [0, 1]);

  // Right square (line 1) position
  const sqCx = 700, sqCy = 280;
  const sqSize = 90;
  const shear = push * 30;

  // Scale factor for line 3 stretch applied to right side vertex C
  const Cx = C[0] + stretch * 40;

  // Helper to draw a thick line as rotated square - just use Label-free approach with multiple circles along line
  const drawStick = (p1: [number, number], p2: [number, number], color: string, op: number, key: string) => {
    const n = 22;
    const els: React.ReactNode[] = [];
    for (let k = 0; k <= n; k++) {
      const f = k / n;
      const x = p1[0] + (p2[0] - p1[0]) * f;
      const y = p1[1] + (p2[1] - p1[1]) * f;
      els.push(<Circle key={`${key}-${k}`} x={x} y={y} r={6} color={color} opacity={op} />);
    }
    return els;
  };

  // For line 0 slide-in: interpolate points from left
  const lerpPt = (target: [number, number], f: number): [number, number] => [
    -50 + (target[0] + 50) * f,
    target[1],
  ];

  const pA0 = lerpPt(A, slideIn);
  const pB0 = lerpPt(B, slideIn);
  const pC0 = lerpPt(C, slideIn);

  // Arc approximation using circles along an arc path
  const drawArc = (center: [number, number], from: number, to: number, r: number, color: string, progress: number, key: string) => {
    const els: React.ReactNode[] = [];
    const steps = 20;
    const total = (to - from) * progress;
    for (let k = 0; k <= steps; k++) {
      const ang = from + (total * k) / steps;
      const x = center[0] + Math.cos(ang) * r;
      const y = center[1] + Math.sin(ang) * r;
      els.push(<Circle key={`${key}-${k}`} x={x} y={y} r={2.5} color={color} opacity={0.9} />);
    }
    return els;
  };

  // Triangle interior angle arcs (small radius)
  const arcR = 28;
  // Vertex A angle: between directions A->B and A->C
  const angAB = Math.atan2(B[1] - A[1], B[0] - A[0]);
  const angAC = Math.atan2(C[1] - A[1], C[0] - A[0]);
  // Vertex B angle: between B->A and B->C
  const angBA = Math.atan2(A[1] - B[1], A[0] - B[0]);
  const angBC = Math.atan2(C[1] - B[1], C[0] - B[0]);
  // Vertex C angle: between C->A and C->B
  const angCA = Math.atan2(A[1] - C[1], A[0] - C[0]);
  const angCB = Math.atan2(B[1] - C[1], B[0] - C[0]);

  return (
    <Teach title="Sec 1: 直觉开场：角与形" lines={LINES}>
      <Axes2d />

      {/* Line 0: sliding sticks forming triangle */}
      {slideIn > 0 && (
        <>
          {drawStick(pA0, pB0, "#8B5A2B", 1, "s0ab")}
          {drawStick(pB0, pC0, "#8B5A2B", 1, "s0bc")}
          {drawStick(pC0, pA0, "#8B5A2B", 1, "s0ca")}
          <Circle x={pA0[0]} y={pA0[1]} r={7} color="#D2691E" opacity={slideIn} />
          <Circle x={pB0[0]} y={pB0[1]} r={7} color="#D2691E" opacity={slideIn} />
          <Circle x={pC0[0]} y={pC0[1]} r={7} color="#D2691E" opacity={slideIn} />
          {/* Green boundary trace */}
          {traceGrow > 0 && (
            <>
              {drawStick(A, B, "#2E8B57", 0.7 * Math.min(1, traceGrow * 3), "g0ab")}
              {traceGrow > 0.33 && drawStick(B, C, "#2E8B57", 0.7, "g0bc")}
              {traceGrow > 0.66 && drawStick(C, A, "#2E8B57", 0.7, "g0ca")}
            </>
          )}
        </>
      )}

      {/* Line 1: rigid triangle (left) + sheared square (right) */}
      {b0 <= t.frame && (
        <>
          {/* Left triangle glows green */}
          {drawStick(A, B, "#2E8B57", 0.9, "r1ab")}
          {drawStick(B, C, "#2E8B57", 0.9, "r1bc")}
          {drawStick(C, A, "#2E8B57", 0.9, "r1ca")}
          {/* Red check mark over triangle */}
          {checkPop > 0 && (
            <Label x={cx} y={cy - 10} text="✓" color="#DC143C" fontSize={36 * checkPop} opacity={checkPop} />
          )}
          {/* Right square that shears into rhombus */}
          {/* top vertex pushed right by shear */}
          <Square x={sqCx} y={sqCy - sqSize / 2} size={sqSize} color="#8B5A2B" opacity={1} />
          {/* Overlay shear offset via transformed square using two rectangles effect - use a quad of 4 circles */}
          {push > 0 && (
            <>
              {/* Draw sheared outline in #CD853F */}
              {(() => {
                const pts: [number, number][] = [
                  [sqCx - sqSize / 2 + shear, sqCy - sqSize / 2],
                  [sqCx + sqSize / 2 + shear, sqCy - sqSize / 2],
                  [sqCx + sqSize / 2, sqCy + sqSize / 2],
                  [sqCx - sqSize / 2, sqCy + sqSize / 2],
                ];
                return pts.map((p, i) => (
                  <Circle key={`shv-${i}`} x={p[0]} y={p[1]} r={4} color="#CD853F" opacity={push} />
                ));
              })()}
              <Arrow
                x1={sqCx + sqSize / 2 + 30}
                y1={sqCy - sqSize / 2 - 30}
                x2={sqCx + sqSize / 2 + 5 + shear * 0.2}
                y2={sqCy - sqSize / 2 - 8}
                color="#FFFFFF"
                opacity={push}
              />
            </>
          )}
        </>
      )}

      {/* Line 2: arcs at three vertices */}
      {c0 <= t.frame && (
        <>
          {drawStick(A, B, "#2E8B57", 0.6, "r2ab")}
          {drawStick(B, C, "#2E8B57", 0.6, "r2bc")}
          {drawStick(C, A, "#2E8B57", 0.6, "r2ca")}
          {/* A arc (red) */}
          {drawArc(A, angAB, angAC > angAB ? angAC : angAC + Math.PI * 2, arcR, "#FF6B6B", arcGrow, "arcA")}
          {/* B arc (blue) */}
          {drawArc(B, angBC, angBA > angBC ? angBA : angBA + Math.PI * 2, arcR, "#4A90D9", arcGrow, "arcB")}
          {/* C arc (orange) */}
          {drawArc(C, angCA, angCB > angCA ? angCB : angCB + Math.PI * 2, arcR, "#FFA500", arcGrow, "arcC")}
          <Label x={A[0] + 10} y={A[1] + 40} text="∠" color="#FF6B6B" fontSize={18 * pulse} opacity={0.9} />
          <Label x={B[0] - 15} y={B[1] - 10} text="∠" color="#4A90D9" fontSize={18 * pulse} opacity={0.9} />
          <Label x={C[0] + 10} y={C[1] - 10} text="∠" color="#FFA500" fontSize={18 * pulse} opacity={0.9} />
        </>
      )}

      {/* Line 3: side stretch, arcs unchanged, unit label */}
      {d0 <= t.frame && (
        <>
          {drawStick(A, B, "#2E8B57", 0.6, "r3ab")}
          {drawStick(B, [Cx, C[1]], "#2E8B57", 0.6, "r3bc")}
          {drawStick([Cx, C[1]], A, "#2E8B57", 0.6, "r3ca")}
          {drawArc(A, angAB, angAC > angAB ? angAC : angAC + Math.PI * 2, arcR, "#FF6B6B", 1, "arcA3")}
          {drawArc(B, angBC, angBA > angBC ? angBA : angBA + Math.PI * 2, arcR, "#4A90D9", 1, "arcB3")}
          {unitFade > 0 && (
            <>
              <Circle x={700} y={400} r={20} color="#FFFFFF" opacity={unitFade * 0.5} />
              <Label x={700} y={400} text="°" color="#FFFFFF" fontSize={26} opacity={unitFade} />
              <Label x={700} y={430} text="单位：°" color="#FFFFFF" fontSize={14} opacity={unitFade} />
            </>
          )}
        </>
      )}

      {/* Line 4: question mark + dashed outline */}
      {e0 <= t.frame && (
        <>
          {drawStick(A, B, "#2E8B57", 0.6, "r4ab")}
          {drawStick(B, C, "#2E8B57", 0.6, "r4bc")}
          {drawStick(C, A, "#2E8B57", 0.6, "r4ca")}
          {/* wiggle sides using jitter offset on circles */}
          {[0, 1, 2].map((i) => (
            <Circle key={`wv-${i}`} x={cx + jitter * (i - 1)} y={cy + jitter * (i - 1)} r={6} color="#8B5A2B" opacity={0.7} />
          ))}
          <Label
            x={cx}
            y={cy - 130}
            text="?"
            color="#FFFFFF"
            fontSize={50 * qGrow}
            opacity={qGrow}
          />
          {dashedFade > 0 && (
            <Label
              x={cx}
              y={cy + 140}
              text="∠A+∠B+∠C = ?"
              color="#FFD700"
              fontSize={18}
              opacity={dashedFade}
            />
          )}
        </>
      )}
    </Teach>
  );
};

registerRoot(() => (
  <Composition
    id="Section1Scene"
    component={Section1Scene}
    width={854}
    height={480}
    fps={15}
    durationInFrames={251}
  />
));