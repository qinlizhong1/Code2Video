"""Parse pipeline subprocess stdout lines into progress events.

Events feed the SSE stream consumed by the jobs page. Patterns are taken from
real runs of agent.py / postprocess_voice.py; lines that match nothing are noise.
"""

import re

_PATTERNS = [
    (
        re.compile(r"== Storyboard chunk \d+ done: (\d+)/(\d+) sections"),
        lambda m: {"type": "chunk", "done": int(m.group(1)), "total": int(m.group(2))},
    ),
    (
        re.compile(r"Debugging (section_\d+) \(attempt (\d+)/(\d+)\)"),
        lambda m: {
            "type": "section_debug",
            "section": m.group(1),
            "attempt": int(m.group(2)),
            "max": int(m.group(3)),
        },
    ),
    (
        re.compile(r"✅ .+ (section_\d+) finished"),
        lambda m: {"type": "section_done", "section": m.group(1)},
    ),
    (
        re.compile(r"✅ (section_\d+) video rendered successfully: (\S+)"),
        lambda m: {"type": "render_ok", "section": m.group(1), "path": m.group(2)},
    ),
    (
        re.compile(r"(section_\d+): 配音完成 \(([\d.]+)s\)"),
        lambda m: {"type": "voice_done", "section": m.group(1), "seconds": float(m.group(2))},
    ),
    (
        re.compile(r"🎉 Video generated success: (\S+)"),
        lambda m: {"type": "video_done", "path": m.group(1)},
    ),
    (
        re.compile(r"成片: (\S+) \(([\d.]+)s\)"),
        lambda m: {"type": "final_done", "path": m.group(1)},
    ),
]


def parse_line(line: str):
    """Return an event dict for a recognized pipeline log line, else None."""
    for pattern, handler in _PATTERNS:
        m = pattern.search(line)
        if m:
            return handler(m)
    return None
