"""Per-line TTS cache shared by the GUI preview and postprocess_voice.

Key = sha256(text+voice)[:16]; postprocess_voice.py computes the identical key
so mp3s synthesized in the editor are reused when voicing the final video.
"""

import asyncio
import hashlib
from pathlib import Path


def cache_path(text: str, voice: str, cache_dir: Path) -> Path:
    key = hashlib.sha256((text + voice).encode()).hexdigest()[:16]
    return Path(cache_dir) / f"{key}.mp3"


def _edge_tts_save(text: str, voice: str, out_path: str) -> None:
    async def _synth():
        import edge_tts
        await edge_tts.Communicate(text, voice).save(out_path)
    asyncio.run(_synth())


def synthesize(text: str, voice: str, cache_dir: Path, synth=_edge_tts_save) -> Path:
    path = cache_path(text, voice, cache_dir)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    synth(text, voice, str(path))
    return path
