"""CASES directory scanning for the library page."""

import json
import subprocess
from pathlib import Path


def _ffprobe_duration(path: Path) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        return float(out)
    except Exception:
        return None


def _find_final_video(case: Path) -> Path | None:
    finals = sorted(case.glob("*_voiced_subbed.mp4"))
    if finals:
        return finals[0]
    merged = sorted(case.glob("*.mp4"))
    return merged[0] if merged else None


def _find_section_video(case: Path, section_id: str) -> Path | None:
    scene = f"{section_id.title().replace('_', '')}Scene.mp4"
    for quality in ("480p15", "720p30", "1080p60"):
        p = case / "media" / "videos" / section_id / quality / scene
        if p.exists():
            return p
    return None


def list_cases(cases_root: Path) -> list:
    cases_root = Path(cases_root)
    if not cases_root.exists():
        return []
    items = []
    for prefix_dir in sorted(p for p in cases_root.iterdir() if p.is_dir()):
        for case in sorted(p for p in prefix_dir.iterdir() if p.is_dir()):
            item = {
                "prefix": prefix_dir.name,
                "dir_name": case.name,
                "path": str(case),
                "mtime": case.stat().st_mtime,
                "topic": case.name,
                "sections": 0,
                "final_video": None,
                "duration": None,
            }
            outline = case / "outline.json"
            if outline.exists():
                try:
                    item["topic"] = json.loads(outline.read_text(encoding="utf-8")).get("topic", case.name)
                except json.JSONDecodeError:
                    pass
            storyboard = case / "storyboard.json"
            if storyboard.exists():
                try:
                    item["sections"] = len(json.loads(storyboard.read_text(encoding="utf-8"))["sections"])
                except (json.JSONDecodeError, KeyError):
                    pass
            final = _find_final_video(case)
            if final:
                item["final_video"] = str(final)
                item["duration"] = _ffprobe_duration(final)
            items.append(item)
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items


def case_detail(case: Path) -> dict:
    case = Path(case)
    storyboard = json.loads((case / "storyboard.json").read_text(encoding="utf-8"))
    narration = {}
    ns = case / "narration_script.json"
    if ns.exists():
        for sec in json.loads(ns.read_text(encoding="utf-8"))["sections"]:
            narration[sec["id"]] = sec.get("lines", [])

    sections = []
    for sec in storyboard["sections"]:
        sections.append({
            "id": sec["id"],
            "title": sec["title"],
            "lines": narration.get(sec["id"]) or sec.get("lecture_lines", []),
            "video": str(_find_section_video(case, sec["id"])) if _find_section_video(case, sec["id"]) else None,
        })

    srts = sorted(case.glob("*.zh.srt"))
    final = _find_final_video(case)
    return {
        "path": str(case),
        "topic": json.loads((case / "outline.json").read_text(encoding="utf-8")).get("topic", case.name)
        if (case / "outline.json").exists() else case.name,
        "sections": sections,
        "srt": str(srts[0]) if srts else None,
        "final_video": str(final) if final else None,
        "duration": _ffprobe_duration(final) if final else None,
    }
