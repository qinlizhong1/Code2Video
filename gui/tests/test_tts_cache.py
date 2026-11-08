import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import tts_cache


def _fake_synth_factory(counter: dict):
    from pydub import AudioSegment

    silence = AudioSegment.silent(duration=300, frame_rate=24000)

    def synth(text, voice, out_path):
        counter["calls"] += 1
        silence.export(out_path, format="mp3")
    return synth


def test_first_call_synthesizes_and_second_hits_cache(tmp_path):
    counter = {"calls": 0}
    synth = _fake_synth_factory(counter)
    p1 = tts_cache.synthesize("向量有大小和方向", "zh-CN-XiaoxiaoNeural", tmp_path, synth=synth)
    p2 = tts_cache.synthesize("向量有大小和方向", "zh-CN-XiaoxiaoNeural", tmp_path, synth=synth)
    assert p1 == p2 and p1.exists()
    assert counter["calls"] == 1


def test_different_voice_misses_cache(tmp_path):
    counter = {"calls": 0}
    synth = _fake_synth_factory(counter)
    tts_cache.synthesize("同一句话", "zh-CN-XiaoxiaoNeural", tmp_path, synth=synth)
    tts_cache.synthesize("同一句话", "zh-CN-YunxiNeural", tmp_path, synth=synth)
    assert counter["calls"] == 2


def test_postprocess_uses_shared_cache(tmp_path, monkeypatch):
    import postprocess_voice as pp

    # 预置共享缓存:"测试行" + 默认音色
    cache_dir = tmp_path / "tts_cache"
    cache_dir.mkdir()
    cached = tts_cache.synthesize("测试行", "zh-CN-XiaoxiaoNeural", cache_dir,
                                  synth=_fake_synth_factory({"calls": 0}))
    assert cached.exists()

    # 若 postprocess 触发真实合成则直接失败
    def _boom(text, out_path, voice):
        raise AssertionError("edge-tts should not be called on cache hit")

    monkeypatch.setattr(pp, "tts_line", _boom)
    work = tmp_path / "work"
    work.mkdir()
    wav, timeline, total_ms, _words = pp.build_section_audio(["测试行"], work, "zh-CN-XiaoxiaoNeural", cache_dir=cache_dir)
    assert wav.exists()
    assert total_ms > 0
    assert timeline == [(0, total_ms)]
