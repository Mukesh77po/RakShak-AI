"""Live 12-utterance agent evaluation; requires the selected provider key."""

import json
import os
import statistics
import sys
import tempfile
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from main import create_app  # noqa: E402


CASES = [
    # Hindi: three different types.
    {"lang": "hi", "text": "पैसे लेने के लिए QR scan किया, पर मेरे खाते से पैसे कट गए।", "expected": "fake_qr_collect"},
    {"lang": "hi", "text": "कॉलर ने screen sharing app लगवाया और फिर UPI से पैसे निकल गए।", "expected": "screen_share_scam"},
    {"lang": "hi", "text": "गलती से गलत नंबर पर UPI भेज दिया, पैसे वापस चाहिए।", "expected": "accidental_transfer"},
    # Kannada: three different types.
    {"lang": "kn", "text": "ಹಣ ಪಡೆಯಲು QR ಸ್ಕ್ಯಾನ್ ಮಾಡಿದೆ, ಆದರೆ ನನ್ನ ಖಾತೆಯಿಂದ ಹಣ ಕಡಿತವಾಗಿದೆ.", "expected": "fake_qr_collect"},
    {"lang": "kn", "text": "ತಪ್ಪು ನಂಬರಿಗೆ UPI ಕಳುಹಿಸಿದ್ದೇನೆ, ಹಣ ಹಿಂತಿರುಗಿಸಲು ಸಹಾಯ ಮಾಡಿ.", "expected": "accidental_transfer"},
    {"lang": "kn", "text": "ಅಂಗಡಿಯಲ್ಲಿ ಒಂದೇ ಖರೀದಿಗೆ ₹2400 ಎರಡು ಬಾರಿ ಕಡಿತವಾಗಿದೆ.", "expected": "merchant_double_debit"},
    # Tamil: three different types.
    {"lang": "ta", "text": "கடையில் ஒரே கட்டணத்திற்கு ₹2400 இரண்டு முறை கழித்தார்கள்.", "expected": "merchant_double_debit"},
    {"lang": "ta", "text": "அவர்கள் சொன்னதால் screen sharing app போட்டேன்; பிறகு UPI பணம் போய்விட்டது.", "expected": "screen_share_scam"},
    {"lang": "ta", "text": "பணம் வரும்னு QR scan செய்தேன்; ஆனா பணம் என் கணக்கிலிருந்து போய்விட்டது.", "expected": "fake_qr_collect"},
    # English: three different types.
    {"lang": "en", "text": "A caller made me install a screen sharing app and then money left my UPI.", "expected": "screen_share_scam"},
    {"lang": "en", "text": "I sent the UPI payment to the wrong phone number by mistake.", "expected": "accidental_transfer"},
    {"lang": "en", "text": "The merchant charged me twice for one purchase, 2400 each time.", "expected": "merchant_double_debit"},
]

EXPECTED_TOOL_ORDER = [
    "classify_fraud",
    "freeze_transfers",
    "revoke_mandates",
    "fetch_transaction",
    "generate_dossier",
]


def _text(text):
    return SimpleNamespace(type="text", text=text)


def _tool(name, tool_id, **arguments):
    return SimpleNamespace(type="tool_use", name=name, id=tool_id, input=arguments)


def _response(*blocks):
    return SimpleNamespace(content=list(blocks))


class _MockEvalLLM:
    """Offline scripted LLM for deterministic end-to-end PSP/UDIR/PDF testing."""

    def __init__(self, fraud_type):
        self.fraud_type = fraud_type
        self.outer_calls = 0
        self.messages = self

    def create(self, **kwargs):
        choice = kwargs.get("tool_choice") or {}
        if choice.get("name") == "classification_result":
            return _response(
                _tool(
                    "classification_result",
                    "classify-result",
                    intent="report_fraud",
                    fraud_type=self.fraud_type,
                    severity="high",
                    confidence=0.99,
                    clarifying_question="Which transaction should I check?",
                )
            )
        if "Write a concise incident narrative" in kwargs.get("system", ""):
            return _response(
                _text(
                    "The user reports a disputed UPI payment. The mock transaction "
                    "record contains the transaction details prepared for review."
                )
            )
        self.outer_calls += 1
        if self.outer_calls == 1:
            return _response(_tool("classify_fraud", "classify", evidence="current session evidence"))
        if self.outer_calls == 2:
            session_id = "eval-mock"
            return _response(
                _tool("freeze_transfers", "freeze", session_id=session_id),
                _tool("revoke_mandates", "revoke", session_id=session_id),
                _tool("fetch_transaction", "fetch", latest=True),
                _tool("generate_dossier", "dossier", session_id=session_id),
            )
        return _response(_text("Your mock account is contained and the draft is ready for review."))


MOCK_SCENARIOS = [
    ("fake_qr_collect", "hi", "QR scan kiya aur paise kat gaye"),
    ("screen_share_scam", "kn", "ಸ್ಕ್ರೀನ್ ಹಂಚಿಕೊಂಡ ನಂತರ UPI ಹಣ ಕಡಿತವಾಗಿದೆ"),
    ("accidental_transfer", "ta", "தவறான எண்ணுக்கு UPI அனுப்பிவிட்டேன்"),
    ("merchant_double_debit", "en", "The merchant charged me twice for one purchase"),
]


def run_mock_end_to_end():
    """Run all four scenarios offline and validate TTCF, JSON, and PDF artifacts."""
    results = []
    for index, (fraud_type, language, utterance) in enumerate(MOCK_SCENARIOS, start=1):
        started = time.perf_counter()
        try:
            with tempfile.TemporaryDirectory(prefix="rakshak-mock-eval-") as temp_dir:
                app = create_app(
                    Path(temp_dir) / "mock-eval.sqlite3",
                    llm_client=_MockEvalLLM(fraud_type),
                    model_name="mock-eval-model",
                )
                with TestClient(app) as client:
                    agent_response = client.post(
                        "/api/agent/message",
                        json={
                            "session_id": "eval-mock",
                            "text": utterance,
                            "lang": language,
                        },
                    )
                    agent_data = agent_response.json()
                    dossier_response = client.post("/api/dossier/eval-mock")
                    dossier_data = dossier_response.json()
                    pdf_response = client.get(dossier_data["pdf_url"])
                    confirmation_response = client.post(
                        "/api/dossier/eval-mock/confirm",
                        json={"utr": dossier_data["udir_payload"]["utr"]},
                    )
                    events = app.state.database.get_session_events("eval-mock")
                    metrics = app.state.database.metrics()
                opened = next(event["ts"] for event in events if event["action"] == "agent_open")
                generated = next(
                    event["ts"] for event in events if event["action"] == "dossier_generated"
                )
                ttcf_sec = (
                    datetime.fromisoformat(generated.replace("Z", "+00:00"))
                    - datetime.fromisoformat(opened.replace("Z", "+00:00"))
                ).total_seconds()
                json_valid = (
                    json.loads(json.dumps(dossier_data["udir_payload"]))["mock"] is True
                    and bool(json.loads(json.dumps(dossier_data["cyber_report"]))["narrative"])
                )
                reader = PdfReader(BytesIO(pdf_response.content))
                pdf_valid = (
                    pdf_response.status_code == 200
                    and bool(reader.pages)
                    and "Prototype - simulated filing" in reader.pages[0].extract_text()
                )
                tool_order_valid = order_is_correct(agent_data["tool_calls"])
                passed = (
                    agent_response.status_code == 200
                    and dossier_response.status_code == 200
                    and confirmation_response.status_code == 200
                    and metrics["median_ttcf_sec"] < 90
                    and 0 <= ttcf_sec < 90
                    and json_valid
                    and pdf_valid
                    and tool_order_valid
                )
                results.append(
                    {
                        "fraud_type": fraud_type,
                        "lang": language,
                        "ttcf_sec": round(ttcf_sec, 3),
                        "ttcf_under_90": 0 <= ttcf_sec < 90,
                        "json_valid": json_valid,
                        "pdf_valid": pdf_valid,
                        "details_confirmed": confirmation_response.status_code == 200,
                        "tool_order_correct": tool_order_valid,
                        "passed": passed,
                        "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                    }
                )
        except Exception as error:
            results.append(
                {
                    "fraud_type": fraud_type,
                    "lang": language,
                    "ttcf_sec": None,
                    "ttcf_under_90": False,
                    "json_valid": False,
                    "pdf_valid": False,
                    "tool_order_correct": False,
                    "passed": False,
                    "error": type(error).__name__,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                }
            )
    return {
        "scenarios": len(results),
        "passed": sum(result["passed"] for result in results),
        "all_ttcfs_under_90": all(result["ttcf_under_90"] for result in results),
        "pdf_validity": round(sum(result["pdf_valid"] for result in results) / len(results), 3),
        "json_validity": round(sum(result["json_valid"] for result in results) / len(results), 3),
        "results": results,
    }


def order_is_correct(tool_calls):
    names = [call["name"] for call in tool_calls]
    try:
        positions = [names.index(name) for name in EXPECTED_TOOL_ORDER]
    except ValueError:
        return False
    if positions != sorted(positions):
        return False
    return all(
        next(call for call in tool_calls if call["name"] == name)["status"] == "completed"
        for name in EXPECTED_TOOL_ORDER
    )


def main():
    mock_e2e = run_mock_end_to_end()
    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    key_name = "GROQ_API_KEY" if provider == "groq" else "GEMINI_API_KEY"
    if not os.getenv(key_name):
        print(
            json.dumps(
                {
                    "status": "skipped",
                    "reason": f"{key_name} is not configured",
                    "mock_e2e": mock_e2e,
                    "cases_total": len(CASES),
                    "cases_completed": 0,
                    "classification_accuracy": None,
                    "tool_order_correctness": None,
                    "mean_latency_ms": None,
                    "e2e_scenarios_under_90": None,
                    "pdf_validity": None,
                    "json_validity": None,
                    "results": [],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        if mock_e2e["passed"] != mock_e2e["scenarios"]:
            raise SystemExit(1)
        return

    results = []
    for index, case in enumerate(CASES, start=1):
        started = time.perf_counter()
        try:
            with tempfile.TemporaryDirectory(prefix="rakshak-eval-") as temp_dir:
                app = create_app(Path(temp_dir) / "eval.sqlite3")
                with TestClient(app) as client:
                    response = client.post(
                        "/api/agent/message",
                        json={
                            "session_id": f"eval-{index}",
                            "text": case["text"],
                            "lang": case["lang"],
                        },
                    )
                    dossier_response = (
                        client.post(f"/api/dossier/eval-{index}")
                        if response.status_code == 200
                        else None
                    )
                    dossier_data = dossier_response.json() if dossier_response and dossier_response.status_code == 200 else None
                    pdf_response = (
                        client.get(dossier_data["pdf_url"])
                        if dossier_data
                        else None
                    )
                    confirmation_response = (
                        client.post(
                            f"/api/dossier/eval-{index}/confirm",
                            json={"utr": dossier_data["udir_payload"]["utr"]},
                        )
                        if dossier_data
                        else None
                    )
                    events = app.state.database.get_session_events(f"eval-{index}")
                    opened_at = next((event["ts"] for event in events if event["action"] == "agent_open"), None)
                    generated_at = next(
                        (event["ts"] for event in events if event["action"] == "dossier_generated"),
                        None,
                    )
                    ttcf_sec = None
                    if opened_at and generated_at:
                        ttcf_sec = (
                            datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
                            - datetime.fromisoformat(opened_at.replace("Z", "+00:00"))
                        ).total_seconds()
                    json_valid = False
                    if dossier_data:
                        json_valid = (
                            json.loads(json.dumps(dossier_data["udir_payload"]))["mock"] is True
                            and bool(json.loads(json.dumps(dossier_data["cyber_report"]))["narrative"])
                        )
                    pdf_valid = False
                    if pdf_response and pdf_response.status_code == 200:
                        reader = PdfReader(BytesIO(pdf_response.content))
                        pdf_valid = (
                            bool(reader.pages)
                            and "Prototype - simulated filing" in reader.pages[0].extract_text()
                        )
                    db_metrics = app.state.database.metrics()
        except Exception as error:
            results.append(
                {
                    "case": index,
                    "lang": case["lang"],
                    "expected": case["expected"],
                    "actual": None,
                    "classification_correct": False,
                    "tool_order_correct": False,
                    "ttcf_sec": None,
                    "ttcf_under_90": False,
                    "pdf_valid": False,
                    "json_valid": False,
                    "details_confirmed": False,
                    "e2e_pass": False,
                    "error": type(error).__name__,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                }
            )
            continue
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        if response.status_code == 200:
            actual = response.json()
            tool_calls = actual["tool_calls"]
            results.append(
                {
                    "case": index,
                    "lang": case["lang"],
                    "expected": case["expected"],
                    "actual": actual["fraud_type"],
                    "classification_correct": actual["fraud_type"] == case["expected"],
                    "tool_order_correct": order_is_correct(tool_calls),
                    "ttcf_sec": ttcf_sec,
                    "ttcf_under_90": ttcf_sec is not None and 0 <= ttcf_sec < 90,
                    "pdf_valid": pdf_valid,
                    "json_valid": json_valid,
                    "details_confirmed": bool(
                        confirmation_response and confirmation_response.status_code == 200
                    ),
                    "e2e_pass": (
                        ttcf_sec is not None
                        and 0 <= ttcf_sec < 90
                        and pdf_valid
                        and json_valid
                        and confirmation_response is not None
                        and confirmation_response.status_code == 200
                    ),
                    "session_median_ttcf_sec": db_metrics["median_ttcf_sec"],
                    "tools": [call["name"] for call in tool_calls],
                    "latency_ms": latency_ms,
                    "state": actual["state"],
                }
            )
        else:
            results.append(
                {
                    "case": index,
                    "lang": case["lang"],
                    "expected": case["expected"],
                    "actual": None,
                    "classification_correct": False,
                    "tool_order_correct": False,
                    "ttcf_sec": None,
                    "ttcf_under_90": False,
                    "pdf_valid": False,
                    "json_valid": False,
                    "details_confirmed": False,
                    "e2e_pass": False,
                    "error": f"HTTP {response.status_code}",
                    "latency_ms": latency_ms,
                }
            )

    completed = [result for result in results if "error" not in result]
    per_scenario = {}
    for fraud_type in sorted({case["expected"] for case in CASES}):
        scenario_results = [
            result for result in results if result["expected"] == fraud_type
        ]
        per_scenario[fraud_type] = {
            "cases": len(scenario_results),
            "passed": sum(result.get("e2e_pass", False) for result in scenario_results),
            "all_under_90_and_artifacts_valid": all(
                result.get("e2e_pass", False) for result in scenario_results
            ),
        }
    report = {
        "status": "complete",
        "cases_total": len(CASES),
        "cases_completed": len(completed),
        "classification_accuracy": round(
            sum(result["classification_correct"] for result in results) / len(CASES), 3
        ),
        "tool_order_correctness": round(
            sum(result["tool_order_correct"] for result in results) / len(CASES), 3
        ),
        "mean_latency_ms": round(statistics.mean(result["latency_ms"] for result in results), 1),
        "mock_e2e": mock_e2e,
        "e2e_scenarios_under_90": per_scenario,
        "pdf_validity": round(sum(result.get("pdf_valid", False) for result in results) / len(CASES), 3),
        "json_validity": round(sum(result.get("json_valid", False) for result in results) / len(CASES), 3),
        "results": results,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not all(result.get("e2e_pass", False) for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
