"""B2 契约:视觉规划生成/解析降级、storyboard 落地率、codegen 覆盖率、
事件驱动采样、知识正确性(静/动分离+confidence 闸门)。

设计:docs/superpowers/specs/2026-11-26-visual-semantic-quality-design.md §B2。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

AGENT_SRC = (Path(__file__).resolve().parent.parent.parent / "src" / "agent.py").read_text(encoding="utf-8")

PLAN_LINE = {
    "entities": [{"name": "客户端", "role": "client"}, {"name": "服务器", "role": "server"}],
    "relation": "客户端->服务器",
    "action": {"verb": "发送", "from": "客户端", "to": "服务器"},
    "shot_type": "data_movement",
    "expected_visual": "数据包沿箭头从客户端(左)移动到服务器(右)",
    "tech_facts": ["请求方向必须从客户端指向服务器"],
}


def test_parse_plan_bare_and_fenced():
    from vision_plan import parse_plan_response
    import json
    payload = {"sections": [{"id": "section_1", "lines": [PLAN_LINE, PLAN_LINE]}]}
    got = parse_plan_response(json.dumps(payload, ensure_ascii=False), {"section_1": 2})
    assert got and len(got["section_1"]) == 2
    fenced = "分析如下:\n```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"
    assert parse_plan_response(fenced, {"section_1": 2}) is not None


def test_parse_plan_garbage_returns_none():
    from vision_plan import parse_plan_response
    assert parse_plan_response("完全是散文没有 JSON", {"section_1": 2}) is None
    assert parse_plan_response("{\"sections\": []}", {"section_1": 2}) is None   # 空规划=无效


def test_landing_rate():
    from vision_plan import storyboard_landing_rate
    good = ["客户端位于左侧,数据包沿箭头移动到右侧服务器,服务器边框高亮",
            "Animation step 2: 展示队列结构"]          # 第2行无规划,不计入
    plans = {"section_1": [PLAN_LINE, None]}
    assert storyboard_landing_rate(good, plans, "section_1") == 1.0
    bad = ["画面出现一些图形和文字,整体说明流程"]
    assert storyboard_landing_rate(bad, {"section_1": [PLAN_LINE]}, "section_1") == 0.0


def test_code_entity_coverage():
    from vision_plan import code_entity_coverage
    code = "# === Animation for Lecture Line 1 ===\nText('客户端').shift(LEFT)\nArrow(...)\nText('服务器')"
    assert code_entity_coverage(code, {"section_1": [PLAN_LINE]}, "section_1") == 1.0
    assert code_entity_coverage("class A: pass", {"section_1": [PLAN_LINE]}, "section_1") == 0.0


def test_event_driven_sample_times():
    from vision_plan import semantic_sample_times
    lf = [30, 30, 30]
    shot = ["data_movement", "static_explanation", "multi_step_process"]
    times = semantic_sample_times(lf, shot, duration_s=6.0, fps=15)
    assert len(times[0]) == 3          # 动态行:动作前/中/后
    assert len(times[1]) == 1          # 静态行:末态单帧
    assert len(times[2]) == 3
    assert all(t[0] < t[-1] for t in times if len(t) > 1)


def test_semantic_prompt_carries_plan_and_gates():
    from prompts.stage4_semantic import get_prompt4_semantic
    p = get_prompt4_semantic(["客户端发送请求"], base=0, plans=[PLAN_LINE])
    assert "数据包沿箭头从客户端" in p            # expected_visual 注入
    assert "relation_ok" in p and "confidence" in p   # 静态关系判定字段
    p2 = get_prompt4_semantic(["客户端发送请求"], base=0)
    assert "relation_ok" in p2                     # 无规划时字段仍稳定(全 true 视为不适用)


def test_agent_wiring_contracts():
    assert "_generate_vision_plan" in AGENT_SRC and "vision_plan.json" in AGENT_SRC
    assert "storyboard_landing_rate" in AGENT_SRC          # 落地率证明接线
    assert "code_entity_coverage" in AGENT_SRC             # codegen 覆盖率接线
    assert "needs_review" in AGENT_SRC                     # 低置信转人工
    assert "semantic_sample_times" in AGENT_SRC            # 事件驱动采样接线
