import json

from fastapi.testclient import TestClient

import psp_mock
from main import create_app


def make_client(tmp_path):
    app = create_app(tmp_path / "test.sqlite3")
    return TestClient(app)


def test_health_and_vite_cors_preflight(tmp_path):
    with make_client(tmp_path) as client:
        assert client.get("/health").json() == {"ok": True}
        for origin in ("http://localhost:3001", "http://localhost:5173"):
            response = client.options(
                "/api/user/me",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert response.status_code == 200
            assert response.headers["access-control-allow-origin"] == origin


def test_fetch_user_and_transactions(tmp_path):
    with make_client(tmp_path) as client:
        user = client.get("/api/user/me")
        assert user.status_code == 200
        assert user.json()["name"] == "Ramesh Kumar"
        assert user.json()["wallet_balance"] == 48000
        assert len([m for m in user.json()["mandates"] if m["status"] == "active"]) == 2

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
