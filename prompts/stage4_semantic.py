def get_prompt4_semantic(lines: list, base: int = 0) -> str:
    numbered = "\n".join(f"  第{i + base + 1}行: {line}" for i, line in enumerate(lines))
    return f"""你是教学视频质量审查员。下面是某一节的讲稿(按播放顺序)和按每行时间窗抽帧的截图(帧顺序与讲稿行顺序对应)。

讲稿:
{numbered}

任务(逐行严格执行,先观察后判断):
1. **先在心里列出**每帧实际可见元素(文字/形状/颜色/箭头方向/动作)再判断——只依据看得见的,不推测。
2. 将元素清单与对应讲稿行的核心概念比对:画面是否呈现了该行说的主体和动作。
3. match 仅当画面确实展示了该行核心概念;讲稿提到但画面缺失的概念写进 missing;无法判断时 match=false 且在 missing 注明「画面无对应元素」。
4. 忽略美术质量(配色/构图),只看语义。

只输出 JSON,不要其它文字:
{{"match": [true, false, ...], "missing": ["", "讲稿提到但画面缺失的概念", ...]}}
两个数组长度都等于讲稿行数。missing 中 match=true 的位置留空串。"""
