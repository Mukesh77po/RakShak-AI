"""Small SQLite persistence layer. Audio and raw user utterances are never stored."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any, Iterator

from dotenv import load_dotenv


load_dotenv(Path(__file__).with_name(".env"))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Database:
    def __init__(self, path: str | Path | None = None):
        configured = path or os.getenv("RAKSHAK_DB_PATH")
        self.path = Path(configured) if configured else Path(__file__).with_name("rakshak.db")
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        # A shared connection keeps an in-memory database alive during tests.
        self._memory_connection = (
            sqlite3.connect(":memory:", check_same_thread=False)
            if str(self.path) == ":memory:"
            else None
        )
        if self._memory_connection:
            self._memory_connection.row_factory = sqlite3.Row

    def connect(self) -> sqlite3.Connection:
        connection = self._memory_connection or sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        """Commit/rollback and close per-operation file connections."""
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            if connection is not self._memory_connection:
                connection.close()

    def initialize(self, seed: bool = True) -> None:
        with self.session() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    name TEXT NOT NULL,
                    lang TEXT NOT NULL,
                    wallet_balance REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS mandates (
                    mandate_id TEXT PRIMARY KEY,
                    merchant TEXT NOT NULL,
                    amount REAL NOT NULL,
                    frequency TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payee_vpa TEXT
                );
                CREATE TABLE IF NOT EXISTS transactions (
                    utr TEXT PRIMARY KEY,
                    payee_vpa TEXT NOT NULL,
                    payee_name TEXT NOT NULL,
                    amount REAL NOT NULL,
                    ts TEXT NOT NULL,
                    status TEXT NOT NULL,
                    category TEXT NOT NULL,
                    is_first_time_payee INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS account_controls (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    outgoing_frozen INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS session_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    ts TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dossiers (
                    dossier_id TEXT PRIMARY KEY,
                    session_key TEXT NOT NULL UNIQUE,
                    udir_json TEXT NOT NULL,
                    cyber_report_json TEXT NOT NULL,
                    pdf_filename TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            connection.execute(
                "INSERT OR IGNORE INTO account_controls (id, outgoing_frozen) VALUES (1, 0)"
            )
            mandate_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(mandates)")
            }
            if "payee_vpa" not in mandate_columns:
                connection.execute("ALTER TABLE mandates ADD COLUMN payee_vpa TEXT")
            # Add deterministic demo mappings when upgrading an existing local seed DB.
            connection.execute(
                "UPDATE mandates SET payee_vpa = ? WHERE mandate_id = ? AND payee_vpa IS NULL",
                ("electricity@okhdfcbank", "MND-1001"),
            )
            connection.execute(
                "UPDATE mandates SET payee_vpa = ? WHERE mandate_id = ? AND payee_vpa IS NULL",
                ("streamplus@okaxis", "MND-1002"),
            )
        if seed:
            self.seed_if_empty()

    def seed_if_empty(self) -> None:
        with self.session() as connection:
            existing = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if existing:
                return

            connection.execute(
                "INSERT INTO users (id, name, lang, wallet_balance) VALUES (1, ?, ?, ?)",
                ("Ramesh Kumar", "hi", 48000),
            )
            connection.executemany(
                """INSERT INTO mandates
                   (mandate_id, merchant, amount, frequency, status, payee_vpa)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (
                        "MND-1001",
                        "Electricity Board",
                        1800,
                        "monthly",
                        "active",
                        "electricity@okhdfcbank",
                    ),
                    (
                        "MND-1002",
                        "StreamPlus",
                        499,
                        "monthly",
                        "active",
                        "streamplus@okaxis",
                    ),
                ],
            )

            now = datetime.now(timezone.utc)

            def tx(
                index: int,
                name: str,
                vpa: str,
                amount: float,
                days_ago: int,
                category: str,
                first_time: bool = False,
                minutes_ago: int = 0,
            ) -> tuple[Any, ...]:
                timestamp = (now - timedelta(days=days_ago, minutes=minutes_ago)).isoformat(
                    timespec="seconds"
                ).replace("+00:00", "Z")
                return (
                    f"UTR2026{index:06d}",
                    vpa,
                    name,
                    amount,
                    timestamp,
                    "success",
                    category,
                    int(first_time),
                )

            transactions = [
                # Required scenario transactions:
                tx(1, "Unknown QR Merchant", "collect-fast@okscam", 15000, 0, "fake_qr_collect", True, 8),
                tx(2, "Amit Verma", "amitv@okaxis", 12000, 1, "screen_share_scam", True),
                tx(3, "Wrong Number Transfer", "9876543210@okpaytm", 5000, 2, "accidental_transfer", True),
                tx(4, "FreshMart Store", "freshmart@okhdfcbank", 2400, 3, "merchant_double_debit", False, 2),
                tx(5, "FreshMart Store", "freshmart@okhdfcbank", 2400, 3, "merchant_double_debit", False),
                # Ordinary transaction history to bring the fixture to 25.
                tx(6, "City Gas", "citygas@okicici", 920, 4, "bill_payment"),
                tx(7, "Meena Sharma", "meena@okaxis", 750, 5, "upi_transfer"),
                tx(8, "Metro Transit", "metro@okhdfcbank", 220, 6, "merchant_purchase"),
                tx(9, "Grocery Corner", "grocery@okpaytm", 1630, 7, "merchant_purchase"),
                tx(10, "Airtel", "airtel@okaxis", 599, 8, "bill_payment"),
                tx(11, "Suresh Nair", "suresh@okicici", 2000, 9, "upi_transfer"),
                tx(12, "Pharmacy One", "pharmacy@okhdfcbank", 430, 10, "merchant_purchase"),
                tx(13, "Water Utility", "water@okaxis", 680, 11, "bill_payment"),
                tx(14, "Anita Rao", "anita@okpaytm", 1200, 12, "upi_transfer"),
                tx(15, "Book House", "books@okicici", 845, 13, "merchant_purchase"),
                tx(16, "DTH Services", "dth@okaxis", 350, 14, "bill_payment"),
                tx(17, "Ravi Electronics", "ravi.electronics@okhdfcbank", 3200, 15, "merchant_purchase"),
                tx(18, "Priya Menon", "priya@okicici", 900, 16, "upi_transfer"),
                tx(19, "Fuel Station 44", "fuel44@okaxis", 2100, 17, "merchant_purchase"),
                tx(20, "Internet Provider", "fiber@okhdfcbank", 999, 18, "bill_payment"),
                tx(21, "School Fees", "school@okicici", 6500, 19, "bill_payment"),
                tx(22, "Vegetable Market", "sabzi@okpaytm", 380, 20, "merchant_purchase"),
                tx(23, "Kiran Patel", "kiran@okaxis", 1500, 21, "upi_transfer"),
                tx(24, "Hospital Pharmacy", "meds@okhdfcbank", 1120, 22, "merchant_purchase"),
                tx(25, "Mobile Recharge", "recharge@okicici", 299, 23, "bill_payment"),
            ]
            connection.executemany(
                """INSERT INTO transactions
                   (utr, payee_vpa, payee_name, amount, ts, status, category, is_first_time_payee)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                transactions,
            )

    def get_user(self) -> dict[str, Any]:
        with self.session() as connection:
            user = connection.execute(
                "SELECT name, lang, wallet_balance FROM users WHERE id = 1"
            ).fetchone()
            mandates = connection.execute(
                """SELECT mandate_id, merchant, amount, frequency, status, payee_vpa
                   FROM mandates ORDER BY mandate_id"""
            ).fetchall()
        return {
            **dict(user),
            "mandates": [dict(mandate) for mandate in mandates],
        }

    def get_transactions(self, limit: int) -> list[dict[str, Any]]:
        with self.session() as connection:
            rows = connection.execute(
                """SELECT utr, payee_vpa, payee_name, amount, ts, status, category,
                          is_first_time_payee
                   FROM transactions ORDER BY ts DESC, utr DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        result = []
        for row in rows:
            transaction = dict(row)
            transaction["is_first_time_payee"] = bool(transaction["is_first_time_payee"])
            result.append(transaction)
        return result

    def get_transaction(self, utr: str) -> dict[str, Any] | None:
        """Fetch one exact UTR; never fabricate a transaction when it is absent."""
        with self.session() as connection:
            row = connection.execute(
                """SELECT utr, payee_vpa, payee_name, amount, ts, status, category,
                          is_first_time_payee
                   FROM transactions WHERE utr = ?""",
                (utr,),
            ).fetchone()
        if row is None:
            return None
        transaction = dict(row)
        transaction["is_first_time_payee"] = bool(transaction["is_first_time_payee"])
        return transaction

    def freeze_outgoing(self) -> None:
        with self.session() as connection:
            connection.execute("UPDATE account_controls SET outgoing_frozen = 1 WHERE id = 1")

    def is_outgoing_frozen(self) -> bool:
        with self.session() as connection:
            row = connection.execute(
                "SELECT outgoing_frozen FROM account_controls WHERE id = 1"
            ).fetchone()
        return bool(row and row["outgoing_frozen"])

    def revoke_active_mandates(self) -> list[str]:
        with self.session() as connection:
            rows = connection.execute(
                "SELECT mandate_id FROM mandates WHERE status = 'active' ORDER BY mandate_id"
            ).fetchall()
            revoked = [row["mandate_id"] for row in rows]
            connection.execute("UPDATE mandates SET status = 'revoked' WHERE status = 'active'")
        return revoked

    def record_event(self, session_id: str, action: str, details: dict[str, Any]) -> str:
        timestamp = utc_now()
        # The stable digest supports TTCF grouping without persisting a raw client-
        # supplied session identifier that could accidentally contain a phone number.
        session_key = self.session_key(session_id)
        with self.session() as connection:
            connection.execute(
                """INSERT INTO session_events (session_id, action, details_json, ts)
                   VALUES (?, ?, ?, ?)""",
                (session_key, action, json.dumps(details, separators=(",", ":")), timestamp),
            )
        return timestamp

    def get_session_events(self, session_id: str) -> list[dict[str, Any]]:
        with self.session() as connection:
            rows = connection.execute(
                """SELECT action, details_json, ts FROM session_events
                   WHERE session_id = ? ORDER BY event_id""",
                (self.session_key(session_id),),
            ).fetchall()
        return [
            {"action": row["action"], "details": json.loads(row["details_json"]), "ts": row["ts"]}
            for row in rows
        ]

    def has_session_action(self, session_id: str, action: str) -> bool:
        with self.session() as connection:
            row = connection.execute(
                """SELECT 1 FROM session_events WHERE session_id = ? AND action = ? LIMIT 1""",
                (self.session_key(session_id), action),
            ).fetchone()
        return row is not None

    def payee_seen(self, payee_vpa: str) -> bool:
        with self.session() as connection:
            row = connection.execute(
                "SELECT 1 FROM transactions WHERE lower(payee_vpa) = lower(?) LIMIT 1",
                (payee_vpa,),
            ).fetchone()
        return row is not None

    def average_transaction_amount(self) -> float:
        with self.session() as connection:
            row = connection.execute(
                "SELECT AVG(amount) AS average FROM transactions WHERE status = 'success'"
            ).fetchone()
        return float(row["average"] or 0)

    def save_dossier(
        self,
        dossier_id: str,
        session_id: str,
        udir_payload: dict[str, Any],
        cyber_report: dict[str, Any],
        pdf_filename: str,
    ) -> dict[str, Any]:
        session_key = self.session_key(session_id)
        with self.session() as connection:
            existing = connection.execute(
                "SELECT * FROM dossiers WHERE session_key = ?", (session_key,)
            ).fetchone()
            if existing:
                return self._dossier_row(existing)
            created_at = utc_now()
            connection.execute(
                """INSERT INTO dossiers
                   (dossier_id, session_key, udir_json, cyber_report_json, pdf_filename, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    dossier_id,
                    session_key,
                    json.dumps(udir_payload, ensure_ascii=False, separators=(",", ":")),
                    json.dumps(cyber_report, ensure_ascii=False, separators=(",", ":")),
                    pdf_filename,
                    created_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM dossiers WHERE dossier_id = ?", (dossier_id,)
            ).fetchone()
        return self._dossier_row(row)

    def update_dossier(
        self,
        session_id: str,
        udir_payload: dict[str, Any],
        cyber_report: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Replace the current draft after a user selects another fetched transaction."""
        with self.session() as connection:
            connection.execute(
                """UPDATE dossiers SET udir_json = ?, cyber_report_json = ?, created_at = ?
                   WHERE session_key = ?""",
                (
                    json.dumps(udir_payload, ensure_ascii=False, separators=(",", ":")),
                    json.dumps(cyber_report, ensure_ascii=False, separators=(",", ":")),
                    utc_now(),
                    self.session_key(session_id),
                ),
            )
            row = connection.execute(
                "SELECT * FROM dossiers WHERE session_key = ?", (self.session_key(session_id),)
            ).fetchone()
        return self._dossier_row(row) if row else None

    @staticmethod
    def _dossier_row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "dossier_id": row["dossier_id"],
            "udir_payload": json.loads(row["udir_json"]),
            "cyber_report": json.loads(row["cyber_report_json"]),
            "pdf_filename": row["pdf_filename"],
            "created_at": row["created_at"],
        }

    def get_dossier_for_session(self, session_id: str) -> dict[str, Any] | None:
        with self.session() as connection:
            row = connection.execute(
                "SELECT * FROM dossiers WHERE session_key = ?", (self.session_key(session_id),)
            ).fetchone()
        return self._dossier_row(row) if row else None

    def get_dossier_by_id(self, dossier_id: str) -> dict[str, Any] | None:
        with self.session() as connection:
            row = connection.execute(
                "SELECT * FROM dossiers WHERE dossier_id = ?", (dossier_id,)
            ).fetchone()
        return self._dossier_row(row) if row else None

    def metrics(self) -> dict[str, int | float]:
        with self.session() as connection:
            rows = connection.execute(
                "SELECT session_id, action, ts FROM session_events ORDER BY event_id"
            ).fetchall()

        events_by_session: dict[str, list[dict[str, str]]] = {}
        for row in rows:
            events_by_session.setdefault(row["session_id"], []).append(
                {"action": row["action"], "ts": row["ts"]}
            )

        opened = {
            key: events
            for key, events in events_by_session.items()
            if any(event["action"] == "agent_open" for event in events)
        }
        ttcf_seconds: list[float] = []
        contained_sessions: set[str] = set()
        frozen_sessions: set[str] = set()
        legit_sessions: set[str] = set()
        for key, events in opened.items():
            open_times = [event["ts"] for event in events if event["action"] == "agent_open"]
            started = min(open_times)
            freezes = [
                event["ts"]
                for event in events
                if event["action"] == "freeze_outgoing" and event["ts"] >= started
            ]
            if freezes:
                frozen_sessions.add(key)
                contained_sessions.add(key)
            marked_legit = [
                event["ts"]
                for event in events
                if event["action"] == "user_marked_legit" and event["ts"] >= started
            ]
            if freezes and any(marked >= min(freezes) for marked in marked_legit):
                legit_sessions.add(key)

            generated_indexes = [
                index
                for index, event in enumerate(events)
                if event["action"] == "dossier_generated" and event["ts"] >= started
            ]
            transaction_change_indexes = [
                index
                for index, event in enumerate(events)
                if event["action"] == "transaction_selected" and event["ts"] >= started
            ]
            confirmed_indexes = [
                index
                for index, event in enumerate(events)
                if event["action"] == "dossier_confirmed" and event["ts"] >= started
            ]
            valid_confirmations = [
                index
                for index in confirmed_indexes
                if index > max(
                    max(generated_indexes, default=-1),
                    max(transaction_change_indexes, default=-1),
                )
            ]
            if valid_confirmations:
                try:
                    start_dt = datetime.fromisoformat(started.replace("Z", "+00:00"))
                    end_dt = datetime.fromisoformat(
                        events[max(valid_confirmations)]["ts"].replace("Z", "+00:00")
                    )
                    ttcf_seconds.append(max(0.0, (end_dt - start_dt).total_seconds()))
                except ValueError:
                    continue

        session_count = len(opened)
        return {
            "sessions": session_count,
            "median_ttcf_sec": round(float(median(ttcf_seconds)) if ttcf_seconds else 0.0, 2),
            "containment_rate": round(len(contained_sessions) / session_count, 4) if session_count else 0.0,
            "false_positive_rate": round(len(legit_sessions) / len(frozen_sessions), 4)
            if frozen_sessions
            else 0.0,
        }

    @staticmethod
    def session_key(session_id: str) -> str:
        return hashlib.sha256(session_id.encode("utf-8")).hexdigest()
