from pathlib import Path

from app.ytdlp_service import (
    build_display_filename,
    build_format_selector,
    download_to_path,
    extract_metadata,
    resolve_merge_format,
    simplify_info,
)


class _FakeYDL:
    def __init__(self, opts: dict) -> None:
        self.opts = opts

    def __enter__(self) -> "_FakeYDL":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def extract_info(self, url: str, download: bool = False) -> dict:
        return {
            "id": "abc",
            "title": "Demo",
            "duration": 12,
            "webpage_url": url,
            "extractor": "demo",
            "formats": [
                {
                    "format_id": "18",
                    "ext": "mp4",
                    "resolution": "640x360",
                    "height": 360,
                    "vcodec": "h264",
                    "acodec": "aac",
                },
                {
                    "format_id": "meta-only",
                    "ext": "none",
                    "vcodec": "none",
                    "acodec": "none",
                },
            ],
        }

    def download(self, urls: list[str]) -> None:
        outtmpl = self.opts.get("outtmpl", "")
        path = Path(outtmpl.replace("%(ext)s", "mp4"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"demo")


def test_simplify_info_filters_meta_only() -> None:
    raw = {
        "id": "x",
        "title": "T",
        "formats": [
            {"format_id": "a", "vcodec": "h264", "acodec": "none"},
            {"format_id": "b", "vcodec": "none", "acodec": "none"},
        ],
    }
    s = simplify_info(raw)
    assert len(s["formats"]) == 1
    assert s["formats"][0]["format_id"] == "a"
    assert s["formats"][0]["video_only"] is True


def test_simplify_info_quality_tiers() -> None:
    raw = {
        "id": "x",
        "title": "T",
        "formats": [
            {"format_id": "v1", "vcodec": "h264", "acodec": "none", "height": 720},
            {"format_id": "v2", "vcodec": "h264", "acodec": "none", "height": 1080},
        ],
    }
    s = simplify_info(raw)
    ids = [t["id"] for t in s["quality_tiers"]]
    assert "best" in ids
    assert "1080" in ids
    assert "720" in ids


def test_simplify_info_picks_best_thumbnail() -> None:
    raw = {
        "id": "x",
        "title": "T",
        "thumbnails": [
            {"url": "https://example.com/small.jpg", "height": 120},
            {"url": "https://example.com/large.jpg", "height": 720},
        ],
        "formats": [],
    }
    s = simplify_info(raw)
    assert s["thumbnail"] == "https://example.com/large.jpg"


def test_resolve_merge_format_video_only_adds_audio() -> None:
    info = {
        "formats": [
            {"format_id": "100", "vcodec": "av01.0", "acodec": "none"},
        ]
    }
    assert resolve_merge_format("100", info) == "100+bestaudio/best"


def test_build_format_selector_merge_capped() -> None:
    fmt, merge = build_format_selector("merge", "720", {})
    assert merge is True
    assert "[height<=720]" in fmt


def test_build_format_selector_audio_only() -> None:
    fmt, merge = build_format_selector("audio_only", "best", {})
    assert merge is False
    assert "bestaudio" in fmt or "ba" in fmt


def test_build_display_filename_sanitizes() -> None:
    name = build_display_filename('a/b:c*d?e"f<g>|h', ".mp4", "fallback")
    assert "/" not in name
    assert "\\" not in name
    assert name.endswith(".mp4")


def test_extract_metadata_uses_factory() -> None:
    data = extract_metadata("https://example.com/v", ydl_factory=_FakeYDL)
    assert data["title"] == "Demo"
    assert any(f.get("format_id") == "18" for f in data["formats"])


def test_download_to_path_writes_file(tmp_path: Path) -> None:
    def factory(opts: dict) -> _FakeYDL:
        return _FakeYDL(opts)

    res = download_to_path("https://example.com/v", tmp_path, "job1", ydl_factory=factory)
    assert res.path.exists()
    assert res.path.read_bytes() == b"demo"
    assert res.display_filename.endswith(".mp4")


class _FakeYDLVideoOnly(_FakeYDL):
    def extract_info(self, url: str, download: bool = False) -> dict:
        return {
            "formats": [
                {"format_id": "200", "vcodec": "h264", "acodec": "none"},
            ]
        }

    def download(self, urls: list[str]) -> None:
        fmt = self.opts.get("format", "")
        assert "200+bestaudio" in fmt or "200+bestaudio/best" in fmt
        super().download(urls)


def test_download_to_path_merges_when_format_is_video_only(tmp_path: Path) -> None:
    def factory(opts: dict) -> _FakeYDLVideoOnly:
        return _FakeYDLVideoOnly(opts)

    res = download_to_path(
        "https://example.com/v",
        tmp_path,
        "job2",
        format_id="200",
        ydl_factory=factory,
    )
    assert res.path.exists()
