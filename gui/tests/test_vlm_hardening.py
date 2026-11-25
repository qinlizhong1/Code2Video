"""VLM 路径总补:预算下限、排版反馈解析宽容化(围栏/中文回退)。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))


def test_parse_layout_bare_json():
    from agent import parse_layout_feedback
    content = '{"layout": {"has_issues": true, "improvements": [{"problem": "标签重叠", "solution": "移到 B2", "line_number": 3, "object_affected": "lab"}]}}'
    has, imps = parse_layout_feedback(content)
    assert has is True and len(imps) == 1
    assert "标签重叠" in imps[0] and "移到 B2" in imps[0]


def test_parse_layout_fenced_json():
    """思考型模型爱加 ```json 围栏或前导说明:严格 loads 曾在此炸掉走降级。"""
    from agent import parse_layout_feedback
    content = '经分析,发现以下问题:\n```json\n{"layout": {"has_issues": true, "improvements": [{"problem": "P", "solution": "S"}]}}\n```'
    has, imps = parse_layout_feedback(content)
    assert has is True and len(imps) == 1


def test_parse_layout_english_keyword_fallback():
    from agent import parse_layout_feedback
    content = "Problem: 文字出画; Solution: 收窄宽度\nProblem: 拥挤; Solution: 淡出旧元素"
    has, imps = parse_layout_feedback(content)
    assert len(imps) == 2 and "文字出画" in imps[0]


def test_parse_layout_chinese_fallback():
    """中文叙述(无 JSON 无英文关键词)也要能抓到问题,不再假通过。"""
    from agent import parse_layout_feedback
    content = "画面存在两个问题:问题:箭头穿过文字;解决方案:锚定形状边缘\n问题:标签压框;建议:移到框旁"
    has, imps = parse_layout_feedback(content)
    assert len(imps) == 2 and "锚定形状边缘" in imps[0] and "移到框旁" in imps[1]


def test_parse_layout_empty_or_prose_clean():
    from agent import parse_layout_feedback
    assert parse_layout_feedback("") == (False, [])            # 空:无问题(保守)
    has, imps = parse_layout_feedback("整体布局良好,无排版问题。")
    assert has is False and imps == []


def test_vlm_min_tokens_floor_raised():
    """预算下限契约:思考型 VLM 烧思考,旧 4000/8000 下限会被烧穿致正文空。"""
    import gpt_request as g
    src = Path(g.__file__).read_text(encoding="utf-8")
    assert "VLM_MIN_TOKENS = 12000" in src
    # 三个 VLM 入口都引用同一常量,不再出现旧下限
    assert "max(max_tokens, 4000)" not in src and "max(max_tokens, 8000)" not in src
