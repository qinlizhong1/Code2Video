"""B3 行块局部 Patch:依赖分析 + 拼接 + 回归检查(需求补充第 4 条)。

行标记块 `# === Animation for Lecture Line N ===` 之间共享 Mobject 符号
(后块引用前块创建的元素)。裸 patch 会断引用,本模块提供:

1. split_line_blocks:块结构解析(首标记前=preamble,末块延伸到文件尾);
2. analyze_block_deps:每块 定义/引用 标识符 + 跨块依赖(exports=本块定义
   且被后块引用的符号,是 patch 的保留契约;external_refs=本块引用的前文
   符号,prompt 需带其上下文);
3. splice_block:替换块 N 文本;
4. patch_regression_errors:回归检查——块数不变、LINE_FRAMES/FRAME_END
   常量不变、整文件 compile() 语法过、exports 契约符号仍被定义。任何
   不过 → 调用方回退原代码,绝不带伤落盘。

标识符提取刻意用保守正则(赋值目标/词法标识符),不做完整 AST——生成
代码里有大量引擎 API 调用,误报比漏报代价高;契约符号集只取「后块确实
引用」的交集,天然自滤。
"""
import keyword
import re

# 真实标记带整句讲稿文本: "# === Animation for Lecture Line 1: <讲稿行> ==="(离线分析揪出锚定过窄)
BLOCK_RE = re.compile(r"^[ \t]*#[ \t]*===[ \t]*Animation for Lecture Line (\d+)[^\n]*?===[ \t]*$", re.MULTILINE)
ASSIGN_RE = re.compile(r"^[ \t]*([a-zA-Z_]\w*)\s*(?::[^=]+)?=", re.MULTILINE)
IDENT_RE = re.compile(r"\b([a-zA-Z_]\w*)\b")

_STDLIB_NOISE = {
    "self", "play", "wait", "print", "len", "range", "str", "int", "float", "sum",
    "Text", "Square", "Arrow", "Circle", "Rect", "FadeIn", "FadeOut", "Flash",
    "GrowArrow", "LEFT", "RIGHT", "UP", "DOWN", "Transform", "Line", "MathTex",
    "True", "False", "None",
} | set(keyword.kwlist)


def split_line_blocks(code: str) -> dict:
    """返回 {line_no: {"start","end","text"}};start/end 为字符偏移,含标记行。

    首标记之前为 preamble(常量/类头/construct 开头),不属于任何块;
    末块延伸到文件尾(含收尾 wait 补满段)。
    """
    markers = [(m.start(), m.end(), int(m.group(1))) for m in BLOCK_RE.finditer(code)]
    blocks = {}
    for i, (s, e, n) in enumerate(markers):
        end = markers[i + 1][0] if i + 1 < len(markers) else len(code)
        blocks[n] = {"start": s, "end": end, "text": code[s:end]}
    return blocks


def _defined(text: str) -> set:
    return {m.group(1) for m in ASSIGN_RE.finditer(text)}


def _referenced(text: str) -> set:
    return {m for m in IDENT_RE.findall(text) if m not in _STDLIB_NOISE}


def analyze_block_deps(code: str) -> dict:
    """逐块依赖:{n: {"exports": set, "external_refs": set, "defined": set}}。

    exports = 本块定义且被任一后块引用(patch 后必须仍定义这些符号);
    external_refs = 本块引用且定义于前文(preamble 或更早块)。
    """
    blocks = split_line_blocks(code)
    order = sorted(blocks)
    preamble = code[:blocks[order[0]]["start"]] if order else code
    defined_before = _defined(preamble)
    deps = {}
    for i, n in enumerate(order):
        text = blocks[n]["text"]
        d = _defined(text)
        r = _referenced(text)
        later_refs = set()
        for m in order[i + 1:]:
            later_refs |= _referenced(blocks[m]["text"])
        deps[n] = {
            "defined": d,
            "exports": d & later_refs,
            "external_refs": (r & defined_before) - d,
        }
        defined_before |= d
    return deps


def splice_block(code: str, line_no: int, new_block_text: str) -> str:
    blocks = split_line_blocks(code)
    b = blocks.get(line_no)
    if not b:
        return code
    return code[:b["start"]] + new_block_text.rstrip("\n") + "\n" + code[b["end"]:]


def _constants_of(code: str) -> list:
    return [l for l in code.splitlines() if l.strip().startswith(("LINE_FRAMES", "FRAME_END", "FPS"))]


def patch_regression_errors(patched: str, original: str, exports: dict) -> list:
    """回归检查清单;空列表=通过。任何不过由调用方回退原代码。"""
    errors = []
    n_orig = len(split_line_blocks(original))
    n_new = len(split_line_blocks(patched))
    if n_new != n_orig:
        errors.append(f"行块数变化: {n_orig} -> {n_new}")
    if _constants_of(patched) != _constants_of(original):
        errors.append("LINE_FRAMES/FRAME_END/FPS 常量被改动")
    try:
        compile(patched, "<patched>", "exec")
    except SyntaxError as e:
        errors.append(f"语法错误: {e}")
        return errors
    for line_no, symbols in (exports or {}).items():
        block = split_line_blocks(patched).get(line_no)
        still_defined = _defined(block["text"]) if block else set()
        for s in symbols:
            if s not in still_defined:
                errors.append(f"块{line_no}契约符号 {s!r} 在 patch 后消失(后块将断引用)")
    return errors


def semantic_rewrite_budget(score: float | None, max_rewrites: int = 2) -> int:
    """按分预算(§11.2):≥0.95 直过;0.85-0.95 一次定向;<0.85 全预算;无分(解析失败)保守全预算。"""
    if score is None:
        return max(1, max_rewrites)
    if score >= 0.95:
        return 0
    if score >= 0.85:
        return min(1, max_rewrites)
    return max(1, max_rewrites)


def route_repairs(issues: list, max_patch_lines: int = 3) -> dict:
    """分型路由(§11.1):问题少且都有行号定位→行块 patch(省一个量级 token);
    问题多/缺行定位→整节重生成;无问题→skip。"""
    if not issues:
        return {"strategy": "skip", "lines": []}
    lines = [i.get("line") for i in issues if isinstance(i, dict) and i.get("line")]
    if lines and len(lines) == len(issues) and len(lines) <= max_patch_lines:
        return {"strategy": "patch", "lines": lines}
    return {"strategy": "regen", "lines": []}
