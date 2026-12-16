"""Live 12-utterance agent evaluation; requires ANTHROPIC_API_KEY in backend/.env."""

import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient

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
    if not os.getenv("ANTHROPIC_API_KEY"):
        print(
            json.dumps(
                {
                    "status": "skipped",
                    "reason": "ANTHROPIC_API_KEY is not configured",
                    "cases_total": len(CASES),
                    "cases_completed": 0,
                    "classification_accuracy": None,
                    "tool_order_correctness": None,
                    "mean_latency_ms": None,
                    "results": [],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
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
        except Exception as error:
            results.append(
                {
                    "case": index,
                    "lang": case["lang"],
                    "expected": case["expected"],
                    "actual": None,
                    "classification_correct": False,
                    "tool_order_correct": False,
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
                    "error": f"HTTP {response.status_code}",
                    "latency_ms": latency_ms,
                }
            )

    completed = [result for result in results if "error" not in result]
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
        "results": results,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
