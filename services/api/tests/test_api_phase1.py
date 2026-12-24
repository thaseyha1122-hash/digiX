import os
import tempfile

import pytest
from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DIGIX_DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["DIGIX_JWT_SECRET"] = "test-secret-key-for-digix-unit-tests"

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    try:
        os.unlink(_tmp_db.name)
    except OSError:
        pass


def test_health(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "digix-ai-studio-api"


def test_auth_projects_providers_dashboard_flow(client: TestClient):
    # Register
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "creator@digitxtechnology.com",
            "password": "StrongPassword123!",
            "full_name": "DigiX Creator",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "creator@digitxtechnology.com",
            "password": "StrongPassword123!",
            "full_name": "Duplicate",
        },
    )
    assert dup.status_code == 409

    # Login
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "creator@digitxtechnology.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200

    # Bad login rejected
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "creator@digitxtechnology.com", "password": "wrong"},
    )
    assert bad.status_code == 401

    # Me
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["plan_code"] == "free"

    # Unauthenticated blocked
    unauth = client.get("/api/v1/projects")
    assert unauth.status_code == 401

    # Create project
    proj = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "title": "Episode 1 Khmer Dub",
            "description": "English to Khmer translation test",
            "project_type": "translation",
            "source_language": "en",
            "target_language": "km",
        },
    )
    assert proj.status_code == 201
    project_id = proj.json()["id"]

    # Update project
    upd = client.patch(
        f"/api/v1/projects/{project_id}",
        headers=headers,
        json={"status": "processing"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "processing"

    # Dashboard summary reflects created project
    dash = client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["total_projects"] == 1
    assert len(dash.json()["recent_projects"]) == 1

    # Providers: API key must never be returned in response
    prov = client.put(
        "/api/v1/providers/openai",
        headers=headers,
        json={"is_enabled": True, "api_key": "sk-secret-never-return-this"},
    )
    assert prov.status_code == 200
    prov_json = prov.json()
    assert prov_json["has_api_key"] is True
    assert prov_json["is_enabled"] is True
    assert "sk-secret-never-return-this" not in str(prov_json)
    assert "encrypted_secret" not in prov_json

    # Delete project
    dele = client.delete(f"/api/v1/projects/{project_id}", headers=headers)
    assert dele.status_code == 204

    # Voices & System capabilities
    voices = client.get("/api/v1/voice/voices", headers=headers)
    assert voices.status_code == 200
    assert any(v["short_name"] == "km-KH-SreymomNeural" for v in voices.json())

    caps = client.get("/api/v1/system/capabilities", headers=headers)
    assert caps.status_code == 200
    assert caps.json()["edge_tts_available"] is True

    # Test edge_tts provider connection
    test_edge = client.post("/api/v1/providers/edge_tts/test", headers=headers)
    assert test_edge.status_code == 200
    assert test_edge.json()["ok"] is True

    # Media upload & delete
    up = client.post(
        "/api/v1/media/upload",
        headers=headers,
        data={"category": "subtitle"},
        files={"file": ("sample.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHello\n", "text/plain")},
    )
    assert up.status_code == 201
    asset_id = up.json()["id"]
    assert up.json()["name"] == "sample.srt"

    del_media = client.delete(f"/api/v1/media/{asset_id}", headers=headers)
    assert del_media.status_code == 204


def test_ffmpeg_extract_and_render(client: TestClient):
    import subprocess
    from app.services.media_engine import resolve_ffmpeg_bin

    ffmpeg = resolve_ffmpeg_bin()
    assert ffmpeg is not None

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "media@digitxtechnology.com",
            "password": "StrongPassword123!",
            "full_name": "Media Tester",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp_vid:
        vid_path = tmp_vid.name

    try:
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
                "anullsrc=r=44100:cl=stereo",
                "-t",
                "1",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                vid_path,
            ],
            check=True,
            capture_output=True,
        )
        with open(vid_path, "rb") as f:
            up = client.post(
                "/api/v1/media/upload",
                headers=headers,
                data={"category": "video"},
                files={"file": ("sample.mp4", f.read(), "video/mp4")},
            )
        assert up.status_code == 201
        video_id = up.json()["id"]
        assert up.json()["duration_secs"] is not None

        # Extract MP3 audio using real FFmpeg
        ext = client.post(
            f"/api/v1/media/{video_id}/extract-audio",
            headers=headers,
            json={"audio_format": "mp3"},
        )
        assert ext.status_code == 200
        audio_id = ext.json()["id"]
        assert ext.json()["category"] == "audio"

        # Render / mux video + extracted audio
        rnd = client.post(
            "/api/v1/media/render-dub",
            headers=headers,
            json={"video_asset_id": video_id, "audio_asset_id": audio_id},
        )
        assert rnd.status_code == 202
        assert rnd.json()["job_type"] == "render"
    finally:
        if os.path.exists(vid_path):
            os.unlink(vid_path)


def test_glossary_crud(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "glossary@digitxtechnology.com",
            "password": "StrongPassword123!",
            "full_name": "Glossary Tester",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    created = client.post(
        "/api/v1/glossary",
        headers=headers,
        json={"source_term": "Studio", "target_term": "ស្ទូឌីយោ", "notes": "Brand term"},
    )
    assert created.status_code == 201
    term_id = created.json()["id"]

    listed = client.get("/api/v1/glossary", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    deleted = client.delete(f"/api/v1/glossary/{term_id}", headers=headers)
    assert deleted.status_code == 204


def test_voice_consent_workflows_editor_and_admin_rbac(client: TestClient):
    import subprocess
    from app.services.media_engine import resolve_ffmpeg_bin

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "fullsuite@digitxtechnology.com",
            "password": "StrongPassword123!",
            "full_name": "Full Suite Tester",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Voice consent enforcement
    bad_voice = client.post(
        "/api/v1/voice/profiles",
        headers=headers,
        json={
            "name": "Unauthorized Voice",
            "language": "km",
            "consent_confirmed": False,
            "consent_owner_name": "Nobody",
        },
    )
    assert bad_voice.status_code == 400

    good_voice = client.post(
        "/api/v1/voice/profiles",
        headers=headers,
        json={
            "name": "Authorized Narrator",
            "language": "km",
            "consent_confirmed": True,
            "consent_owner_name": "Sokha",
        },
    )
    assert good_voice.status_code == 201
    vp_id = good_voice.json()["id"]
    assert client.delete(f"/api/v1/voice/profiles/{vp_id}", headers=headers).status_code == 204

    # Workflow create, execute (no-op approval gate), delete
    wf = client.post(
        "/api/v1/workflows",
        headers=headers,
        json={"name": "Approval Check", "nodes": [{"type": "request_approval"}]},
    )
    assert wf.status_code == 201
    wf_id = wf.json()["id"]
    ex = client.post(f"/api/v1/workflows/{wf_id}/execute", headers=headers)
    assert ex.status_code == 200
    assert ex.json()["last_status"] == "COMPLETED"
    assert client.delete(f"/api/v1/workflows/{wf_id}", headers=headers).status_code == 204

    # Admin RBAC blocked for standard user
    adm = client.get("/api/v1/admin/overview", headers=headers)
    assert adm.status_code == 403

    # Video editor export + Audio studio normalize with real FFmpeg
    ffmpeg = resolve_ffmpeg_bin()
    assert ffmpeg is not None
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        vid_path = tmp.name
    try:
        subprocess.run(
            [
                ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-t", "1",
                "-c:v", "libx264", "-c:a", "aac", vid_path,
            ],
            check=True,
            capture_output=True,
        )
        with open(vid_path, "rb") as f:
            up = client.post(
                "/api/v1/media/upload",
                headers=headers,
                data={"category": "video"},
                files={"file": ("clip.mp4", f.read(), "video/mp4")},
            )
        assert up.status_code == 201
        vid_id = up.json()["id"]

        edited = client.post(
            "/api/v1/editor/export",
            headers=headers,
            json={"asset_id": vid_id, "aspect_ratio": "9:16", "speed": 1.0, "output_format": "mp4"},
        )
        assert edited.status_code == 200
        assert edited.json()["category"] == "export"

        aud = client.post(
            "/api/v1/audio/process",
            headers=headers,
            json={"asset_id": vid_id, "operation": "normalize", "output_format": "mp3"},
        )
        assert aud.status_code == 200
        assert aud.json()["category"] == "audio"
    finally:
        if os.path.exists(vid_path):
            os.unlink(vid_path)
