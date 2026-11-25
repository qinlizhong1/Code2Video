"""Narration script store: validated CRUD over src/scripts/*.json."""

import json
import re
import time
from pathlib import Path

NAME_RE = re.compile(r"^[A-Za-z0-9_\-一-鿿]{1,64}$")
CHARS_PER_SECOND = 3.5


class InvalidScriptError(ValueError):
    pass


def _validate_name(name: str):
    if not NAME_RE.match(name):
        raise InvalidScriptError(f"非法讲稿名: {name!r}")


def _validate(data: dict):
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list) or not data["sections"]:
        raise InvalidScriptError("讲稿缺少非空 sections 数组")
    for i, sec in enumerate(data["sections"]):
        if not isinstance(sec, dict) or not isinstance(sec.get("lines"), list):
            raise InvalidScriptError(f"第 {i + 1} 节缺少 lines 数组")
        if not all(isinstance(l, str) and l.strip() for l in sec["lines"]):
            raise InvalidScriptError(f"第 {i + 1} 节存在空行")


def save_script(store_dir: Path, name: str, data: dict):
    _validate_name(name)
    _validate(data)
    store_dir = Path(store_dir)
    store_dir.mkdir(parents=True, exist_ok=True)
    target = store_dir / f"{name}.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(target)


def load_script(store_dir: Path, filename: str) -> dict:
    path = Path(store_dir) / filename
    if not path.exists():
        raise InvalidScriptError(f"讲稿不存在: {filename}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise InvalidScriptError(f"JSON 解析失败: {filename}: {e}") from e
    _validate(data)
    return data


def delete_script(store_dir: Path, filename: str) -> bool:
    """删除讲稿文件;返回是否存在。仅接受 store 内的 .json,防越界。"""
    store_dir = Path(store_dir).resolve()
    path = (store_dir / filename).resolve()
    if not path.is_relative_to(store_dir) or path.suffix != ".json":
        raise InvalidScriptError(f"非法讲稿名: {filename!r}")
    if not path.exists():
        return False
    path.unlink()
    return True


def list_scripts(store_dir: Path) -> list:
    store_dir = Path(store_dir)
    if not store_dir.exists():
        return []
    items = []
    for p in sorted(store_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = load_script(store_dir, p.name)
        except InvalidScriptError:
            continue
        lines = [l for sec in data["sections"] for l in sec["lines"]]
        items.append({
            "name": p.name,
            "mtime": p.stat().st_mtime,
            "topic": data.get("topic", p.stem),
            "sections": len(data["sections"]),
            "lines": len(lines),
            "est_seconds": estimate_seconds(lines),
        })
    return items


def estimate_seconds(lines: list) -> float:
    return sum(len(l) for l in lines) / CHARS_PER_SECOND
