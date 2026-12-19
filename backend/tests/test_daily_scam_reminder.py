from datetime import datetime, timezone
import json
from types import SimpleNamespace

import pytest

from daily_scam_reminder import (
    DailyBriefingService,
    DailyBriefingUnavailable,
    _parse_news_date,
    _next_run,
    generate_daily_voice_reminder,
)


class FakeSerpApi:
    def __init__(self, news_results):
        self.news_results = news_results
        self.query = None

    def search(self, query):
        self.query = query
        return {"news_results": self.news_results}


class FakeSarvam:
    def __init__(self, text="पहला अलर्ट। दूसरा अलर्ट। तीसरा वाक्य हटना चाहिए।"):
        self.chat = SimpleNamespace(completions_v2=self.complete)
        self.text_to_speech = SimpleNamespace(convert=self.convert)
        self.text = text
        self.chat_request = None
        self.tts_request = None

    def complete(self, **kwargs):
        self.chat_request = kwargs
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.text))]
        )

    def convert(self, **kwargs):
        self.tts_request = kwargs
        return SimpleNamespace(audios=["c2FtcGxlLW1wMw=="])


def test_daily_briefing_fetches_news_localizes_text_and_generates_mp3():
    serp = FakeSerpApi(
        [
            {
                "title": "UPI scam warning",
                "snippet": "Police warn about fake support calls.",
                "link": "https://news.example/upi",
                "source": "Example News",
                "date": "2 hours ago",
            },
            {"title": "QR payment fraud", "snippet": "Use caution.", "date": "1 day ago"},
        ]
    )
    sarvam = FakeSarvam()

    result = generate_daily_voice_reminder(
        "hi-IN", serp_client=serp, sarvam_client=sarvam
    )

    assert serp.query["engine"] == "google_news"
    assert serp.query["gl"] == "in"
    assert serp.query["tbs"] == "qdr:m2"
    assert result["language"] == "hi-IN"
    assert result["alert_text"] == "पहला अलर्ट। दूसरा अलर्ट।"
    assert result["audio_base64"] == "c2FtcGxlLW1wMw=="
    assert result["audio_mime_type"] == "audio/mpeg"
    assert len(result["headlines"]) == 2
    assert sarvam.chat_request["model"] == "sarvam-105b-conversations"
    assert "सरल हिंदी" in sarvam.chat_request["messages"][0]["content"]
    assert sarvam.tts_request["language_code"] == "hi-IN"
    assert sarvam.tts_request["speaker"] == "anand_hi_news"
    assert sarvam.tts_request["model"] == "bulbul:v4-flash"
    assert sarvam.tts_request["output_audio_codec"] == "mp3"


def test_daily_briefing_excludes_stale_or_undated_items_and_sorts_newest_first():
    serp = FakeSerpApi(
        [
            {"title": "Old item", "snippet": "Stale.", "date": "3 months ago"},
            {"title": "Missing date", "snippet": "Cannot verify age."},
            {"title": "Recent item", "snippet": "Recent.", "date": "2 days ago"},
            {"title": "Newest item", "snippet": "Newest.", "date": "2 hours ago"},
        ]
    )

    result = generate_daily_voice_reminder(
        "en-IN",
        serp_client=serp,
        sarvam_client=FakeSarvam("First recent report. Second recent report."),
    )

    assert [item["title"] for item in result["headlines"]] == [
        "Newest item",
        "Recent item",
    ]


def test_daily_briefing_does_not_fabricate_when_news_is_empty():
    with pytest.raises(DailyBriefingUnavailable, match="No dated"):
        generate_daily_voice_reminder(
            "en-IN",
            serp_client=FakeSerpApi([]),
            sarvam_client=FakeSarvam(),
        )


def test_daily_briefing_rejects_unsupported_language():
    with pytest.raises(ValueError, match="Unsupported"):
        generate_daily_voice_reminder(
            "fr-FR",
            serp_client=FakeSerpApi([{"title": "News"}]),
            sarvam_client=FakeSarvam(),
        )


def test_parses_serpapi_absolute_date_with_timezone_abbreviation():
    now = datetime(2026, 12, 19, tzinfo=timezone.utc)

    published_at = _parse_news_date("11/18/2026, 05:14 AM, +0530 IST", now)

    assert published_at == datetime(2026, 11, 17, 23, 44, tzinfo=timezone.utc)


def test_daily_briefing_service_caches_by_language(tmp_path, monkeypatch):
    import daily_scam_reminder

    fake_result = {
        "language": "kn-IN",
        "alert_text": "ಎಚ್ಚರಿಕೆ.",
        "audio_base64": "audio",
        "audio_mime_type": "audio/mpeg",
        "headlines": [
            {
                "title": "Recent demo headline",
                "snippet": "Demo snippet.",
                "link": "",
                "source": "Mock",
                "date": "2 hours ago",
            }
        ],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "serpapi_google_news",
    }
    monkeypatch.setattr(
        daily_scam_reminder, "generate_daily_voice_reminder", lambda lang: fake_result
    )
    service = DailyBriefingService(tmp_path / "briefings.json")

    assert service.latest("kn-IN") is None
    assert service.generate("kn-IN") == fake_result
    assert service.latest("kn-IN") == fake_result
    assert service.latest("en-IN") is None


def test_daily_briefing_cache_rejects_old_or_undated_headlines(tmp_path):
    cache = tmp_path / "briefings.json"
    briefing = {
        "language": "en-IN",
        "alert_text": "Alert.",
        "audio_base64": "audio",
        "audio_mime_type": "audio/mpeg",
        "headlines": [
            {
                "title": "Old headline",
                "snippet": "Old news.",
                "link": "",
                "source": "Mock",
                "date": "3 months ago",
            }
        ],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "serpapi_google_news",
    }
    cache.write_text(json.dumps({"en-IN": briefing}), encoding="utf-8")

    assert DailyBriefingService(cache).latest("en-IN") is None


def test_schedule_targets_0930_ist_and_rolls_to_next_day():
    before_930_ist = datetime(2026, 12, 19, 3, 59, tzinfo=timezone.utc)
    after_930_ist = datetime(2026, 12, 19, 4, 1, tzinfo=timezone.utc)

    assert _next_run(before_930_ist).isoformat() == "2026-12-19T09:30:00+05:30"
    assert _next_run(after_930_ist).isoformat() == "2026-12-20T09:30:00+05:30"
