from app.bilibili_danmaku import bucket_rows_to_segments, parse_danmaku_xml_to_rows


def test_parse_danmaku_xml_minimal() -> None:
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<i>
<d p="1.5,1,25,16777215,0,0,0,0">第一句</d>
<d p="3.0,1,25,16777215,0,0,0,0">第二句</d>
</i>""".encode("utf-8")
    rows = parse_danmaku_xml_to_rows(xml)
    assert len(rows) == 2
    assert rows[0][0] == 1.5


def test_bucket_merge() -> None:
    rows = [(1.0, "a"), (2.0, "b"), (20.0, "c")]
    segs = bucket_rows_to_segments(rows, window_sec=10.0)
    assert len(segs) >= 1
    assert "a" in segs[0]["text"]
