import os


def get_prompt3_code(regenerate_note, section, base_class, clean_mode=True,
                     line_frames=None, frame_end=150, narration_lines=None):
    clean_rule = """8. PURE MODE (纯净模式): the title and lecture lines are NOT rendered on screen
   (the base class handles this - do NOT call self.add() on self.title or self.lecture).
   The 6x6 grid (A1-F6) is centered on the full canvas; place animations using the grid as usual.
""" if clean_mode else ""
    if line_frames:
        acc = 0
        rows = []
        for i, f in enumerate(line_frames):
            rows.append(f"第 {i + 1} 行:{acc / 15:.1f}-{(acc + f) / 15:.1f}s(帧 {acc}-{acc + f})")
            acc += f
        budget = "\n".join(rows)
        timing_rule = f"""- Timing Budget(时间预算,由该节配音真实时长换算,必须遵守):
{budget}
  Each lecture line's animations MUST stay inside its own time window (use run_time and
  self.wait to fill); the scene's total length is {frame_end / 15:.1f} seconds ({frame_end} frames).
  Track cumulative time in comments; after the LAST line's animations, end with a final
  self.wait(<remaining seconds>) so the scene duration EQUALS the total exactly — never end early.
  The FIRST line's animation must start at 0.0s (no leading wait).
  CONSTANT CONTRACT(常量契约,逐字照抄到代码顶部): `LINE_FRAMES = {line_frames}` and
  `FRAME_END = {frame_end}` and `FPS = 15`. Derive every window time from these constants
  by expression, e.g. line i starts at `sum(LINE_FRAMES[:i]) / FPS` — NEVER hardcode the
  numbers as literals elsewhere.
""" if line_frames else ""
    else:
        timing_rule = ""
    narr_block = ""
    if narration_lines:
        narr_rows = "\n".join(f"  第{i + 1}行(讲稿全句,权威): {l}" for i, l in enumerate(narration_lines))
        narr_block = f"""
1.5 NARRATION LINES(讲稿全句,权威——每句所说的全部技术动作都必须有对应画面,缺失动作=不匹配):
{narr_rows}
  画面优先依据讲稿全句设计;Lecture Lines(要点)与 Animation Description 仅作布局参考。
  块注释须携带全句:`# === Animation for Lecture Line N: <该行讲稿全句> ===`
"""
    return f"""
You are an expert Manim animator using Manim Community Edition v0.19.0.
Please generate a high-quality Manim class based on the following teaching script.
{regenerate_note}

1. Basic Requirements:
- Use the provided TeachingScene base class without modification.
- Each lecture line must have a matching color with its corresponding animation elements.
- Apply ONLY color changes to lecture lines - no scaling, translation, or Transform animations.
{timing_rule}
{narr_block}
2. Visual Anchor System (MANDATORY):
- Use 6x6 grid system (A1-F6) for precise positioning.
- Pay attention to the positioning of elements to avoid occlusions (e.g., labels and formulas).
- All labels must be positioned within 1 grid unit of their corresponding objects
- Grid layout (right side only):
```
lecture |  A1  A2  A3  A4  A5  A6
        |  B1  B2  B3  B4  B5  B6
        |  C1  C2  C3  C4  C5  C6
        |  D1  D2  D3  D4  D5  D6
        |  E1  E2  E3  E4  E5  E6
        |  F1  F2  F3  F4  F5  F6
```

3. POSITIONING METHODS:
- Point example: self.place_at_grid(obj, 'B2', scale_factor=0.8)
- Area example: self.place_in_area(obj, 'A1', 'C3', scale_factor=0.7)
- NEVER use .to_edge(), .move_to(), or manual positioning!
- Camera (optional, follow the narration focus): self.camera_focus(target, zoom=1.4, run_time=1.0)
  moves/zooms the camera onto a target (mobject or grid position like 'C3');
  self.camera_reset(run_time=1.0) returns to the full view. Use sparingly, at most once per lecture line.

3.5 LAYOUT DISCIPLINE (排版纪律,每次生成都必须遵守):
- 预布局表: 写任何动画代码之前,先在 construct() 顶部用注释给出全节元素规划表,每行格式
  `# | 元素 | 网格位 | 出现行 | 退出行 |`;先全局规划再写码——任意两个元素的占用区不得重叠。
- 标签归属: 文字标签不得压在任何图形(方框/圆/箭头)的边框或填充区上;放所属对象旁 ≤1 格,
  或完整居中于所属图形内部并四周留边(半个字压线也算错误)。依附定位例外:标签/箭头可用所属
  对象的相对坐标(如 box.get_edge_center(RIGHT) + RIGHT*0.3、arrow.get_center() + UP*0.3)。
- 元素生命周期: 每行讲稿窗口结束后,该行引入且后续不再复用的元素必须 FadeOut(坐标轴/贯穿
  全节的结构除外),防止元素逐行堆积。
- 箭头锚点: 箭头两端锚在所连形状的边缘(如 shape.get_edge_center(RIGHT),或形状坐标 ± 半宽/半高),
  不得悬空、不得穿过形状内部;箭头上的动作文字放箭头中点旁。
- 密度上限: 任意时刻可见动画元素(坐标轴除外)不超过 6 个,超员先 FadeOut 旧元素再放新元素。

3.6 CS SEMANTIC COMPONENTS(教学语义组件,优先使用——节点/数据包/层级/数组不要手拼):
- self.node_box(label, color, w, h) → 带标签圆角节点(Client/Server/Queue/CPU/Broker…通用)
- self.packet(text, color) → 数据包/消息芯片
- self.send_packet(pkt, src, dst, color, run_time) → 网络交互原语:画箭头并驱动数据包从 src 飞到 dst
  (src/dst 接受节点/网格串如 'B2'/坐标;一次请求-响应=两次调用,方向不可颠倒)
- self.level_stack(labels, colors, width) → 层级结构(L1/L2/L3/DRAM、协议栈、金字塔),自上而下逐层加宽
- self.array_bars(values, labels, width) → 数组柱(排序/查找/比较),高度按值、底部对齐;交换两元素=
  两次 .animate.move_to 对方位置。树/队列等结构用 node_box+Arrow 组合,不要手写坐标。

4. TEACHING CONTENT:
- Title: {section.title}
- Lecture Lines: {section.lecture_lines}
- Animation Description: {'; '.join(section.animations)}

5. STRUCTURE FOR CODE:
Use the following comment format to indicate which block corresponds to which line
(N 后携带该行讲稿全句,便于人工与 Critic 对照):
```python
# === Animation for Lecture Line 1: <第1行讲稿全句> ===

6. EXAMPLE STRUCTURE:
```python
from manim import *

{base_class}

class {section.id.title().replace('_', '')}Scene(TeachingScene):
    def construct(self):
        self.setup_layout("{section.title}", {section.lecture_lines})
        
        # rest of animation code
        # === Animation for Lecture Line 1 ===
        ...

        # === Animation for Lecture Line 2 ===
        ...
```

7. MANDATORY CONSTRAINTS:
- Colors: Use light, distinguishable hexadecimal colors.
- LANGUAGE & FONT: All on-screen text must be in Simplified Chinese (technical terms may stay in English), and EVERY Text(...) call MUST include font="PingFang SC" so Chinese glyphs render correctly. Use MathTex for mathematical formulas as usual.
- Scaling: Maintain appropriate font sizes and object scales for readability.
- Consistency: Do not apply any animation to the lecture lines except for color changes; The lecture lines and title's size and position must remain unchanged.
- Assets: If provided, MUST use the elements in the Animation Description formatted as [Asset: XXX/XXX.png] (abstract path).
- Simplicity: Avoid 3D functions, complex panels, or external dependencies except for filenames in Animation Description.
{clean_rule}"""


def get_regenerate_note(attempt, MAX_REGENERATE_TRIES):
    return f"""    
**IMPORTANT NOTE:** This is attempt {attempt}/{MAX_REGENERATE_TRIES} to generate working code.
The previous attempts failed to run correctly. Please:
1. Use only basic, well-tested Manim functions
2. Avoid complex animations that might cause errors
3. Use simple, reliable Manim patterns
"""
