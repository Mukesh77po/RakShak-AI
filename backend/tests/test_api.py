import json
import sqlite3

from fastapi.testclient import TestClient

import psp_mock
from database import Database
from daily_scam_reminder import DailyBriefingProviderError
from main import create_app


def make_client(tmp_path):
    app = create_app(tmp_path / "test.sqlite3")
    return TestClient(app)


class FakeDailyBriefingService:
    def __init__(self):
        self.calls = []
        self.briefing = {
            "language": "kn-IN",
            "alert_text": "ಎಚ್ಚರಿಕೆ. PIN ಹಂಚಬೇಡಿ.",
            "audio_base64": "c2FtcGxl",
            "audio_mime_type": "audio/mpeg",
            "headlines": [
                {
                    "title": "ಸುದ್ದಿ",
                    "snippet": "ಮಾದರಿ ಸುದ್ದಿ.",
                    "link": "https://news.example/scam",
                    "source": "Example",
                    "date": "1 hour ago",
                }
            ],
            "generated_at": "2026-12-19T04:00:00+00:00",
            "source": "serpapi_google_news",
        }

    def generate(self, lang):
        self.calls.append(lang)
        return {**self.briefing, "language": lang}

    def latest(self, lang):
        return self.briefing if lang == self.briefing["language"] else None


class FailingDailyBriefingService:
    def generate(self, lang):
        raise DailyBriefingProviderError(
            "Sarvam speech request failed (HTTP 401, code=unauthorized)"
        )

    def latest(self, lang):
        return None


def test_health_and_vite_cors_preflight(tmp_path):
    with make_client(tmp_path) as client:
        assert client.get("/health").json() == {"ok": True}
        for origin in (
            "http://localhost:3001",
            "http://localhost:5173",
            "http://localhost:3000",
            "http://127.0.0.1:4173",
        ):
            response = client.options(
                "/api/user/me",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin


def test_daily_briefing_generate_and_latest_routes(tmp_path):
    service = FakeDailyBriefingService()
    app = create_app(
        tmp_path / "briefing-api.sqlite3",
        daily_briefing_service=service,
    )
    with TestClient(app) as client:
        generated = client.post("/api/daily-briefing", json={"lang": "kn-IN"})
        latest = client.get("/api/daily-briefing?lang=kn-IN")
        not_generated = client.get("/api/daily-briefing?lang=ta-IN")

    assert generated.status_code == 200
    assert generated.json()["audio_mime_type"] == "audio/mpeg"
    assert generated.json()["headlines"][0]["link"] == "https://news.example/scam"
    assert latest.json()["available"] is True
    assert latest.json()["briefing"]["language"] == "kn-IN"
    assert not_generated.json() == {"available": False, "briefing": None}
    assert service.calls == ["kn-IN"]


def test_daily_briefing_route_returns_safe_provider_diagnostic(tmp_path):
    app = create_app(
        tmp_path / "briefing-error.sqlite3",
        daily_briefing_service=FailingDailyBriefingService(),
    )
    with TestClient(app) as client:
        response = client.post("/api/daily-briefing", json={"lang": "en-IN"})

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Sarvam speech request failed (HTTP 401, code=unauthorized)"
    )


def test_fetch_user_and_transactions(tmp_path):
    with make_client(tmp_path) as client:
        user = client.get("/api/user/me")
        assert user.status_code == 200
        assert user.json()["name"] == "Ramesh Kumar"
        assert user.json()["wallet_balance"] == 48000
        assert len([m for m in user.json()["mandates"] if m["status"] == "active"]) == 2
        assert {
            mandate["payee_vpa"]
            for mandate in user.json()["mandates"]
            if mandate["status"] == "active"
        } == {"electricity@okhdfcbank", "streamplus@okaxis"}

        response = client.get("/api/transactions?limit=25")
        assert response.status_code == 200
        transactions = response.json()
        assert len(transactions) == 25
        assert {tx["utr"] for tx in transactions if tx["category"] == "merchant_double_debit"} == {
            "UTR2026000004",
            "UTR2026000005"
        }
        assert sum(1 for tx in transactions if tx["amount"] == 2400) == 2
        assert any(tx["category"] == "fake_qr_collect" and tx["amount"] == 15000 for tx in transactions)
        assert any(tx["category"] == "screen_share_scam" and tx["amount"] == 12000 for tx in transactions)


def test_old_local_database_migrates_mandate_payee_vpas(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, lang TEXT NOT NULL,
                wallet_balance REAL NOT NULL
            );
            CREATE TABLE mandates (
                mandate_id TEXT PRIMARY KEY, merchant TEXT NOT NULL, amount REAL NOT NULL,
                frequency TEXT NOT NULL, status TEXT NOT NULL
            );
            INSERT INTO users VALUES (1, 'Ramesh Kumar', 'hi', 48000);
            INSERT INTO mandates VALUES ('MND-1001', 'Electricity Board', 1800, 'monthly', 'active');
            INSERT INTO mandates VALUES ('MND-1002', 'StreamPlus', 499, 'monthly', 'active');
            """
        )

    database = Database(db_path)
    database.initialize(seed=True)

    mandates = database.get_user()["mandates"]
    assert {item["payee_vpa"] for item in mandates} == {
        "electricity@okhdfcbank",
        "streamplus@okaxis",
    }


def test_freeze_persists_blocks_mock_transfer_and_records_event(tmp_path):
    with make_client(tmp_path) as client:
        database = client.app.state.database
        assert psp_mock.attempt_transfer(database.is_outgoing_frozen(), 100)["status"] == "approved"

        response = client.post("/api/actions/freeze", json={"session_id": "session-test"})
        assert response.status_code == 200
        assert response.json()["frozen"] is True
        assert psp_mock.attempt_transfer(database.is_outgoing_frozen(), 100)["status"] == "blocked"

        with database.connect() as connection:
            event = connection.execute(
                "SELECT session_id, action, ts FROM session_events"
            ).fetchone()
        assert event["session_id"] == database.session_key("session-test")
        assert event["action"] == "freeze_outgoing"
        assert event["ts"] == response.json()["ts"]


def test_revoke_mandates_and_record_event(tmp_path):
    with make_client(tmp_path) as client:
        response = client.post(
            "/api/actions/revoke-mandates", json={"session_id": "session-revoke"}
        )
        assert response.status_code == 200
        assert response.json()["revoked"] == ["MND-1001", "MND-1002"]

        user = client.get("/api/user/me").json()
        assert all(mandate["status"] == "revoked" for mandate in user["mandates"])

        database = client.app.state.database
        with database.connect() as connection:
            event = connection.execute(
                "SELECT session_id, action, details_json FROM session_events"
            ).fetchone()
        assert event["session_id"] == database.session_key("session-revoke")
        assert event["action"] == "revoke_mandates"
        assert json.loads(event["details_json"])["revoked_mandate_ids"] == response.json()["revoked"]
