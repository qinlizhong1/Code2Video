import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from scope_refine import ScopeRefineFixer


def _fixer(engine="manim"):
    return ScopeRefineFixer(lambda prompt, max_tokens=0: (_ for _ in ()).throw(AssertionError("不应调 API")),
                            10000, engine=engine)


def test_default_fixer_is_manim_persona():
    f = _fixer()
    p = f.generate_fix_prompt("section_1", "code", "err", 1)
    assert "Manim" in p


def test_remotion_fixer_persona_and_no_python_rewrite():
    f = _fixer("remotion")
    p = f.generate_fix_prompt("section_1", "code", "err", 1)
    assert "Remotion" in p and "React" in p
    assert "保持原语言" in p or "TypeScript" in p  # 明确禁止改写成 Python


def test_blender_fixer_persona():
    f = _fixer("blender")
    p = f.generate_fix_prompt("section_1", "code", "err", 1)
    assert "Blender" in p  # 角色行为 Blender(分析器遗留建议可能仍提 Manim,无害)


def test_clean_code_format_tsx_fence():
    f = _fixer("remotion")
    cleaned = f._clean_code_format('前言\n```tsx\nexport const X = 1;\n```\n后记')
    assert cleaned == "export const X = 1;"


def test_remotion_skips_python_syntax_and_dry_run():
    f = _fixer("remotion")
    ok, err = f.validate_code_syntax('import { registerRoot, Composition } from "remotion";')
    assert ok is True and err is None
    ok2, err2 = f.dry_run_test("const X=1;", "section_1", None)
    assert ok2 is True and err2 is None


def test_manim_validation_still_python():
    f = _fixer()
    ok, err = f.validate_code_syntax("def broken(:")
    assert ok is False and "Syntax" in err
