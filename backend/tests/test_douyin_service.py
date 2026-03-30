import pytest

from app.douyin_service import extract_video_id, is_douyin_url


def test_is_douyin_url() -> None:
    assert is_douyin_url("https://v.douyin.com/nFi7biyW958/")
    assert is_douyin_url("https://www.douyin.com/video/7615452906074098971?previous_page=web_code_link")
    assert is_douyin_url("https://www.iesdouyin.com/share/video/7615452906074098971/")
    assert not is_douyin_url("https://example.com/video/7615452906074098971")


def test_extract_video_id_from_path() -> None:
    url = "https://www.douyin.com/video/7615452906074098971?previous_page=web_code_link"
    assert extract_video_id(url) == "7615452906074098971"

    url = "https://www.douyin.com/note/7615452906074098971/"
    assert extract_video_id(url) == "7615452906074098971"

    url = "https://www.douyin.com/7615452906074098971"
    assert extract_video_id(url) == "7615452906074098971"


def test_extract_video_id_from_query() -> None:
    url = "https://www.douyin.com/?aweme_id=7615452906074098971"
    assert extract_video_id(url) == "7615452906074098971"

