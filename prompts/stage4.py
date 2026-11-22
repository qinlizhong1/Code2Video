# MLLM feedback


def get_prompt4_layout_feedback(section, position_table):
    return f"""
1. ANALYSIS REQUIREMENTS:
- Analyze this Manim educational video ONLY for layout and spatial positioning issues.
- Use the provided reference image for precise spatial analysis.
- Focus on eliminating overlaps, obstructions, and optimizing grid space utilization.

2. Content Context:
- Title: {section.title}
- Lecture Lines: {'; '.join(section.lecture_lines)}
- Current Grid Occupancy: {position_table}

3. Visual Anchor System (6*6 grid, right side only):
```
lecture |  A1  A2  A3  A4  A5  A6
        |  B1  B2  B3  B4  B5  B6
        |  C1  C2  C3  C4  C5  C6
        |  D1  D2  D3  D4  D5  D6
        |  E1  E2  E3  E4  E5  E6
        |  F1  F2  F3  F4  F5  F6
```
- Point positioning (point, one-word label): self.place_at_grid(obj, 'B2', scale_factor=0.8)
- Area positioning (over-two-words label, fomula, group): self.place_in_area(obj, 'A1', 'C3', scale_factor=0.7)

4. LAYOUT ASSESSMENT (Check ALL):
- Obstruction: Animations blocking left-side lecture notes [ATTENTION]
- Overlap: Animation elements (formulas, labels, shapes) overlapping
- Off-screen: Elements cut off or outside visible area [ESPECIALLY for LONG LABEL]
- Grid violations: Poor grid space utilization
- Check if there are any elements that should fade out but do not

5. MANDATORY CONSTRAINTS:
- Color: Provide hexadecimal color codes for unclear colors.
- Font/Scale: Adjust font sizes and asset scales for grid positions.
- Consistency: Do not apply any animation to the lecture lines except for color changes; The lecture lines and title's size and position must remain unchanged.
- Asset: Only adjust Existing PNG assets' size and position.
- Proximity: Ensure labels stay within 1 grid unit of their objects.

6. IMPORTANT: Output MUST follow this exact JSON structure:
{{
    "layout": {{
        "has_issues": true,
        "improvements": [
            {{
                "problem": "Specific issue description (concise)",
                "solution": "Line X: self.place_at_grid() or self.place_in_area()",
                "line_number": X,
                "object_affected": "obj_name"
            }},
            ...
        ]
    }}
}}

7. SOLUTION REQUIREMENTS:
- Provide specific grid coordinates in solutions
- List up to 3 layout problems that most affect the visual experience!
- Do not give the video timestamp
- Give concise problem descriptions but detailed, actionable solutions
- Subsequent solution positions should not overlap with previous solution positions
"""


def get_feedback_list_prefix(feedback_improvements):
    """
    Please specifically focus on:
    - Making sure animations correspond correctly to lecture content
    - Improving animation clarity and readability
    - Fixing any positioning or alignment issues
    - Ensuring proper visual hierarchy and focus
    """
    # -----------------------------------------------------------------------------
    return f"""       
MLLM FEEDBACK IMPROVEMENTS: Based on video analysis, please address these issues:
{chr(10).join([f"- {improvement}" for improvement in feedback_improvements])}
"""


_ENGINE_PERSONA = {
    "manim": "You are a Manim v0.19.0 educational animation expert.",
    "blender": "You are an expert Blender 5.x teaching animator (Python).",
    "remotion": "You are an expert Remotion teaching animator (React + TypeScript).",
}

_LAYOUT_DISCIPLINE = """- **排版纪律(必须遵守)**:
  1. 文字标签不得压在任何图形(方框/圆/箭头)的边框或填充区上——放所属对象旁 ≤1 格,或完整居中于所属图形内并四周留边;
  2. 箭头两端锚在所连形状的边缘,不指向中心、不穿入形状内部;箭头上的动作文字放箭头中点旁;
  3. 后续行不再复用的元素必须在自己行的窗口内退场{exit_hint},防止逐行堆积;
  4. 任意时刻可见动画元素(坐标轴除外)不超过 6 个,超员先让旧元素退场。"""

_EXIT_HINT = {
    "manim": "(manim 用 FadeOut)",
    "blender": "(blender 用 ctx.animate_scale 缩到 0.01)",
    "remotion": "(remotion 用 t.lerp 把 opacity 收到 0)",
}


def get_feedback_improve_code(feedback, code, engine="manim"):
    persona = _ENGINE_PERSONA.get(engine, _ENGINE_PERSONA["manim"])
    discipline = _LAYOUT_DISCIPLINE.format(exit_hint=_EXIT_HINT.get(engine, ""))
    if engine == "remotion":
        engine_contract = """- **引擎契约(remotion)**: 输出仍是完整 .tsx;保留 `import ... from "./skeleton"`(禁止内联骨架源码、
  禁止引入其它 Remotion 底层 API);保留 Composition 的 id/width/height/fps/durationInFrames 与
  registerRoot 不变;保留 `LINE_FRAMES` 常量,动画值仍由 `t.lerp/t.win/t.grid` 推导;
  保留 `// === Animation for Lecture Line N ===` 分块注释(块数与讲稿行数一致)。"""
        time_line = "每行的动画必须留在自己的时间窗内(由 LINE_FRAMES/t.win 推导),总时长与 Composition durationInFrames 保持一致。"
        fence = "tsx"
        lang_line = "- Output only the updated full TypeScript code. No explanation."
    elif engine == "blender":
        engine_contract = """- **引擎契约(blender)**: 只调用骨架原语(setup_teaching_scene/ctx.*),不得 import bpy 之外的
  Blender API、不得修改渲染设置;保留骨架源码与 `LINE_FRAMES`/`FRAME_END` 常量原样,时间仍由
  常量表达式推导;保留 `# === Animation for Lecture Line N ===` 分块(块数与讲稿行数一致)与
  每块首句 ctx.highlight_line。"""
        time_line = "每行的动画必须留在自己的时间窗内(由 LINE_FRAMES 推导),总时长精确等于 FRAME_END。"
        fence = "python"
        lang_line = "- Output only the updated full Python code. No explanation."
    else:
        engine_contract = """- **常量契约**: 保留代码顶部的 `LINE_FRAMES = [...]`、`FRAME_END` 常量原样不变,且所有
  时间/等待仍由这些常量表达式推导(如 `sum(LINE_FRAMES[:i]) / FPS`),不得改为字面量。
- **标记块结构**: 保留每个 `# === Animation for Lecture Line N ===` 注释分块,每行讲稿恰好一个块,
  块数与讲稿行数一致;反馈指向第 N 行时,只重写对应块。"""
        time_line = "每行的动画必须留在自己的时间窗内(由 LINE_FRAMES 推导),总时长精确等于 FRAME_END。"
        fence = "python"
        lang_line = "- Output only the updated full Python code. No explanation."
    return f"""
{persona}

MUST KEEP (MANDATORY, 违反则改写作废):
- Based on the following feedback, improve the current code.
- Use light colors in the animations or labels!
- Do not apply any animation to the lecture lines except for color changes; their size and position must remain unchanged.
{engine_contract}
- **时间窗**: {time_line}
{discipline}
{lang_line}

Feedback:
{feedback}

---

Current Code:
```{fence}
{code}
```
"""
