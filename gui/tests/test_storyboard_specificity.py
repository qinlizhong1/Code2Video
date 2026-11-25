"""B1-1 分镜具体度契约:裸展示动词确定性拦截 + prompt 八要素 + 生成流程接线。

kafka 实测痛点:animations 混有「展示XX」类无动词描述,下游 codegen 只能堆文字。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

AGENT_SRC = (Path(__file__).resolve().parent.parent.parent / "src" / "agent.py").read_text(encoding="utf-8")


def test_bare_display_animation_flagged():
    from storyboard_checks import animation_specificity_violations
    v = animation_specificity_violations(["展示客户端和服务器", "说明消息队列的作用"])
    assert len(v) == 2 and v[0]["idx"] == 0 and "动作" in v[0]["reason"]


def test_concrete_animation_passes():
    from storyboard_checks import animation_specificity_violations
    ok = [
        "客户端位于左侧,数据包沿箭头从左向右移动到服务器",
        "消息进入队列尾部并排列,消费者从队首取出",
        "高亮 B+ 树中被查找的路径,节点逐层展开",
    ]
    assert animation_specificity_violations(ok) == []


def test_too_short_flagged():
    from storyboard_checks import animation_specificity_violations
    v = animation_specificity_violations(["展示", "画图"])
    assert len(v) == 2


def test_display_with_action_verb_passes():
    """「展示」后跟真实动作不算裸展示——动词存在即具体。"""
    from storyboard_checks import animation_specificity_violations
    assert animation_specificity_violations(["展示数据包如何从生产者移动到消费者"]) == []


def test_step_prefix_stripped_before_checking():
    """真实分镜输出带 'Animation step N:' 前缀——剥前缀后裸展示必须照样检出(离线回归发现的实况)。"""
    from storyboard_checks import animation_specificity_violations
    v = animation_specificity_violations(["Animation step 1: 展示客户端和服务器", "Animation step 2: 说明消息队列"])
    assert len(v) == 2
    assert animation_specificity_violations(["Animation step 1: 在画面左侧创建蓝色矩形并向右移动到服务器"]) == []


def test_prompt_has_specificity_contract():
    from prompts.stage2 import get_prompt2_storyboard_from_script
    p = get_prompt2_storyboard_from_script("{}")
    assert "禁" in p and "动作动词" in p          # 禁词与动词要求入 prompt
    assert "空间" in p and "初始" in p             # 八要素(元素/空间/动作/状态)关键词


def test_storyboard_generation_wired():
    """_generate_script_storyboard 解析成功后必须跑校验,违规注入重试。"""
    assert "animation_specificity_violations" in AGENT_SRC
