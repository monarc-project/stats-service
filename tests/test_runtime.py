import json
import re
import uuid
from datetime import date
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import pytest
from flask_babel import get_locale

from statsservice.models import Client
from statsservice.models import Stats


@pytest.mark.parametrize(
    "language,expected", [("fr", "fr"), ("en", "en"), ("de", "en")]
)
def test_locale_selection(app, language, expected):
    with app.test_request_context(headers={"Accept-Language": language}):
        assert str(get_locale()) == expected


@pytest.mark.parametrize("path", ["/", "/about.json", "/api/v1/swagger.json"])
def test_public_endpoints(app, session, path):
    response = app.test_client().get(path)
    assert response.status_code == 200


@pytest.mark.parametrize("prefix", ["", "/dashboard"])
def test_evolution_uses_request_routes(app, session, monkeypatch, prefix):
    monkeypatch.setitem(app.config, "INSTANCE_URL", "http://localhost:5005")
    response = app.test_client().get(
        "/evolution",
        base_url="http://localhost:5105",
        environ_overrides={"SCRIPT_NAME": prefix},
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for kind, processor in [
        ("threats", "threat_average_on_date"),
        ("vulnerabilities", "vulnerability_average_on_date"),
    ]:
        url = json.loads(re.search(rf'{kind}: ("[^"]+")', html).group(1))
        parsed = urlsplit(url)
        assert parsed.scheme == parsed.netloc == ""
        assert parsed.path == f"{prefix}/stats/{kind}.json"
        assert parse_qs(parsed.query) == {"processor": [processor], "days": ["180"]}


@pytest.mark.parametrize(
    "kind,processor",
    [
        ("threats", "threat_average_on_date"),
        ("vulnerabilities", "vulnerability_average_on_date"),
    ],
)
def test_empty_evolution_statistics(app, session, kind, processor):
    response = app.test_client().get(
        f"/stats/{kind}.json", query_string={"processor": processor, "days": 180}
    )
    assert response.status_code == 200
    assert response.json == []


@pytest.mark.parametrize("token,status", [(None, 401), ("invalid", 403)])
def test_api_rejects_missing_or_invalid_tokens(app, session, token, status):
    headers = {"X-API-KEY": token} if token else {}
    response = app.test_client().get("/api/v1/client/me", headers=headers)
    assert response.status_code == status


def test_statistics_round_trip_and_client_isolation(app, session):
    first = Client(name="First", token="first-token")
    second = Client(name="Second", token="second-token")
    session.add_all([first, second])
    session.commit()
    headers = {"X-API-KEY": first.token, "User-Agent": "MONARC/2.14.3"}
    payload = {
        "uuid": str(uuid.uuid4()),
        "anr": str(uuid.uuid4()),
        "type": "risk",
        "date": date.today().isoformat(),
        "data": {"label": "Risque élevé 🔒", "count": 3},
    }
    client = app.test_client()
    response = client.post("/api/v1/stats/", headers=headers, json=[payload])
    assert response.status_code == 201
    assert response.json["metadata"]["count"] == "1"
    response = client.get(
        "/api/v1/stats/", headers=headers, json={"type": "risk", "get_last": True}
    )
    assert response.status_code == 200
    assert response.json["data"][0]["data"] == payload["data"]
    response = app.test_client().get(
        "/api/v1/stats/",
        headers={"X-API-KEY": second.token},
        json={"type": "risk", "get_last": True},
    )
    assert response.status_code == 200
    assert response.json["metadata"]["count"] == "0"


def test_client_creation_cli(app, session):
    result = app.test_cli_runner().invoke(
        args=["client_create", "--name", "CLI", "--role", "admin"]
    )
    assert result.exit_code == 0
    client = Client.query.filter_by(name="CLI").one()
    assert client.is_admin()
    assert client.token


def test_processed_risk_averages(app, session):
    client = Client(name="Processing", token="processor-token")
    session.add(client)
    session.flush()
    for value in [2, 4]:
        session.add(
            Stats(
                anr=uuid.uuid4(),
                type="risk",
                date=date.today(),
                client_id=client.id,
                data={
                    "risks": {
                        "current": {
                            "informational": [{"level": "Low risks", "value": value}],
                            "operational": [],
                        }
                    }
                },
            )
        )
    session.commit()
    response = app.test_client().get(
        "/api/v1/stats/processed/",
        headers={"X-API-KEY": client.token},
        json={"type": "risk", "processor": "risk_averages"},
    )
    assert response.status_code == 200
    assert response.json["data"]["current"]["informational"]["Low risks"] == 3
