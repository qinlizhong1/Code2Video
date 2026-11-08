"""Library endpoints: case list/detail, media streaming (Range), Finder reveal."""

import subprocess
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

import cases as cases_mod

router = APIRouter(prefix="/api", tags=["cases"])


def _root(request: Request) -> Path:
    return Path(request.app.state.cases_root)


def _resolve_media(request: Request, rel: str) -> Path:
    root = _root(request).resolve()
    p = (root / rel).resolve()
    if not p.is_relative_to(root):
        raise HTTPException(status_code=403, detail="路径越界")
    if not p.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return p


@router.get("/cases")
def get_cases(request: Request):
    return cases_mod.list_cases(_root(request))


@router.get("/cases/detail")
def get_case_detail(request: Request, path: str):
    p = Path(path).resolve()
    if not p.is_relative_to(_root(request).resolve()):
        raise HTTPException(status_code=403, detail="路径越界")
    if not p.exists():
        raise HTTPException(status_code=404, detail="case 不存在")
    return cases_mod.case_detail(p)


@router.get("/cases/review")
def get_review_frames(request: Request, path: str, section: str):
    p = Path(path).resolve()
    if not p.is_relative_to(_root(request).resolve()):
        raise HTTPException(status_code=403, detail="路径越界")
    if not p.exists():
        raise HTTPException(status_code=404, detail="case 不存在")
    rows = cases_mod.extract_review_frames(p, section)
    if not rows:
        raise HTTPException(status_code=404, detail=f"未找到 {section} 的视频或讲稿行")
    return {"section": section, "rows": rows}


@router.get("/cases-media/{rel_path:path}")
def get_media(rel_path: str, request: Request):
    return FileResponse(_resolve_media(request, rel_path))


@router.post("/cases/reveal")
def reveal(request: Request, body: dict):
    p = Path(body["path"]).resolve()
    if not p.is_relative_to(_root(request).resolve()):
        raise HTTPException(status_code=403, detail="路径越界")
    subprocess.run(["open", "-R", str(p)])
    return {"revealed": str(p)}
