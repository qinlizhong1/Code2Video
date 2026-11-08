import React from "react";
import { Composition, registerRoot } from "remotion";
import { Teach, useTeach, Arrow, Axes2d, Square, Circle, Label } from "./skeleton";

const LINES = [
  "走到这里，我们已经从三角形的内角",
  "这三件武器合在一起，就构成了一把",
  "比如测量远处山峰的高度时，我们只",
  "再利用正切函数（Tangent）",
  "在工程与计算机图形学中，三角形更",
  "而正弦定理（Law of Sin",
  "展望一下，当你学会用向量（Vec",
  "那时，余弦定理其实就是向量点积（",
  "所以三角形不只是初中课本里的一个",
  "希望你能带着这份眼光，继续在更广",
];

const Section5Scene = () => {
  const t = useTeach(LINES.length);

  // --- window helpers ---
  const w0 = t.win(0);
  const w1 = t.win(1);
  const w2 = t.win(2);
  const w3 = t.win(3);
  const w4 = t.win(4);
  const w5 = t.win(5);
  const w6 = t.win(6);
  const w7 = t.win(7);
  const w8 = t.win(8);
  const w9 = t.win(9);

  const p = (i: number) => {
    const [a, b] = t.win(i);
    return t.lerp(t.frame, [a, b], [0, 1]);
  };

  const [gx, gy] = t.grid(1, 1); // center-ish in animation area (~420, ~180 approx? grid returns coords)

  // Step 1: triangle with angles (top-left area)
  const s1 = p(0);
  const triA = { x: 150, y: 110 };
  const triB = { x: 60, y: 210 };
  const triC = { x: 240, y: 210 };

  // Step 2: three icons from right
  const s2 = p(1);
  const iconBaseX = 620;
  const iconSlide = t.lerp(t.frame, [w1[0], w1[0] + 10], [80, 0]);
  const icon1 = t.lerp(t.frame, [w1[0], w1[0] + 8], [0, 1]);
  const icon2 = t.lerp(t.frame, [w1[0] + 6, w1[0] + 14], [0, 1]);
  const icon3 = t.lerp(t.frame, [w1[0] + 12, w1[0] + 20], [0, 1]);

  // Step 3: merge into ruler
  const s3 = p(2);
  const mergeX = t.lerp(t.frame, w2, [620, 380]);
  const mergeY = t.lerp(t.frame, w2, [140, 180]);
  const rulerOpacity = t.lerp(t.frame, [w2[0] + 4, w2[1] - 2], [0, 1]);

  // Step 4: mountain scene
  const s4 = p(3);
  const mountainX = 620;
  const mountainY = 200;
  const peak = { x: 640, y: 100 };
  const ptA = { x: 500, y: 240 };
  const ptB = { x: 760, y: 240 };
  const sceneOpacity = t.lerp(t.frame, [w3[0], w3[0] + 6], [0, 1]);
  const sightLines = t.lerp(t.frame, [w3[0] + 4, w3[0] + 14], [0, 1]);

  // Step 5: tangent formula box
  const s5 = p(4);
  const boxOpacity = t.lerp(t.frame, [w4[0], w4[0] + 8], [0, 1]);
  const boxScale = t.lerp(t.frame, [w4[0], w4[0] + 8], [0.8, 1]);

  // Step 6: mesh unfolds
  const s6 = p(5);
  const meshOpacity = t.lerp(t.frame, [w5[0], w5[1]], [1, 0.3]);

  // Step 7: two formula cards
  const s7 = p(6);
  const cardLeftOpacity = t.lerp(t.frame, [w6[0], w6[0] + 8], [0, 1]);
  const cardRightOpacity = t.lerp(t.frame, [w6[0] + 4, w6[0] + 12], [0, 1]);

  // Step 8: cards connect to triangle
  const s8 = p(7);
  const connOpacity = t.lerp(t.frame, [w7[0], w7[0] + 10], [0, 1]);
  const pulseGold = 0.5 + 0.5 * Math.sin(t.frame * 0.4);

  // Step 9: vectors
  const s9 = p(8);
  const vecOpacity = t.lerp(t.frame, [w8[0], w8[0] + 8], [0, 1]);

  // Step 10: dot product card
  const s10 = p(9);
  const dotOpacity = t.lerp(t.frame, [w9[0], w9[0] + 8], [0, 1]);
  const highlightGreen = t.lerp(t.frame, [w9[0] + 4, w9[0] + 12], [0, 1]);

  // Fade out at end
  const endFade = t.lerp(t.frame, [w9[1] - 8, w9[1]], [1, 0.15]);

  return (
    <Teach title="应用总结与展望" lines={LINES}>
      <Axes2d x={0} y={0} size={0.001} color="#00000000" />

      {/* Step 1: Triangle with angle arcs */}
      {s1 > 0 && (
        <g opacity={t.lerp(t.frame, [w0[0], w0[0] + 6], [0, 1]) * endFade}>
          <polygon
            points={`${triA.x},${triA.y} ${triB.x},${triB.y} ${triC.x},${triC.y}`}
            fill="#FFD700"
            fillOpacity={0.25}
            stroke="#FFD700"
            strokeWidth={2}
          />
          {/* angle arcs */}
          <path
            d={`M ${triA.x - 15} ${triA.y + 12} Q ${triA.x} ${triA.y + 5} ${triA.x + 12} ${triA.y + 15}`}
            stroke="#FF8C00"
            strokeWidth={2}
            fill="none"
            opacity={t.lerp(t.frame, [w0[0] + 3, w0[0] + 8], [0, 1])}
          />
          <path
            d={`M ${triB.x + 15} ${triB.y - 12} Q ${triB.x + 8} ${triB.y - 5} ${triB.x + 8} ${triB.y - 16}`}
            stroke="#FF8C00"
            strokeWidth={2}
            fill="none"
            opacity={t.lerp(t.frame, [w0[0] + 6, w0[0] + 10], [0, 1])}
          />
          <path
            d={`M ${triC.x - 14} ${triC.y - 14} Q ${triC.x - 8} ${triC.y - 8} ${triC.x - 16} ${triC.y - 8}`}
            stroke="#FF8C00"
            strokeWidth={2}
            fill="none"
            opacity={t.lerp(t.frame, [w0[0] + 9, w0[1]], [0, 1])}
          />
          <Label x={triA.x} y={triA.y - 15} text="α" color="#FF8C00" fontSize={16} />
          <Label x={triB.x - 10} y={triB.y + 20} text="β" color="#FF8C00" fontSize={16} />
          <Label x={triC.x + 15} y={triC.y + 20} text="γ" color="#FF8C00" fontSize={16} />
          <Label x={triA.x + 40} y={triA.y + 120} text="α+β+γ=180°" color="#FFD700" fontSize={14} />
        </g>
      )}

      {/* Step 2: three icons slide in from right (dim as later steps take over) */}
      {s2 > 0 && s3 < 0.3 && (
        <g opacity={t.lerp(t.frame, [w1[0], w1[0] + 6], [0, 1]) * (1 - s3)}>
          {/* green congruent pair */}
          <g opacity={icon1} transform={`translate(${iconBaseX + iconSlide}, 110)`}>
            <polygon points="0,0 20,0 10,18" fill="#2ECC71" />
            <polygon points="24,0 44,0 34,18" fill="#2ECC71" opacity={0.7} />
            <Label x={22} y={30} text="全等" color="#2ECC71" fontSize={11} />
          </g>
          {/* blue similar pair */}
          <g opacity={icon2} transform={`translate(${iconBaseX + iconSlide}, 160)`}>
            <polygon points="0,0 20,0 10,18" fill="#3498DB" />
            <polygon points="30,0 54,0 42,26" fill="#3498DB" opacity={0.7} />
            <Label x={27} y={34} text="相似" color="#3498DB" fontSize={11} />
          </g>
          {/* purple right triangle with sin/cos */}
          <g opacity={icon3} transform={`translate(${iconBaseX + iconSlide}, 210)`}>
            <polygon points="0,0 20,0 0,18" fill="#9B59B6" />
            <Label x={24} y={12} text="sin/cos" color="#9B59B6" fontSize={11} />
          </g>
        </g>
      )}

      {/* Step 3: merged ruler */}
      {s3 > 0.2 && (
        <g opacity={rulerOpacity * endFade} transform={`translate(${mergeX - 200}, ${mergeY - 10})`}>
          <rect x={0} y={0} width={220} height={20} rx={4} fill="#FFD700" opacity={0.85} />
          {[...Array(11)].map((_, i) => (
            <line
              key={i}
              x1={10 + i * 20}
              y1={i % 5 === 0 ? 2 : 8}
              x2={10 + i * 20}
              y2={20}
              stroke="#8B6914"
              strokeWidth={1.5}
            />
          ))}
          {/* sparkle */}
          <circle cx={110} cy={10} r={3 + 2 * Math.abs(Math.sin(t.frame * 0.5))} fill="#FFFDE0" />
          <Label x={110} y={36} text="几何标尺" color="#FFD700" fontSize={14} />
        </g>
      )}

      {/* Step 4: mountain scene */}
      {s4 > 0 && (
        <g opacity={sceneOpacity * (1 - s10)}>
          <polygon
            points={`${mountainX - 80},${mountainY} ${peak.x},${peak.y} ${mountainX + 80},${mountainY}`}
            fill="#7F8C8D"
            opacity={0.6}
          />
          <Circle x={ptA.x} y={ptA.y} r={5} color="#E74C3C" />
          <Circle x={ptB.x} y={ptB.y} r={5} color="#E74C3C" />
          <Label x={ptA.x} y={ptA.y + 16} text="A" color="#E74C3C" fontSize={12} />
          <Label x={ptB.x} y={ptB.y + 16} text="B" color="#E74C3C" fontSize={12} />
          <line
            x1={ptA.x}
            y1={ptA.y}
            x2={peak.x}
            y2={peak.y}
            stroke="#E74C3C"
            strokeWidth={1}
            strokeDasharray="4 3"
            opacity={sightLines}
          />
          <line
            x1={ptB.x}
            y1={ptB.y}
            x2={peak.x}
            y2={peak.y}
            stroke="#E74C3C"
            strokeWidth={1}
            strokeDasharray="4 3"
            opacity={sightLines}
          />
          <path
            d={`M ${ptA.x + 18} ${ptA.y - 2} Q ${ptA.x + 10} ${ptA.y - 8} ${ptA.x + 4} ${ptA.y - 14}`}
            stroke="#E74C3C"
            fill="none"
            strokeWidth={1.5}
            opacity={sightLines}
          />
          <path
            d={`M ${ptB.x - 18} ${ptB.y - 2} Q ${ptB.x - 10} ${ptB.y - 8} ${ptB.x - 4} ${ptB.y - 14}`}
            stroke="#E74C3C"
            fill="none"
            strokeWidth={1.5}
            opacity={sightLines}
          />
        </g>
      )}

      {/* Step 5: tangent formula box */}
      {s5 > 0 && (
        <g opacity={boxOpacity * (1 - s7)} transform={`translate(300, 250) scale(${boxScale})`}>
          <rect x={0} y={0} width={200} height={40} rx={6} fill="#2C3E50" />
          <Label x={100} y={26} text="tanθ = 高 / 距" color="#FFFFFF" fontSize={16} />
        </g>
      )}

      {/* Step 6: mesh fading */}
      {s6 > 0 && (
        <g opacity={meshOpacity}>
          {[...Array(5)].map((_, r) =>
            [...Array(6)].map((_, c) => (
              <polygon
                key={`${r}-${c}`}
                points={`${350 + c * 22},${100 + r * 20} ${372 + c * 22},${100 + r * 20} ${361 + c * 22},${118 + r * 20}`}
                fill="#1ABC9C"
                opacity={0.2 + 0.15 * ((r + c) % 3)}
                stroke="#16A085"
                strokeWidth={0.5}
              />
            ))
          )}
          <Label x={420} y={220} text="3D 建模" color="#1ABC9C" fontSize={13} />
        </g>
      )}

      {/* Step 7: two formula cards */}
      {s7 > 0 && (
        <g opacity={1 - s10}>
          <g opacity={cardLeftOpacity} transform="translate(100, 130)">
            <rect x={0} y={0} width={200} height={50} rx={6} fill="#3498DB" />
            <Label x={100} y={20} text="正弦定理" color="#FFFFFF" fontSize={13} />
            <Label x={100} y={38} text="a/sinA = b/sinB = c/sinC" color="#FFFFFF" fontSize={11} />
          </g>
          <g opacity={cardRightOpacity} transform="translate(100, 200)">
            <rect x={0} y={0} width={200} height={50} rx={6} fill="#E67E22" />
            <Label x={100} y={20} text="余弦定理" color="#FFFFFF" fontSize={13} />
            <Label x={100} y={38} text="c² = a² + b² − 2ab·cosC" color="#FFFFFF" fontSize={10} />
          </g>
        </g>
      )}

      {/* Step 8: connect cards to triangle */}
      {s8 > 0 && (
        <g opacity={connOpacity * (1 - s10)}>
          <polygon
            points="420,150 370,220 470,220"
            fill="#FFD700"
            fillOpacity={0.3 + 0.2 * pulseGold}
            stroke="#FFD700"
            strokeWidth={2}
          />
          <Arrow x1={300} y1={155} x2={395} y2={175} color="#3498DB" opacity={connOpacity} />
          <Arrow x1={300} y1={225} x2={395} y2={205} color="#E67E22" opacity={connOpacity} />
        </g>
      )}

      {/* Step 9: vectors */}
      {s9 > 0 && (
        <g opacity={vecOpacity * (1 - s10)}>
          <Arrow x1={200} y1={260} x2={320} y2={260} color="#E74C3C" />
          <Arrow x1={320} y1={260} x2={380} y2={180} color="#E74C3C" />
          <Arrow x1={200} y1={260} x2={380} y2={180} color="#C0392B" />
          <Label x={260} y={278} text="→a" color="#E74C3C" fontSize={13} />
          <Label x={370} y={220} text="→b" color="#E74C3C" fontSize={13} />
          <Label x={275} y={205} text="→a−→b" color="#C0392B" fontSize={12} />
        </g>
      )}

      {/* Step 10: dot product card */}
      {s10 > 0 && (
        <g opacity={dotOpacity * endFade}>
          <g transform="translate(280, 130)">
            <rect x={0} y={0} width={280} height={70} rx={8} fill="#2C3E50" />
            <Label x={140} y={22} text="余弦定理" color="#FFD700" fontSize={14} />
            <Label x={140} y={44} text="c² = a² + b² − 2ab·cosC" color="#FFFFFF" fontSize={12} />
            <Label x={140} y={62} text="= a·b （点积）" color="#2ECC71" fontSize={12} />
          </g>
          {highlightGreen > 0 && (
            <rect
              x={300}
              y={175}
              width={200}
              height={22}
              rx={4}
              fill="none"
              stroke="#2ECC71"
              strokeWidth={2}
              opacity={highlightGreen}
            />
          )}
          <Arrow x1={480} y1={160} x2={560} y2={200} color="#2ECC71" opacity={highlightGreen} />
          <Label x={580} y={215} text="a, b 两边" color="#2ECC71" fontSize={12} />
        </g>
      )}
    </Teach>
  );
};

registerRoot(() => (
  <Composition
    id="Section5Scene"
    component={Section5Scene}
    width={854}
    height={480}
    fps={15}
    durationInFrames={150}
  />
));