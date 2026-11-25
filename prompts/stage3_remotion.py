API_DOC = """可用 API(必须从 "./skeleton" import,禁止内联其源码、禁止调用其它 Remotion 底层 API):
import { Teach, useTeach, Arrow, Axes2d, Square, Circle, Label, Cam } from "./skeleton";

const t = useTeach(LINES.length)
  → t.frame 当前帧(0..149) | t.total 总帧数 150
  → t.active 当前讲稿行号(自动高亮,不要手动管理)
  → t.win(i) 第 i 行(0 起)时间窗 [f0, f1]
  → t.lerp(frame, [f0, f1], [a, b]) 帧区间线性映射(自动 clamp,动画值全靠它)
  → t.grid(col, row) 动画区网格坐标 → [x, y](col/row 为 0 起整数)

组件(SVG 坐标系,x 右 y 下,画布 854×480,动画区原点约在 (420, 380)):
<Teach title lines>{...原语}</Teach>   外框:左侧讲义栏(自动高亮当前行)+SVG 画布
<Arrow x1 y1 x2 y2 color opacity dashed/>  箭头(向量)
<Axes2d x y size color/>               平面坐标轴(默认原点在动画区)
<Square x y size color opacity/>       方块(中心定位)
<Circle x y r color opacity/>          圆(中心定位)
<Label x y text color fontSize opacity/> 文本标签(支持中文)
<Cam t0 t1 x0 y0 z0 x1 y1 z1>…</Cam>     镜头移动/变焦(包住动画元素,画布中心支点,z=缩放)
CS 域原语(拓扑/层级/队列/时序/数组/树类内容优先使用——几何、避让、标签归属全部自动):
<TopologyGraph nodes edges x y width height highlight opacity/>
  nodes:[{{id,label,col,kind:"client|server|store|plain",slots:["P0",…]}}](col 列号,同列自动竖排)
  edges:[{{from,to,label,packet,color,dashed}}];packet=0..1 消息包沿边飞行位置(t.lerp 驱动)
<StackedLayers layers x y width layerH gap highlight opacity/>
  layers:["L1 Cache",…] 或 [{{label,sub}}];自上而下堆叠,highlight=层号
<BufferQueue items capacity title x y highlight opacity/>
  items:["msg1",…];capacity 自动补虚线空格;右端箭头=出队方向
<SequenceDiagram actors events x y width rowH opacity/>
  actors:["客户端","服务器"];events:[{{from:0,to:1,label:"SYN",progress}}]
  顶行角色盒+虚线生命线;progress=0..1(t.lerp 驱动)箭头生长,握手/请求响应时序首选
<ArrayBars values labels highlights x y width maxH opacity/>
  values:[5,3,8,…];highlights:[i,j] 高亮比较/交换对;排序/查找/数组类首选
<TreeLayout nodes edges x y width levelH nodeW highlight opacity/>
  nodes:[{{id,label,level,slots:["P1",…]}}];edges:[{{from,to}}];B+/二叉/层级树首选
"""


def get_prompt3_code_remotion(regenerate_note, section, scene_id: str,
                               line_frames: list = None, frame_end: int = 150,
                               clean_mode: bool = True, narration_lines=None) -> str:
    clean_rule = """6. 纯净模式:Teach 不渲染左侧讲义栏,动画网格已自动居中全屏(t.grid 原点约 (320, 330));一律用 t.grid(col,row) 相对坐标,不要硬编码绝对坐标。
""" if clean_mode else ""
    if line_frames:
        budget = f"const LINE_FRAMES = {line_frames};  // 逐行帧数(由配音真实时长换算,必须照抄,勿改)"
        teach_usage = "useTeach(LINE_FRAMES)  // 逐行预算模式,t.win(i) 即该行真实语音窗口"
    else:
        budget = "const LINE_FRAMES = LINES.length;  // 简单模式(均分)"
        teach_usage = "useTeach(LINE_FRAMES)"
    narr_block = ""
    if narration_lines:
        narr_rows = "\n".join(f"  第{i + 1}行(讲稿全句,权威): {l}" for i, l in enumerate(narration_lines))
        narr_block = f"""
## 讲稿全句(权威——每句的全部技术动作都必须有对应画面,缺失动作=不匹配)
{narr_rows}
   画面优先依据讲稿全句设计;Lecture Lines(要点)与 Animation Description 仅作布局参考。
   常量 LINES 必须逐字使用讲稿全句(不是要点);每段动画前注释 `// === Lecture Line N: <全句> ===`
"""
    return f"""You are an expert Remotion teaching animator (React + TypeScript).
Generate ONE self-contained entry file for a teaching section.
{regenerate_note}

## {API_DOC}
{narr_block}
## 排版纪律(每次生成都必须遵守)
1. 预布局表:写动画代码之前,先在组件顶部注释里给出全节元素规划表,每行
   `// | 元素 | t.grid(col,row) | 出现行 | 退出行 |`;先全局规划再写码,任意两个元素占用区不重叠。
2. 标签归属:<Label> 不得压在 <Square>/<Circle>/<Arrow> 上——放所属对象旁 ≤1 格;要放图形内部
   必须完整居中并四周留 ≥8px 边(半个字压线也算错误)。
3. 元素生命周期:元素在所属讲稿行窗口结束前用 t.lerp 把 opacity 收到 0
   (如 opacity={{t.lerp(t.frame, [f1 - 3, f1], [1, 0])}}),防止逐行堆积。
4. 箭头锚点:<Arrow> 两端锚在所连形状边缘(形状中心坐标沿连线方向 ± size/2 或 ± r),
   不指向中心、不穿入形状内部;动作 <Label> 放箭头两端点中值旁。
5. 密度上限:任意帧 opacity>0 的动画元素(<Axes2d> 除外)不超过 6 个,超员先把旧元素 opacity 收 0。
6. 拓扑/层级/队列类结构(客户端-服务端、集群、缓存层级、消息批次等)一律优先用 CS 域原语
   (<TopologyGraph>/<StackedLayers>/<BufferQueue>)搭建,禁止用 <Square>/<Arrow> 手拼这类结构
   ——原语自动算坐标与标签归属,手拼必踩重叠/错位。

## 本节内容
- Section id: {section.id}(Composition id 必须是 "{scene_id}")
- Title: {section.title}
- Lecture Lines: {section.lecture_lines}
- Animation Description: {'; '.join(section.animations)}

## 硬性规则
1. 输出完整 .tsx 文件:顶部 `import React from "react"; import {{ Composition, registerRoot }} from "remotion";` 再 import 骨架 API,末尾 registerRoot。
2. Composition:id="{scene_id}"、width=854、height=480、fps=15、durationInFrames={frame_end}(由配音时长换算,照写不得改动)。
3. 每条讲稿行对应一段动画,全部动画值用 `t.lerp(t.frame, t.win(i), ...)` 计算(纯函数,禁止 useState/useEffect/setTimeout)。
4. 动画必须可视化对应讲稿行语义(向量→Arrow、对象→Square/Circle、文字说明→Label),并与该行时间窗对齐。
5. 只输出一个 ```tsx 代码块,不要解释。
{clean_rule}
## 结构示例
```tsx
import React from "react";
import {{ Composition, registerRoot }} from "remotion";
import {{ Teach, useTeach, Arrow, Axes2d, Label }} from "./skeleton";

const LINES = ["<第1行>", "<第2行>"];
{budget}

const {scene_id} = () => {{
  // {teach_usage}
  const t = useTeach(LINE_FRAMES);
  const [x0, y0] = t.grid(0, 0);
  const [a0, a1] = t.win(0);
  const grow = t.lerp(t.frame, [a0, a1 - 2], [0, 1]);
  return (
    <Teach title="{section.title}" lines={{LINES}}>
      <Axes2d />
      <Arrow x1={{x0}} y1={{y0}} x2={{x0 + 150 * grow}} y2={{y0}} color="#4a90e2" />
      <Label x={{x0}} y={{y0 + 24}} text="示例" />
    </Teach>
  );
}};

registerRoot(() => (
  <Composition id="{scene_id}" component={{{{scene_id}}}}" width={{854}} height={{480}} fps={{15}} durationInFrames={{150}} />
));
```
"""
