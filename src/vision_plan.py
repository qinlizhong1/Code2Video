"""B2-1 讲稿语义分析与可视化规划:讲稿行 → 结构化视觉规划(vision_plan.json)。

契约(docs/superpowers/specs/2026-11-26-visual-semantic-quality-design.md §B2):
- 按节分批调用 LLM,逐行产出 entities/relation/action/shot_type/expected_visual/tech_facts;
- 解析/校验失败 → None,调用方降级回无规划流程(不阻塞主管线);
- 下游消费由 storyboard 落地率 + codegen 实体覆盖率证明,本模块只提供纯函数。
"""
import json
import re

SHOT_TYPES = ("static_explanation", "data_movement", "state_transition", "multi_step_process", "structure_overview")
_DYNAMIC_SHOTS = {"data_movement", "state_transition", "multi_step_process"}

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)

PLAN_PROMPT_TMPL = """你是教学视频的视觉规划师。给定讲稿(权威,不得改写),为每一行规划「观众应该看到什么」。
逐行分析并输出结构化规划,这些规划将驱动分镜与动画代码生成。

对每一行输出:
{{
  "entities": [{{"name": "讲稿原文实体名", "role": "client/server/queue/cpu/memory/..."}}],
  "relation": "静态关系,如 客户端->服务器(可空串)",
  "action": {{"verb": "核心动作动词", "from": "主体", "to": "客体"}},
  "shot_type": "static_explanation|data_movement|state_transition|multi_step_process|structure_overview",
  "expected_visual": "一句话可对照的应然画面;方向/顺序/位置必须明确(如:数据包沿箭头从左侧客户端移动到右侧服务器)",
  "tech_facts": ["必须准确表达的技术事实(方向/顺序/数值)"]
}}

规则:
1. 实体名必须取自讲稿原文词汇(下游按字面匹配落地率,不要自行改写术语)。
2. shot_type 从枚举中选:数据流动/状态变化/多步流程是动态,结构展示/概念讲解是静态。
3. 不可直接可视化的行(纯抽象陈述)用 static_explanation,expected_visual 给文字强调/对比方案,不强行造动画。
4. 连续行讲同一过程时,在 expected_visual 中注明复用哪些已有元素(如:同上屏的客户端与服务器)。

讲稿:
{script_json}

只输出 JSON:
{{"sections": [{{"id": "<原节id>", "lines": [<逐行规划>, ...]}}]}}"""


def build_plan_prompt(chunk_json: str) -> str:
    return PLAN_PROMPT_TMPL.format(script_json=chunk_json)


def parse_plan_response(content: str, expected: dict) -> dict | None:
    """解析并校验规划。expected={section_id: 行数};返回 {section_id: [行规划|None]} 或 None。

    校验宽松策略:行数不齐的节按 None 补齐(落地率只统计有规划的行);
    完全无可用规划(空/解析失败)返回 None 触发降级。
    """
    if not content:
        return None
    text = content.strip()
    m = _FENCE_RE.search(text)
    if m:
        text = m.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        brace = text.find("{")
        tail = text.rfind("}")
        if brace < 0 or tail <= brace:
            return None
        try:
            data = json.loads(text[brace:tail + 1])
        except json.JSONDecodeError:
            return None
    sections = (data or {}).get("sections") if isinstance(data, dict) else None
    if not sections:
        return None
    plans = {}
    usable = 0
    for sec in sections:
        sid = sec.get("id")
        if sid not in expected:
            continue
        n = expected[sid]
        lines = sec.get("lines") or []
        row = []
        for i in range(n):
            p = lines[i] if i < len(lines) else None
            if isinstance(p, dict) and p.get("expected_visual"):
                p.setdefault("entities", [])
                p.setdefault("relation", "")
                p.setdefault("tech_facts", [])
                if p.get("shot_type") not in SHOT_TYPES:
                    p["shot_type"] = "static_explanation"
                row.append(p)
                usable += 1
            else:
                row.append(None)
        plans[sid] = row
    return plans if usable else None


def storyboard_landing_rate(animations: list, plans: dict, section_id: str) -> float:
    """规划落地率:有规划的行中,animation 文本命中最少一个实体名或动作动词的占比。"""
    row = plans.get(section_id) or []
    hit, total = 0, 0
    for i, p in enumerate(row):
        if not p:
            continue
        total += 1
        text = animations[i] if i < len(animations) else ""
        names = [e.get("name", "") for e in p.get("entities", []) if e.get("name")]
        verb = (p.get("action") or {}).get("verb", "")
        if any(n and n in text for n in names) or (verb and verb in text):
            hit += 1
    return hit / total if total else 1.0


def code_entity_coverage(code: str, plans: dict, section_id: str) -> float:
    """codegen 覆盖率:有规划的行中,该行实体名出现在生成代码中的占比(确定性,零 LLM)。"""
    row = plans.get(section_id) or []
    hit, total = 0, 0
    for p in row:
        if not p:
            continue
        names = [e.get("name", "") for e in p.get("entities", []) if e.get("name")]
        if not names:
            continue
        total += 1
        if any(n and n in (code or "") for n in names):
            hit += 1
    return hit / total if total else 1.0


def compact_plan_for_prompt(plans: dict, sections: list) -> str:
    """给 storyboard/codegen prompt 的紧凑注入(逐行 expected_visual/relation/tech_facts)。"""
    lines_out = []
    for sec in sections:
        sid = sec.get("id")
        row = plans.get(sid) or []
        for i, p in enumerate(row):
            if not p:
                continue
            facts = ";".join(p.get("tech_facts") or [])
            head = f"[{sid} 第{i + 1}行] 视觉规划(必须遵守): {p.get('expected_visual')}"
            if p.get("relation"):
                head += f" | 静态关系: {p['relation']}"
            if facts:
                head += f" | 技术事实: {facts}"
            lines_out.append(head)
    return "\n".join(lines_out)


def semantic_sample_times(line_frames: list, shot_types: list, duration_s: float, fps: int = 15) -> list:
    """事件驱动采样(需求补充第 3 条):动态行取动作前/中/后三点,静态行取末态单帧。

    times[i] 为第 i 行的采样时刻列表(秒);锚点全部由既有帧预算推导,不新建时间系统。
    """
    times, acc = [], 0.0
    n = len(line_frames)
    for i, f in enumerate(line_frames):
        start, end = acc / fps, (acc + f) / fps
        shot = shot_types[i] if i < len(shot_types) else None
        if shot in _DYNAMIC_SHOTS and f >= 3:
            times.append([start + (end - start) * 0.1,
                          start + (end - start) * 0.5,
                          start + (end - start) * 0.9])
        else:
            times.append([start + (end - start) * 0.9])
        acc += f
    return times
