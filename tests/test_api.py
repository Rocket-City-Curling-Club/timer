import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
from app import create_app
from timer.engine import Config

PASSCODE = "test-only-passcode"
HEADERS = {"Authorization": "Bearer " + PASSCODE}


@pytest.fixture
def app_factory(tmp_path, clock, timer_env):
    def make_app():
        return create_app(data_dir=tmp_path / "data", clock=clock)

    return make_app


@pytest.fixture
def client(app_factory, timer_env):
    timer_env.setenv("RCCC_TIMER_CONTROL_PASSCODE", PASSCODE)
    with TestClient(app_factory()) as test_client:
        yield test_client


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/control",
        "/display",
        "/panel",
        "/overlay",
        "/assets/stone.png",
        "/static/js/timer.js",
        "/api/health",
    ],
)
def test_read_only_pages(path, client):
    assert client.get(path).status_code == 200


def test_state_not_cached(client):
    assert client.get("/api/state").headers["cache-control"] == "no-store"


def test_presets_have_valid_structure(client):
    response = client.get("/api/presets")
    assert response.status_code == 200
    presets = response.json()
    assert isinstance(presets, list)

    ids = set()
    for preset in presets:
        assert isinstance(preset, dict)
        assert isinstance(preset["id"], str) and preset["id"].strip()
        assert isinstance(preset["name"], str) and preset["name"].strip()
        assert preset["id"] not in ids
        ids.add(preset["id"])
        config = Config.model_validate(preset["config"])
        assert config.model_dump() == preset["config"]


def test_preset_loading_from_temporary_yaml(client, tmp_path, monkeypatch):
    # Exercise real YAML loading without depending on RCCC's editable presets.
    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "test_draw_config.yaml").write_text(
        "countdown_min: 45\nmax_min: 60\n", encoding="utf-8"
    )
    # Static file mounts already exist; only change the root used by the preset endpoints.
    monkeypatch.setattr(app_module, "ROOT", tmp_path)

    response = client.get("/api/presets")
    assert response.status_code == 200
    presets = response.json()
    assert len(presets) == 1
    assert presets[0]["id"] == "test_draw_config"
    assert presets[0]["name"] == "Test Draw"
    assert presets[0]["config"] == Config(countdown_min=45, max_min=60).model_dump()

    result = client.post(
        "/api/start",
        headers=HEADERS,
        json={
            "revision": 0,
            "preset": "test_draw_config",
            "overrides": {"warning_min": 5},
        },
    )
    assert result.status_code == 200
    assert (
        result.json()["config"]
        == Config(countdown_min=45, max_min=60, warning_min=5).model_dump()
    )


def test_control_qr(client):
    response = client.get("/control-qr.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/auth", {}),
        ("/api/start", {"revision": 0, "preset": None}),
        ("/api/action", {"revision": 0, "action": "stop"}),
    ],
)
def test_passcode_required_for_all_mutations(path, payload, client):
    assert client.post(path, json=payload).status_code == 401
    assert (
        client.post(
            path, json=payload, headers={"Authorization": "Bearer incorrect"}
        ).status_code
        == 401
    )
    assert client.get("/api/state").json()["revision"] == 0


def test_authenticated_start_stop_and_conflict(client):
    assert client.get("/api/control-mode").json() == {"require_passcode": True}
    assert not client.get("/api/state").json()["local_only"]
    assert client.post("/api/auth", headers=HEADERS).status_code == 200

    start = {"revision": 0, "preset": None}
    result = client.post("/api/start", json=start, headers=HEADERS)
    assert result.status_code == 200
    assert result.json()["status"] == "running"
    assert client.post("/api/start", json=start, headers=HEADERS).status_code == 409
    action = {"revision": result.json()["revision"], "action": "stop"}
    assert client.post("/api/action", json=action, headers=HEADERS).status_code == 200
    assert client.get("/api/state").json()["status"] == "idle"


def test_generated_passcode_survives_restart(app_factory, tmp_path):
    first = app_factory()
    key_file = tmp_path / "data" / "control-key.txt"
    key = key_file.read_text().strip()
    assert len(key) >= 12
    second = app_factory()
    assert key_file.read_text().strip() == key
    for app in (first, second):
        with TestClient(app) as test_client:
            assert (
                test_client.post(
                    "/api/auth", headers={"Authorization": "Bearer " + key}
                ).status_code
                == 200
            )


@pytest.mark.parametrize(
    "overrides",
    [
        {"num_stones": 15},
        {"max_min": 80},
        {"countdown_min": 0},
        {"elapsed_min": 90},
        {"finished_hold_min": -1},
        {"elapsed_min_out_file": "/tmp/invalid"},
    ],
)
def test_validation_errors_do_not_change_state(overrides, client):
    response = client.post(
        "/api/start",
        headers=HEADERS,
        json={
            "revision": 0,
            "preset": None,
            "overrides": {"countdown_min": 90, "max_min": 90, **overrides},
        },
    )
    assert response.status_code == 422, response.text
    state = client.get("/api/state").json()
    assert state["status"] == "idle"
    assert state["revision"] == 0


def test_unknown_preset(client, monkeypatch, tmp_path):
    (tmp_path / "configs").mkdir()
    monkeypatch.setattr(app_module, "ROOT", tmp_path)
    response = client.post(
        "/api/start",
        headers=HEADERS,
        json={
            "revision": 0,
            "preset": "nonexistent",
        },
    )
    assert response.status_code == 404
    assert client.get("/api/state").json()["revision"] == 0


@pytest.mark.parametrize(
    "invalid_yaml",
    [
        "countdown_min: [\n",
        "countdown_min: -1\n",
    ],
    ids=["malformed-yaml", "invalid-config"],
)
def test_custom_start_ignores_invalid_preset(client, tmp_path, monkeypatch, invalid_yaml):
    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "broken_config.yaml").write_text(invalid_yaml, encoding="utf-8")
    monkeypatch.setattr(app_module, "ROOT", tmp_path)

    response = client.post(
        "/api/start",
        headers=HEADERS,
        json={
            "revision": 0,
            "preset": None,
            "overrides": {"countdown_min": 45, "max_min": 60},
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["preset"] == "Custom"
    assert result["status"] == "running"
    assert result["revision"] == 1
    assert result["config"] == Config(countdown_min=45, max_min=60).model_dump()

@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("RCCC_TIMER_REQUIRE_PASSCODE", "maybe"),
        ("RCCC_TIMER_CONTROL_PASSCODE", "short"),
    ],
)
def test_invalid_environment_configuration(variable, value, app_factory, timer_env):
    timer_env.setenv("RCCC_TIMER_REQUIRE_PASSCODE", "true")
    timer_env.setenv(variable, value)
    with pytest.raises(ValueError):
        app_factory()


@pytest.mark.parametrize(
    ("cidr", "client_ip", "server_ip", "permitted", "local"),
    [
        ("127.0.0.1/32", "127.0.0.1", "127.0.0.1", True, True),
        ("127.0.0.1/32", "192.168.1.22", "127.0.0.1", False, True),
        ("127.0.0.1/32", "127.0.0.1", "192.168.1.50", False, True),
        ("10.42.0.1/24", "10.42.0.10", "10.42.0.1", True, False),
        ("10.42.0.1/24", "192.168.1.22", "10.42.0.1", False, False),
        ("10.42.0.1/24", "10.42.0.10", "192.168.1.50", False, False),
        ("10.42.0.1/24", "192.168.1.22", "192.168.1.50", False, False),
    ],
)
def test_passwordless_mode(
    cidr, client_ip, server_ip, permitted, local, app_factory, timer_env, tmp_path
):
    timer_env.setenv("RCCC_TIMER_REQUIRE_PASSCODE", "false")
    timer_env.setenv("RCCC_TIMER_CONTROL_CIDR", cidr)
    app = app_factory()

    async def exercise():
        # Simulate the ASGI client/server addresses without configuring real network interfaces.
        transport = httpx.ASGITransport(app=app, client=(client_ip, 54321))
        async with httpx.AsyncClient(
            transport=transport, base_url=f"http://{server_ip}:5006"
        ) as test_client:
            expected = 200 if permitted else 403
            response = await test_client.get("/api/control-mode")
            assert response.status_code == expected
            if permitted:
                assert response.json() == {"require_passcode": False}
            assert (await test_client.post("/api/auth")).status_code == expected

            state = (await test_client.get("/api/state")).json()
            assert state["local_only"] is local
            revision = state["revision"]
            result = await test_client.post(
                "/api/start",
                json={
                    "revision": revision,
                    "preset": None,
                },
            )
            assert result.status_code == expected
            if permitted:
                revision = result.json()["revision"]
            result = await test_client.post(
                "/api/action",
                json={
                    "revision": revision,
                    "action": "stop",
                },
            )
            assert result.status_code == expected
            if not permitted:
                assert (await test_client.get("/api/state")).json()[
                    "revision"
                ] == revision
            assert (await test_client.get("/overlay")).status_code == 200

    asyncio.run(exercise())
    assert not (tmp_path / "data" / "control-key.txt").exists()
