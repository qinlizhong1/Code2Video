PRIMITIVES_DOC = """可用原语(只允许调用这些,禁止裸写 bpy API):
ctx = setup_teaching_scene(title, lines)   # 建场:正交正面相机/灯光/左侧讲义栏,返回 ctx
ctx.grid(col, row) -> (x, 0, z)            # 右侧动画区网格坐标(col/row 为 0 起整数)
ctx.axes_2d(size=4.5)                      # 平面坐标轴(原点在 grid(0,0))
ctx.arrow(p_from, p_to, color=(r,g,b), radius=0.05)   # 箭头向量;点为 (x,y,z) 三元组,y 恒 0
ctx.sphere(pos, color=(r,g,b), radius=0.55)
ctx.cube(pos, color=(r,g,b), size=1.1)
ctx.label(text, pos, size=0.32)            # 普通文本标签
ctx.highlight_line(i, frame)               # 讲义第 i 行(0 起)在该帧变高亮,其余恢复白色
ctx.animate_move(obj, to, f0, f1)          # 位置关键帧(f0 用当前位姿为起点)
ctx.animate_scale(obj, f0, f1, s0=0.01, s1=1.0)
ctx.camera_move((x, z), f0, f1, zoom=None) # 镜头移动/变焦(用了它自适应取景即失效)
ctx.finish(OUT, frame_end=150)             # 设 480p15/EEVEE/MP4 并渲染,必须最后调用
"""


def get_prompt3_code_blender(regenerate_note, section, base_src: str, out_path: str,
                               line_frames: list = None, frame_end: int = 150,
                               clean_mode: bool = True, narration_lines=None) -> str:
    clean_rule = """8. 纯净模式:骨架不渲染左侧讲义栏(PANEL_ON=False),ctx.highlight_line 自动无操作但仍须每块照写(时间锚纪律);动画网格已居中全屏,网格坐标只取 col 0-4 / row 0-3(更大值会出画)。
""" if clean_mode else ""
    if line_frames:
        acc = 0
        rows = []
        for i, f in enumerate(line_frames):
            rows.append(f"第 {i + 1} 行:第 {acc}-{acc + f} 帧")
            acc += f
        budget = "\n".join(rows)
        timing_rule = f"""4. 时间预算(由该节配音真实时长换算,必须遵守):
{budget}
   每行动画严格落在自己的帧区间内。常量契约(逐字照抄到脚本顶部, OUT 定义之前):
   `LINE_FRAMES = {line_frames}` 与 `FRAME_END = {frame_end}`;各动画块的起止帧用累加变量
   从 LINE_FRAMES 推导(如 acc += LINE_FRAMES[i] 后使用 acc),禁止在别处硬编码帧数字面量;
   最后调用 ctx.finish(OUT, frame_end=FRAME_END)。"""
    else:
        timing_rule = """4. 时间预算:总长 frame_end=150 帧(10 秒 @15fps),按讲稿行数均分时间窗,块内动画落在自己的窗口里,首块从 frame 10 开始。"""
    narr_block = ""
    if narration_lines:
        narr_rows = "\n".join(f"  第{i + 1}行(讲稿全句,权威): {l}" for i, l in enumerate(narration_lines))
        narr_block = f"""
## 讲稿全句(权威——每句的全部技术动作都必须有对应画面,缺失动作=不匹配)
{narr_rows}
   画面优先依据讲稿全句设计;Lecture Lines(要点)与 Animation Description 仅作布局参考。
   块注释须携带全句:`# === Animation for Lecture Line N: <该行讲稿全句> ===`
"""
    return f"""You are an expert Blender 5.x teaching animator.
Generate a COMPLETE, runnable Blender Python script for one teaching section.
{regenerate_note}

## 骨架源码(已验证可用,你的脚本必须原样包含它,不得修改):
```python
{base_src}
```

## {PRIMITIVES_DOC}
{narr_block}
## 排版纪律(每次生成都必须遵守)
1. 预布局表:写任何动画代码之前,先在脚本注释里给出全节元素规划表,每行
   `# | 元素 | grid(col,row) | 出现行 | 退出行 |`;先全局规划再写码,任意两个元素占用区不重叠。
2. 标签归属:ctx.label 不得压在方框/球/箭头上——放所属对象旁 ≤1 格;要放图形内部必须完整
   居中并四周留边(半个字压线也算错误)。
3. 元素生命周期:某行引入的元素后续行不再复用时,在该行窗口末尾用
   ctx.animate_scale(obj, f0, f1, s0=1.0, s1=0.01) 缩小退场,防止逐行堆积。
4. 箭头锚点:ctx.arrow 两端锚在所连形状边缘(形状 grid 坐标沿连线方向偏移半宽/半半径),
   不指向中心、不穿入形状内部;动作标签放箭头中点旁。
5. 密度上限:任意时刻场上原语(箭头/方块/球/标签,坐标轴除外)不超过 6 个,超员先缩小退场旧元素。

## 本节内容
- Section id: {section.id}
- Title: {section.title}
- Lecture Lines: {section.lecture_lines}
- Animation Description: {'; '.join(section.animations)}

## 硬性规则
1. 输出一个完整 Python 文件:先粘贴上面的骨架源码,然后写你的动画代码。
2. 只允许调用骨架原语;不得 import bpy 之外再调用其它 Blender API、不得新建相机/灯光/修改渲染设置。
3. 每条讲稿行对应一个动画块;每个块的**第一句**必须是 `ctx.highlight_line(i, frame=该块起始帧)`。
{timing_rule}
5. 动画必须可视化对应讲稿行的语义(箭头=向量、球=点/粒子、cube=对象),不要做与该行无关的装饰动作。
6. 脚本开头定义 `OUT = "{out_path}"`(相对路径,cwd 为 case 目录),最后一句调用 `ctx.finish(OUT, frame_end={frame_end})`。
7. 只输出代码本身(单个 ```python 代码块),不要解释。
{clean_rule}
## 输出结构示例(只示意结构,内容按本节写)
```python
<骨架源码逐字粘贴>
OUT = "{out_path}"

ctx = setup_teaching_scene("{section.title}", {section.lecture_lines})

# === Animation for Lecture Line 1 ===
ctx.highlight_line(0, frame=10)
a = ctx.arrow(ctx.grid(0, 0), ctx.grid(2, 1), color=(0.25, 0.55, 0.95))
ctx.label("A", ctx.grid(2, 1))

# === Animation for Lecture Line 2 ===
ctx.highlight_line(1, frame=80)
...

ctx.finish(OUT, frame_end={frame_end})
```
"""
