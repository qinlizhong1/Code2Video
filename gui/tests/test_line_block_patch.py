"""B3 行块局部 Patch 契约:依赖分析、拼接、回归检查、失败回退(需求补充第 4 条)。

设计:docs/superpowers/specs/2026-11-26-visual-semantic-quality-design.md §B3。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

AGENT_SRC = (Path(__file__).resolve().parent.parent.parent / "src" / "agent.py").read_text(encoding="utf-8")

CODE = '''LINE_FRAMES = [30, 30]
FRAME_END = 69
class Section1Scene:
    def construct(self):
        title = Text("头")
        self.play(FadeIn(title))
# === Animation for Lecture Line 1: 左侧显示生产者,消息沿箭头移动到右侧 Broker。 ===
        box = Square()
        self.play(FadeIn(box))
# === Animation for Lecture Line 2: 消息依次经过序列化与压缩。 ===
        arrow = Arrow(LEFT, RIGHT)
        self.play(GrowArrow(arrow), box.animate.shift(RIGHT))
# === Animation for Lecture Line 3: 收尾强调。 ===
        self.play(box.animate.scale(2), Flash(arrow))
'''


def test_split_line_blocks():
    from line_block_patch import split_line_blocks
    blocks = split_line_blocks(CODE)
    assert sorted(blocks) == [1, 2, 3]
    assert "box = Square()" in blocks[1]["text"]
    assert blocks[1]["start"] < blocks[2]["start"] < blocks[3]["start"]


def test_cross_block_dependency_extraction():
    """块1定义 box 被块2/3引用 = patch 块1的保留契约;块2的 arrow 仅块3用。"""
    from line_block_patch import analyze_block_deps
    deps = analyze_block_deps(CODE)
    assert "box" in deps[1]["exports"]            # 后块引用 → patch 必须保留
    assert "arrow" in deps[2]["exports"]
    assert "box" in deps[3]["external_refs"]      # 块3引用外部符号
    assert deps[1]["external_refs"] <= {"title"}  # 块1只引用前文(允许)


def test_splice_and_regression_ok():
    from line_block_patch import splice_block, patch_regression_errors
    new_block = "# === Animation for Lecture Line 1 ===\n        box = Square()\n        self.play(FadeIn(box), box.animate.shift(UP))\n"
    out = splice_block(CODE, 1, new_block)
    assert "box.animate.shift(UP)" in out and out.count("=== Animation for Lecture Line") == 3
    assert patch_regression_errors(out, CODE, exports={1: ["box"]}) == []


def test_regression_catches_broken_contract():
    """patch 后丢了后块引用的符号/改了常量/少了块 → 全部拦截。"""
    from line_block_patch import splice_block, patch_regression_errors
    bad = "# === Animation for Lecture Line 1 ===\n        rect = Rect()\n"
    out = splice_block(CODE, 1, bad)
    errs = patch_regression_errors(out, CODE, exports={1: ["box"]})
    assert any("box" in e for e in errs)          # 契约符号消失
    drop = splice_block(CODE, 2, "")
    assert patch_regression_errors(drop, CODE, exports={2: ["arrow"]})


def test_syntax_error_rejected():
    from line_block_patch import splice_block, patch_regression_errors
    broken = "# === Animation for Lecture Line 1 ===\n        this is not python !!!\n"
    out = splice_block(CODE, 1, broken)
    assert patch_regression_errors(out, CODE, exports={1: ["box"]})


def test_agent_has_patch_line_entry():
    """CLI --patch_line + patch_section_line 方法(局部重生成入口,失败回退原码)。"""
    assert "--patch_line" in AGENT_SRC and "def patch_section_line" in AGENT_SRC
    assert "patch_regression_errors" in AGENT_SRC     # 回归检查接线


def test_semantic_rewrite_budget():
    """按分预算(§11.2):高分直过/中分一次/低分全预算/无分保守全预算。"""
    from line_block_patch import semantic_rewrite_budget
    assert semantic_rewrite_budget(0.97, 2) == 0
    assert semantic_rewrite_budget(0.95, 2) == 0
    assert semantic_rewrite_budget(0.90, 2) == 1
    assert semantic_rewrite_budget(0.84, 2) == 2
    assert semantic_rewrite_budget(0.60, 1) == 1
    assert semantic_rewrite_budget(None, 2) == 2


def test_route_repairs_patch_vs_regen():
    """分型路由(§11.1):问题行少且都有行号→行块 patch;多/缺行定位→整节。"""
    from line_block_patch import route_repairs
    one = [{"line": 3, "kind": "knowledge", "text": "方向反了"}]
    assert route_repairs(one) == {"strategy": "patch", "lines": [3]}
    three = [{"line": i, "kind": "semantic", "text": "x"} for i in (1, 2, 3)]
    assert route_repairs(three)["strategy"] == "patch"
    five = [{"line": i, "kind": "semantic", "text": "x"} for i in range(1, 6)]
    assert route_repairs(five)["strategy"] == "regen"          # >3 处 → 整节
    no_line = [{"kind": "semantic", "text": "整体问题"}]
    assert route_repairs(no_line)["strategy"] == "regen"
    assert route_repairs([])["strategy"] == "skip"


def test_agent_budget_and_routing_wired():
    assert "semantic_rewrite_budget" in AGENT_SRC and "route_repairs" in AGENT_SRC
    assert "_last_sem_issues" in AGENT_SRC                    # 结构化问题缓存(带行号/类型)
    assert AGENT_SRC.count("needs_review") >= 3               # 行级+节级转人工戳记


def test_library_review_has_patch_entry():
    lib = (Path(__file__).resolve().parent.parent / "static" / "components" / "library-page.js").read_text(encoding="utf-8")
    assert "patchLine" in lib and "/api/jobs/patch" in lib
