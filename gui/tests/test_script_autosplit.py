"""整文式讲稿自动切分:一节一行的长文在生成时自动按句切行、按 6 句/节重分节。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import auto_split_script


def _long_article(n=8):
    return "。".join(f"这是第{i}句比较长的讲解内容,包含主语谓语和宾语成分" for i in range(n)) + "。"


def test_whole_article_splits_into_sentences():
    """一节一行整文 → 按句切行,句子数守恒,标点保留。"""
    art = _long_article(8)
    assert len(art) > 80
    script = {"topic": "t", "sections": [{"id": "section_1", "title": "第 1 节", "lines": [art]}]}
    out = auto_split_script(script)
    lines = [l for s in out["sections"] for l in s["lines"]]
    assert len(lines) == 8                              # 8 句一行不丢
    assert all(l.endswith("。") for l in lines)         # 标点保留
    assert "这是第3句" in lines[3]                      # 顺序不乱


def test_resplit_chunks_into_sections_of_six():
    """切出的句子按 6 句/节重新分节,id/title 连续编号。"""
    script = {"topic": "t", "sections": [{"id": "section_1", "title": "第 1 节", "lines": [_long_article(14)]}]}
    out = auto_split_script(script)
    assert [len(s["lines"]) for s in out["sections"]] == [6, 6, 2]
    assert [s["id"] for s in out["sections"]] == ["section_1", "section_2", "section_3"]
    assert out["sections"][0]["title"] == "第 1 节" and out["sections"][2]["title"] == "第 3 节"


def test_normal_script_untouched():
    """已按句切好的讲稿原样返回(幂等,不重排别人的结构)。"""
    script = {"topic": "t", "sections": [
        {"id": "section_1", "title": "一", "lines": ["短句一。", "短句二。"]},
        {"id": "section_2", "title": "二", "lines": ["短句三。"]},
    ]}
    assert auto_split_script(script) == script


def test_no_sentence_boundary_stays():
    """超长但无句末标点(只有逗号)的行切不动,保持原样。"""
    blob = ",".join(["拖得很长的从句内容"] * 20)
    script = {"topic": "t", "sections": [{"id": "section_1", "title": "一", "lines": [blob]}]}
    out = auto_split_script(script)
    assert out["sections"][0]["lines"] == [blob]


def test_short_lines_collected_across_sections():
    """既有长文又有短行的混合结构:短行原样参与分节,不丢内容。"""
    script = {"topic": "t", "sections": [
        {"id": "section_1", "title": "一", "lines": [_long_article(7), "结尾短行。"]},
    ]}
    out = auto_split_script(script)
    lines = [l for s in out["sections"] for l in s["lines"]]
    assert len(lines) == 8 and lines[-1] == "结尾短行。"
