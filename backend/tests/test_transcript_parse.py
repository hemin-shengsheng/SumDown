"""字幕解析单测（不访问外网、不调用 LLM）。"""

from app.transcript_service import _parse_subtitle_json, _parse_vtt


def test_parse_bilibili_style_json() -> None:
    raw = {
        "body": [
            {"from": 1.0, "to": 3.5, "content": "你好"},
            {"from": 4.0, "to": 6.0, "content": "世界"},
        ]
    }
    segs = _parse_subtitle_json(raw)
    assert len(segs) == 2
    assert segs[0]["text"] == "你好"
    assert float(segs[0]["start"]) == 1.0


def test_parse_vtt_cues() -> None:
    text = """WEBVTT

00:00:01.000 --> 00:00:03.000
Hello world

00:00:04.500 --> 00:00:06.000
Second line
"""
    segs = _parse_vtt(text)
    assert len(segs) == 2
    assert "Hello world" in str(segs[0]["text"])
    assert float(segs[1]["start"]) >= 4.4
