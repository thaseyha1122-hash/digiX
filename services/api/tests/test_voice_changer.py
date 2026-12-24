import os
import subprocess
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DIGIX_DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["DIGIX_JWT_SECRET"] = "test-secret-key-for-digix-voice-changer"

from app.main import app  # noqa: E402
from app.services.media_engine import resolve_ffmpeg_bin  # noqa: E402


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
            "email": "voicechanger@digitxtechnology.com",
            "password": "StrongPassword123!",
            "full_name": "Voice Changer Tester",
        },
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def _make_sample_mp4(path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    assert ffmpeg is not None
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
        capture_output=True,
    )


def test_voice_changer_capabilities(client: TestClient, auth_headers: dict[str, str]):
    res = client.get("/api/v1/voice-changer/capabilities", headers=auth_headers)
    assert res.status_code == 200
    body = res.json()
    preset_ids = [p["id"] for p in body["presets"]]
    assert preset_ids == ["male", "female", "deep", "narrator"]
    assert body["allowed_extensions"] == [".mp3", ".mp4", ".wav"]
    assert body["daily_limit_conversions"] == 15

    providers = {p["provider_id"]: p for p in body["providers"]}
    assert providers["local_ffmpeg"]["is_available"] is True
    assert providers["local_ffmpeg"]["supported_languages"] == ["en", "km"]
    assert providers["local_rvc"]["is_available"] is False
    assert providers["elevenlabs_sts"]["is_available"] is False
    assert providers["elevenlabs_sts"]["supported_languages"] == ["en"]


def test_voice_changer_upload_rejects_invalid_extension(client: TestClient, auth_headers: dict[str, str]):
    res = client.post(
        "/api/v1/voice-changer/upload",
        files={"file": ("malware.exe", b"not-audio", "application/octet-stream")},
        headers=auth_headers,
    )
    assert res.status_code == 400
    assert "Only MP3, WAV, and MP4" in res.json()["detail"]


def test_voice_changer_mp4_upload_convert_and_replace_audio(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
):
    sample_mp4 = tmp_path / "sample.mp4"
    _make_sample_mp4(sample_mp4)

    with sample_mp4.open("rb") as fh:
        up = client.post(
            "/api/v1/voice-changer/upload",
            files={"file": ("sample.mp4", fh, "video/mp4")},
            headers=auth_headers,
        )
    assert up.status_code == 201
    up_body = up.json()
    source_id = up_body["source_asset"]["id"]
    assert up_body["source_asset"]["category"] == "video"
    assert up_body["preview_audio_asset"]["name"].endswith("_extracted.wav")

    # Reject missing authorization confirmation
    bad = client.post(
        "/api/v1/voice-changer/convert",
        json={
            "source_asset_id": source_id,
            "provider_id": "local_ffmpeg",
            "preset": "deep",
            "language": "km",
            "speed": 1.0,
            "pitch_semitones": 0.0,
            "emotion": "neutral",
            "output_format": "mp3",
            "replace_video_audio": True,
            "authorization_confirmed": False,
        },
        headers=auth_headers,
    )
    assert bad.status_code == 400

    # Run real FFmpeg voice conversion + video audio replacement
    start = client.post(
        "/api/v1/voice-changer/convert",
        json={
            "source_asset_id": source_id,
            "provider_id": "local_ffmpeg",
            "preset": "deep",
            "language": "km",
            "speed": 1.05,
            "pitch_semitones": -1.0,
            "emotion": "neutral",
            "output_format": "mp3",
            "replace_video_audio": True,
            "authorization_confirmed": True,
        },
        headers=auth_headers,
    )
    assert start.status_code == 202
    job_id = start.json()["job_id"]

    final_state = None
    for _ in range(40):
        poll = client.get(f"/api/v1/voice-changer/jobs/{job_id}", headers=auth_headers)
        assert poll.status_code == 200
        final_state = poll.json()
        if final_state["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.1)

    assert final_state is not None
    assert final_state["status"] == "COMPLETED", final_state.get("error_message")
    assert final_state["progress"] == 100
    assert final_state["original_audio_asset"] is not None
    assert final_state["converted_audio_asset"]["name"].endswith("_deep.mp3")
    assert final_state["output_video_asset"]["name"].endswith("_deep.mp4")


def test_multi_speaker_detection_and_mp4_output(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
):
    ffmpeg = resolve_ffmpeg_bin()
    assert ffmpeg is not None
    two_speaker_wav = tmp_path / "two_speakers.wav"
    # 0.7s @ 120 Hz (male range) + 0.5s silence + 0.7s @ 220 Hz (female range)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=120:duration=0.7",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=16000:cl=mono:d=0.5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=220:duration=0.7",
            "-filter_complex",
            "[0:a][1:a][2:a]concat=n=3:v=0:a=1[outa]",
            "-map",
            "[outa]",
            str(two_speaker_wav),
        ],
        check=True,
        capture_output=True,
    )

    with two_speaker_wav.open("rb") as fh:
        up = client.post(
            "/api/v1/voice-changer/upload",
            files={"file": ("two_speakers.wav", fh, "audio/wav")},
            headers=auth_headers,
        )
    assert up.status_code == 201
    source_id = up.json()["source_asset"]["id"]

    det = client.post(
        "/api/v1/voice-changer/detect-speakers",
        json={"source_asset_id": source_id},
        headers=auth_headers,
    )
    assert det.status_code == 200
    det_body = det.json()
    assert len(det_body["speakers"]) == 2
    assert len(det_body["segments"]) >= 2

    start = client.post(
        "/api/v1/voice-changer/convert",
        json={
            "source_asset_id": source_id,
            "provider_id": "local_ffmpeg",
            "preset": "narrator",
            "language": "en",
            "speed": 1.0,
            "pitch_semitones": 0.0,
            "emotion": "neutral",
            "output_format": "mp4",
            "replace_video_audio": False,
            "authorization_confirmed": True,
            "speaker_segments": [
                {
                    "start_secs": seg["start_secs"],
                    "end_secs": seg["end_secs"],
                    "preset": "deep" if seg["suggested_gender"] == "male" else "keep_original",
                }
                for seg in det_body["segments"]
            ],
        },
        headers=auth_headers,
    )
    assert start.status_code == 202
    job_id = start.json()["job_id"]

    final_state = None
    for _ in range(40):
        poll = client.get(f"/api/v1/voice-changer/jobs/{job_id}", headers=auth_headers)
        assert poll.status_code == 200
        final_state = poll.json()
        if final_state["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.1)

    assert final_state is not None
    assert final_state["status"] == "COMPLETED", final_state.get("error_message")
    assert final_state["output_video_asset"] is not None
    assert final_state["output_video_asset"]["name"].endswith(".mp4")
