"""Settings: API keys (src/api_config.json), TTS voice, subtitle style, defaults."""

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/api/settings", tags=["settings"])

DEFAULT_GUI_SETTINGS = {
    "tts_voice": "zh-CN-XiaoxiaoNeural",
    "subtitle": {"font": "PingFang SC", "size": 16, "margin": 18},
    "defaults": {"feedback": True, "max_fix_bug_tries": 10},
}


def _mask(key: str) -> str:
    if not key or key == "...":
        return ""
    return key[:8] + "*" * 6 if len(key) > 8 else "*" * len(key)


def ping_provider(name: str, config: dict) -> str:
    """1-token connectivity probe; returns 'ok' or 'err: <reason>'."""
    try:
        from openai import OpenAI

        if name == "deepseek":
            client = OpenAI(base_url=config.get("base_url", "https://api.deepseek.com"),
                            api_key=config.get("api_key", ""))
            client.chat.completions.create(model="deepseek-chat",
                                           messages=[{"role": "user", "content": "hi"}], max_tokens=1)
        else:  # zhipu
            client = OpenAI(base_url=config.get("base_url", "https://open.bigmodel.cn/api/paas/v4"),
                            api_key=config.get("api_key", ""))
            client.chat.completions.create(model="glm-4v-flash",
                                           messages=[{"role": "user", "content": "hi"}], max_tokens=1)
        return "ok"
    except Exception as e:
        return f"err: {str(e)[:120]}"


def _api_config_path(request: Request) -> Path:
    return Path(getattr(request.app.state, "api_config", None) or
                Path(__file__).resolve().parent.parent.parent / "src" / "api_config.json")


def _gui_settings_path(request: Request) -> Path:
    return Path(getattr(request.app.state, "gui_settings", None) or
                Path(__file__).resolve().parent.parent.parent / "src" / "gui_settings.json")


def _load_gui(request: Request) -> dict:
    p = _gui_settings_path(request)
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
    else:
        data = {}
    merged = json.loads(json.dumps(DEFAULT_GUI_SETTINGS))
    merged.update({k: v for k, v in data.items() if k != "keys"})
    return merged


@router.get("")
def get_settings(request: Request):
    cfg = json.loads(_api_config_path(request).read_text(encoding="utf-8"))
    return {
        "keys": {
            "claude": {"base_url": cfg.get("claude", {}).get("base_url", ""),
                       "api_key": _mask(cfg.get("claude", {}).get("api_key", ""))},
            "gemini": {"base_url": cfg.get("gemini", {}).get("base_url", ""),
                       "api_key": _mask(cfg.get("gemini", {}).get("api_key", "")),
                       "model": cfg.get("gemini", {}).get("model", "")},
        },
        **_load_gui(request),
    }


@router.put("")
def put_settings(request: Request, body: dict):
    # API keys: 只更新提交了非脱敏值的字段
    cfg_path = _api_config_path(request)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    for svc, fields in (body.get("keys") or {}).items():
        cfg.setdefault(svc, {})
        for k, v in fields.items():
            if k == "api_key" and ("*" in str(v) or not v):
                continue
            cfg[svc][k] = v
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    # GUI 设置
    gui = {k: v for k, v in body.items() if k != "keys"}
    if gui:
        p = _gui_settings_path(request)
        current = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        current.update(gui)
        p.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"saved": True}


@router.post("/test-keys")
def test_keys(request: Request):
    cfg = json.loads(_api_config_path(request).read_text(encoding="utf-8"))
    return {
        "deepseek": ping_provider("deepseek", cfg.get("claude", {})),
        "zhipu": ping_provider("zhipu", cfg.get("gemini", {})),
    }
