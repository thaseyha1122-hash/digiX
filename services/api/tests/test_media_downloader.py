import os
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DIGIX_DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["DIGIX_JWT_SECRET"] = "test-secret-key-for-digix-media-downloader"

from app.main import app  # noqa: E402
from app.services.media_downloader import (  # noqa: E402
    DownloadedMediaResult,
    DownloadProgress,
    ExtractedMediaInfo,
    MediaFormatOption,
    MediaNotFoundError,
    PrivateContentError,
    RestrictedDownloadError,
    UnsupportedUrlError,
    provider_registry,
)
from app.services.media_downloader.adapters import _map_ytdlp_error  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    try:
        os.unlink(_tmp_db.name)
    except OSError:
        pass


@pytest.fixture(scope="module")
def auth_headers(client: TestClient) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "downloader@digitxtechnology.com",
            "password": "StrongPassword123!",
            "full_name": "Downloader Tester",
        },
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


@pytest.mark.parametrize(
    ("url", "expected_platform"),
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube"),
        ("https://youtu.be/dQw4w9WgXcQ", "youtube"),
        ("https://www.tiktok.com/@creator/video/1234567890", "tiktok"),
        ("https://web.facebook.com/reel/2461555594377464?", "facebook"),
        ("https://fb.watch/abc123/", "facebook"),
        ("https://www.instagram.com/reel/C123456789/", "instagram"),
        ("https://x.com/user/status/1234567890", "x"),
        ("https://twitter.com/user/status/1234567890", "x"),
        ("https://vimeo.com/123456789", "vimeo"),
        ("https://cdn.example.com/assets/sample.mp4?token=xyz", "direct"),
        ("https://cdn.example.com/assets/track.mp3", "direct"),
    ],
)
def test_auto_detect_supported_platforms(url: str, expected_platform: str):
    adapter = provider_registry.detect(url)
    assert adapter.platform_id == expected_platform


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/video.mp4",
        "https://unsupported-site.example.org/watch/123",
        "https://example.com/not-a-media-page",
    ],
)
def test_reject_unsupported_urls(url: str):
    with pytest.raises(UnsupportedUrlError):
        provider_registry.detect(url)


def test_error_mapping_for_private_restricted_and_missing():
    priv = _map_ytdlp_error(Exception("ERROR: [facebook] This video is private. Sign in to view."), "Facebook")
    assert isinstance(priv, PrivateContentError)
    assert priv.status_code == 403

    drm = _map_ytdlp_error(Exception("ERROR: [youtube] This video is DRM protected."), "YouTube")
    assert isinstance(drm, RestrictedDownloadError)
    assert drm.status_code == 403

    geo = _map_ytdlp_error(Exception("ERROR: [vimeo] Video unavailable in your country."), "Vimeo")
    assert isinstance(geo, RestrictedDownloadError)
    assert geo.status_code == 403

    missing = _map_ytdlp_error(Exception("ERROR: [tiktok] HTTP Error 404: Not Found"), "TikTok")
    assert isinstance(missing, MediaNotFoundError)
    assert missing.status_code == 404


def test_inspect_url_endpoint_rejects_unsupported_website(client: TestClient, auth_headers: dict[str, str]):
    res = client.post(
        "/api/v1/media/inspect-url",
        json={"url": "https://unsupported-site.example.org/video/999"},
        headers=auth_headers,
    )
    assert res.status_code == 400
    assert "Unsupported website or URL" in res.json()["detail"]


def test_inspect_and_download_flow_with_progress(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
):
    adapter = provider_registry.detect("https://www.youtube.com/watch?v=test123")

    async def fake_extract_info(url: str) -> ExtractedMediaInfo:
        return ExtractedMediaInfo(
            url=url,
            platform="youtube",
            platform_label="YouTube",
            title="DigiX Sample Video",
            thumbnail_url="https://i.ytimg.com/vi/test123/hqdefault.jpg",
            duration_secs=125.0,
            uploader="DigiX Channel",
            formats=[
                MediaFormatOption(
                    format_id="mp4:1080",
                    label="1080p MP4 Video",
                    container="mp4",
                    media_type="video",
                    quality="1080p",
                    height=1080,
                ),
                MediaFormatOption(
                    format_id="mp3:192",
                    label="MP3 Audio (192 kbps)",
                    container="mp3",
                    media_type="audio",
                    quality="192kbps",
                ),
            ],
        )

    async def fake_download(
        url: str,
        format_id: str,
        output_dir: Path,
        filename: str | None = None,
        on_progress=None,
    ) -> DownloadedMediaResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        if on_progress:
            await on_progress(DownloadProgress(percent=45, stage="downloading", downloaded_bytes=450, total_bytes=1000))
            await on_progress(DownloadProgress(percent=95, stage="finalizing", downloaded_bytes=1000, total_bytes=1000))
        out = output_dir / "sample.mp4"
        out.write_bytes(b"fake-mp4-bytes")
        return DownloadedMediaResult(
            file_path=out,
            filename=filename or "DigiX Sample Video.mp4",
            category="video",
            mime_type="video/mp4",
            duration_secs=125.0,
            title="DigiX Sample Video",
        )

    monkeypatch.setattr(adapter, "extract_info", fake_extract_info)
    monkeypatch.setattr(adapter, "download", fake_download)

    inspect_res = client.post(
        "/api/v1/media/inspect-url",
        json={"url": "https://www.youtube.com/watch?v=test123"},
        headers=auth_headers,
    )
    assert inspect_res.status_code == 200
    body = inspect_res.json()
    assert body["platform"] == "youtube"
    assert body["title"] == "DigiX Sample Video"
    assert body["duration_secs"] == 125.0
    assert len(body["formats"]) == 2

    start_res = client.post(
        "/api/v1/media/download-url",
        json={"url": "https://www.youtube.com/watch?v=test123", "format_id": "mp4:1080"},
        headers=auth_headers,
    )
    assert start_res.status_code == 202
    job_id = start_res.json()["job_id"]

    final_state = None
    for _ in range(20):
        poll = client.get(f"/api/v1/media/download-jobs/{job_id}", headers=auth_headers)
        assert poll.status_code == 200
        final_state = poll.json()
        if final_state["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.05)

    assert final_state is not None
    assert final_state["status"] == "COMPLETED"
    assert final_state["progress"] == 100
    assert final_state["asset"] is not None
    assert final_state["asset"]["name"] == "DigiX Sample Video.mp4"
    assert final_state["asset"]["category"] == "video"
