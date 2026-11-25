def get_prompt4_semantic(lines: list, base: int = 0, plans: list = None, frames_per_line: list = None) -> str:
    """语义+知识正确性 Critic prompt。

    B2-2:plans 注入逐行 expected_visual/relation/tech_facts,把开放判断变成
    对照判断;输出增加 relation_ok(静态关系/方向)+ confidence,低置信由
    调用方转人工不自动重写。frames_per_line 标注每行帧数(事件驱动采样,
    动态行 3 帧:动作前/中/后;静态行 1 帧:末态)。
    """
    numbered = []
    for i, line in enumerate(lines):
        n = frames_per_line[i] if frames_per_line and i < len(frames_per_line) else 1
        mark = f"({n}帧:按时间顺序)" if n > 1 else ""
        numbered.append(f"  第{i + base + 1}行{mark}: {line}")
    numbered = "\n".join(numbered)

    plan_block = ""
    if plans:
        rows = []
        for i, p in enumerate(plans):
            if not p:
                continue
            facts = ";".join(p.get("tech_facts") or [])
            seg = f"  第{i + base + 1}行规划: {p.get('expected_visual')}"
            if p.get("relation"):
                seg += f" | 静态关系: {p['relation']}"
            if facts:
                seg += f" | 技术事实: {facts}"
            rows.append(seg)
        if rows:
            plan_block = ("\n视觉规划(该行画面的应然形态;关系方向/顺序/技术事实以规划为准):\n"
                          + "\n".join(rows))

    return f"""你是教学视频质量审查员。下面是某一节的讲稿(按播放顺序)和按每行时间窗抽帧的截图(帧顺序与讲稿行顺序对应)。{plan_block}

讲稿:
{numbered}

任务(逐行严格执行,先观察后判断):
1. **先在心里列出**每帧实际可见元素(文字/形状/颜色/箭头方向/动作)再判断——只依据看得见的,不推测。
2. 将元素清单与对应讲稿行的核心概念比对:画面是否呈现了该行说的主体和动作。
3. match 仅当画面确实展示了该行核心概念;讲稿提到但画面缺失的概念写进 missing;无法判断时 match=false 且在 missing 注明「画面无对应元素」。
4. relation_ok:画面中的关系/方向(谁指向谁、数据从哪到哪、先后顺序)是否与视觉规划一致;无规划或静态展示不涉及时填 true。
5. confidence:你对本行判定(含 relation_ok)的把握,0.0~1.0 小数;画面信息不足以判断关系/顺序时给低值,不要猜。
6. 忽略美术质量(配色/构图),只看语义与知识正确性。

只输出 JSON,不要其它文字:
{{"match": [true, false, ...], "missing": ["", "讲稿提到但画面缺失的概念", ...], "relation_ok": [true, false, ...], "confidence": [0.9, 0.4, ...]}}
四个数组长度都等于讲稿行数。missing 中 match=true 的位置留空串。"""
