"""分镜动画描述具体度校验(确定性,零 LLM)。

裸展示动词(展示/说明/介绍/呈现/表现)若无具体动作动词相伴,下游 codegen
只能堆文字复述讲稿;过短描述同理。契约见
docs/superpowers/specs/2026-11-26-visual-semantic-quality-design.md B1-1。
"""
import re

ACTION_VERBS = (
    "移动", "飞", "滑", "出现", "消失", "淡入", "淡出", "高亮", "放大", "缩小",
    "旋转", "连线", "连接", "指向", "进入", "离开", "弹出", "压入", "展开", "折叠",
    "交换", "标记", "变化", "流动", "发送", "返回", "写入", "读取", "转为", "映射",
    "对齐", "闪烁", "跳动", "增长", "减少", "分裂", "合并", "填充", "标出", "画出",
    "排列", "取出", "传输", "建立", "断开", "命中", "查询", "替换", "入队", "出队",
)

BARE_DISPLAY_RE = re.compile(r"^(展示|说明|介绍|呈现|表现)")
# 真实 storyboard 输出普遍带 "Animation step N:" 前缀,判定前先剥掉
_STEP_PREFIX_RE = re.compile(r"^Animation step \d+\s*[:：]\s*", re.IGNORECASE)


def _normalize(text: str) -> str:
    text = (text or "").strip()
    return _STEP_PREFIX_RE.sub("", text).strip()


def animation_specificity_violations(animations: list) -> list:
    """返回违规清单 [{idx, reason}];空列表=全部合格。

    规则(刻意保守,只拦确定性差案):
    - R1 过短:剥前缀后 <8 字符,信息量不足以指导动画;
    - R2 裸展示:以展示/说明类动词开头且全句无任何具体动作动词。
    """
    violations = []
    for i, raw in enumerate(animations or []):
        text = _normalize(raw)
        if len(text) < 8:
            violations.append({"idx": i, "reason": f"描述过短({len(text)}字),不足以指导动画"})
            continue
        if BARE_DISPLAY_RE.match(text) and not any(v in text for v in ACTION_VERBS):
            violations.append({"idx": i, "reason": "裸展示描述(无动作动词),必须改写为具体视觉动作"})
    return violations
