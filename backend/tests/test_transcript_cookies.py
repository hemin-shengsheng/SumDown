"""cookies.txt 解析（不写真实 Cookie）。"""

from pathlib import Path

from app.transcript_cookies import bilibili_cookie_header_from_file


def test_missing_file_returns_none(tmp_path: Path) -> None:
    assert bilibili_cookie_header_from_file(str(tmp_path / "nope.txt")) is None


def test_netscape_parses_bilibili_domain(tmp_path: Path) -> None:
    p = tmp_path / "cookies.txt"
    p.write_text(
        "# Netscape HTTP Cookie File\n"
        ".bilibili.com\tTRUE\t/\tFALSE\t0\tSESSDATA\tfake_value_for_test\n",
        encoding="utf-8",
    )
    h = bilibili_cookie_header_from_file(str(p))
    assert h is not None
    assert "SESSDATA=fake_value_for_test" in h
