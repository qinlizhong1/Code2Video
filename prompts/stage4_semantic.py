def get_prompt4_semantic(lines: list) -> str:
    numbered = "\n".join(f"  第{i + 1}行: {line}" for i, line in enumerate(lines))
    return f"""你是教学视频质量审查员。下面是一部教学视频某一节的讲稿(按播放顺序)和该节的等间隔抽帧截图(帧的顺序与讲稿行顺序对应)。

讲稿:
{numbered}

任务:逐帧判断「该帧画面是否在可视化对应讲稿行的语义」(例如讲稿说箭头/向量,画面是否出现箭头;说相加,是否有合成过程;说数字/标签,是否有对应文本)。忽略美术质量,只看语义。

只输出 JSON,不要其它文字:
{{
  "matches": [true/false, ...],  // 与讲稿行一一对应
  "issues": ["", ...]            // matches 为 false 的行给一句话问题说明,其余留空
}}"""
