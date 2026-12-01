# Opt in with STATSSERVICE_IMAGE_TESTS=1 after building both stats images.
import json
import os
import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("STATSSERVICE_IMAGE_TESTS") != "1",
    reason="Set STATSSERVICE_IMAGE_TESTS=1 to test disposable Docker containers",
)
ROOT = Path(__file__).resolve().parents[1]


def command(*args):
    result = subprocess.run(args, text=True, capture_output=True, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout.strip()


@pytest.fixture(scope="module")
def image_database():
    network = "stats314-" + secrets.token_hex(4)
    database = network + "-db"
    command("docker", "network", "create", network)
    try:
        command(
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            database,
            "--network",
            network,
            "--tmpfs",
            "/var/lib/postgresql/data",
            "-e",
            "POSTGRES_USER=statsservice",
            "-e",
            "POSTGRES_PASSWORD=password",
            "-e",
            "POSTGRES_DB=statsservice",
            "postgres:15",
        )
        command(
            "docker",
            "exec",
            database,
            "sh",
            "-ec",
            "until pg_isready -U statsservice; do sleep 1; done",
        )
        yield network, database
    finally:
        subprocess.run(["docker", "stop", "-t", "5", database], capture_output=True)
        subprocess.run(["docker", "network", "rm", network], capture_output=True)


def wait_http(base, path):
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(base + path, timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(1)
    raise AssertionError("Stats service did not become ready")


def api(base, token, method="GET", data=None):
    request = urllib.request.Request(
        base + "/api/v1/stats/",
        method=method,
        headers={"X-API-KEY": token, "Content-Type": "application/json"},
        data=json.dumps(data).encode(),
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, json.load(response)


def write_stats(base, token):
    payload = {
        "uuid": str(uuid.uuid4()),
        "anr": str(uuid.uuid4()),
        "type": "risk",
        "date": "2026-12-01",
        "data": {"label": "Risque 🔒"},
    }
    status, body = api(base, token, "POST", [payload])
    assert status == 201
    assert body["data"][0]["data"] == payload["data"]


def assert_stats_preserved(base, token):
    status, body = api(base, token, data={"type": "risk", "get_last": True})
    assert status == 200
    assert body["metadata"]["count"] == "1"
    assert body["data"][0]["data"]["label"] == "Risque 🔒"


def assert_browser_assets(base):
    for path in [
        "/static/npm_components/bootstrap/dist/css/bootstrap.min.css",
        "/static/npm_components/chart.js/dist/chart.umd.js",
    ]:
        with urllib.request.urlopen(base + path, timeout=10) as response:
            assert response.status == 200
            assert response.read(1)


def test_standalone_image_initialization_restart_and_recreation(image_database):
    network, database = image_database
    name = network + "-app"
    image = os.environ.get("STATSSERVICE_TEST_IMAGE", "monarc-stats-python314:local")
    args = [
        "docker",
        "run",
        "-d",
        "--name",
        name,
        "--network",
        network,
        "-p",
        "127.0.0.1::5000",
        "-e",
        "DB_HOSTNAME=" + database,
        "-e",
        "DB_PASSWORD=password",
        "-e",
        "ADMIN_TOKEN=image-test-token",
        image,
    ]
    try:
        for generation in range(2):
            command(*args)
            port = command("docker", "port", name, "5000/tcp").rsplit(":", 1)[1]
            base = "http://127.0.0.1:" + port
            wait_http(base, "/about.json")
            assert_browser_assets(base)
            assert command("docker", "exec", name, "python", "--version").startswith(
                "Python 3.14."
            )
            if generation == 0:
                write_stats(base, "image-test-token")
                started = time.monotonic()
                command("docker", "stop", "-t", "10", name)
                assert time.monotonic() - started < 10
                assert (
                    command("docker", "inspect", "-f", "{{.State.ExitCode}}", name)
                    == "0"
                )
                command("docker", "start", name)
                port = command("docker", "port", name, "5000/tcp").rsplit(":", 1)[1]
                base = "http://127.0.0.1:" + port
                wait_http(base, "/about.json")
            assert_stats_preserved(base, "image-test-token")
            command("docker", "rm", "-f", name)
    except Exception:
        print(command("docker", "logs", "--tail", "100", name))
        raise
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def test_ubuntu_image_bootstraps_updated_checkout(image_database, tmp_path):
    network, database = image_database
    name = network + "-dev"
    source = tmp_path / "stats-service"
    command("git", "clone", "--quiet", "--local", str(ROOT), str(source))
    # Include the working changes without altering the developer's checkout.
    paths = command(
        "git",
        "-C",
        str(ROOT),
        "ls-files",
        "--cached",
        "--others",
        "--exclude-standard",
        "-z",
    )
    for relative in paths.split("\0"):
        if relative and (ROOT / relative).is_file():
            target = source / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)
    command("docker", "exec", database, "createdb", "-U", "statsservice", "statsdev")
    image = os.environ.get(
        "STATSSERVICE_TEST_FO_IMAGE", "monarc-stats-ubuntu2604:local"
    )
    try:
        command(
            "docker",
            "run",
            "-d",
            "--name",
            name,
            "--network",
            network,
            "-p",
            "127.0.0.1::5005",
            "-v",
            str(source) + ":/var/www/stats-service",
            "-e",
            "STATS_HOST=0.0.0.0",
            "-e",
            "STATS_PORT=5005",
            "-e",
            "STATS_DB_HOST=" + database,
            "-e",
            "STATS_DB_NAME=statsdev",
            "-e",
            "STATS_DB_USER=statsservice",
            "-e",
            "STATS_DB_PASSWORD=password",
            "-e",
            "STATS_SECRET_KEY=disposable-image-test-secret",
            image,
        )
        port = command("docker", "port", name, "5005/tcp").rsplit(":", 1)[1]
        base = "http://127.0.0.1:" + port
        wait_http(base, "/health")
        assert_browser_assets(base)
        assert command(
            "docker", "exec", name, "poetry", "run", "python", "--version"
        ).startswith("Python 3.14.")
        token = command(
            "docker",
            "exec",
            database,
            "psql",
            "-U",
            "statsservice",
            "-d",
            "statsdev",
            "-Atc",
            "SELECT token FROM client WHERE name='admin_localhost'",
        )
        assert token
        write_stats(base, token)
        command("docker", "restart", "-t", "10", name)
        port = command("docker", "port", name, "5005/tcp").rsplit(":", 1)[1]
        base = "http://127.0.0.1:" + port
        wait_http(base, "/health")
        assert_stats_preserved(base, token)
    except Exception:
        print(command("docker", "logs", "--tail", "100", name))
        raise
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
