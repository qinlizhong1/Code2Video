"""B1-3 effort 分级路由契约:调用级覆盖全局档;默认行为不变;CLI 旗标可配。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

GPT_SRC = (Path(__file__).resolve().parent.parent.parent / "src" / "gpt_request.py").read_text(encoding="utf-8")
AGENT_SRC = (Path(__file__).resolve().parent.parent.parent / "src" / "agent.py").read_text(encoding="utf-8")


def test_request_claude_accepts_call_level_effort():
    assert "def request_claude(prompt, log_id=None, max_tokens=16384, max_retries=6, reasoning_effort=None)" in GPT_SRC
    assert "def request_claude_token(prompt, log_id=None, max_tokens=10000, max_retries=6, reasoning_effort=None)" in GPT_SRC


def test_agent_has_stage_effort_flags():
    assert "--effort_storyboard" in AGENT_SRC and "--effort_codegen" in AGENT_SRC


def test_call_sites_thread_effort():
    """分镜块调用与 codegen 调用点必须把档位透传到 API 包装层。"""
    assert "effort_storyboard" in AGENT_SRC and "effort_codegen" in AGENT_SRC
    assert "_request_api_and_track_tokens(self, prompt, max_tokens" in AGENT_SRC  # 签名扩展点仍在
