"""Small SQLite persistence layer. Audio and raw user utterances are never stored."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from dotenv import load_dotenv


load_dotenv(Path(__file__).with_name(".env"))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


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
                    status TEXT NOT NULL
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
                """
            )
            connection.execute(
                "INSERT OR IGNORE INTO account_controls (id, outgoing_frozen) VALUES (1, 0)"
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
                   (mandate_id, merchant, amount, frequency, status)
                   VALUES (?, ?, ?, ?, ?)""",
                [
                    ("MND-1001", "Electricity Board", 1800, "monthly", "active"),
                    ("MND-1002", "StreamPlus", 499, "monthly", "active"),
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
                """SELECT mandate_id, merchant, amount, frequency, status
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

    @staticmethod
    def session_key(session_id: str) -> str:
        return hashlib.sha256(session_id.encode("utf-8")).hexdigest()
