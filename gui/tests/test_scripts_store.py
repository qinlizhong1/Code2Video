import pytest

from scripts_store import (
    InvalidScriptError,
    estimate_seconds,
    list_scripts,
    load_script,
    save_script,
)

VALID = {
    "topic": "线性变换与矩阵",
    "target_audience": "高中生",
    "sections": [
        {"id": "section_1", "title": "引子", "lines": ["想象一张方格纸", "上面画着一个箭头"]},
    ],
}


def test_save_then_load_roundtrip(tmp_path):
    save_script(tmp_path, "线性代数", VALID)
    assert load_script(tmp_path, "线性代数.json") == VALID


def test_list_scripts_summary(tmp_path):
    save_script(tmp_path, "线性代数", VALID)
    items = list_scripts(tmp_path)
    assert len(items) == 1
    assert items[0]["name"] == "线性代数.json"
    assert items[0]["topic"] == "线性变换与矩阵"
    assert items[0]["sections"] == 1
    assert items[0]["lines"] == 2
    assert items[0]["est_seconds"] == pytest.approx(estimate_seconds(["想象一张方格纸", "上面画着一个箭头"]))


def test_load_rejects_missing_lines(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text('{"sections": [{"id": "s1"}]}', encoding="utf-8")
    with pytest.raises(InvalidScriptError):
        load_script(tmp_path, "bad.json")


def test_load_rejects_broken_json(tmp_path):
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(InvalidScriptError):
        load_script(tmp_path, "broken.json")


def test_save_rejects_bad_name(tmp_path):
    with pytest.raises(InvalidScriptError):
        save_script(tmp_path, "../evil", VALID)


def test_estimate_seconds():
    assert estimate_seconds(["向量有大小和方向"]) == pytest.approx(8 / 3.5)


def test_save_atomic_overwrite(tmp_path):
    save_script(tmp_path, "线性代数", VALID)
    modified = {**VALID, "topic": "改"}
    save_script(tmp_path, "线性代数", modified)
    assert load_script(tmp_path, "线性代数.json")["topic"] == "改"
    assert not list(tmp_path.glob("*.tmp"))
