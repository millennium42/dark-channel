from datetime import date, datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from channel import BRT, digest, make_plan, write_json
from channel_metrics import refresh_metrics
from youtube_upload import YouTubeError


class ChannelMetricsTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)
        self.output = self.state / "outputs" / "painel.html"
        self.plan = make_plan(date(2026, 11, 30), 2)
        self.channel_id = self.plan["channel_id"] = "UC" + "a" * 22
        write_json(self.state / "approved.json", {"plan": self.plan, "sha256": digest(self.plan)})
        self.now = datetime(2026, 11, 29, 19, tzinfo=BRT)

    def test_reports_public_scheduled_and_local_entries_without_exposing_unavailable_videos(self):
        ids = [f"demoVideo{index:02}" for index in range(7)]
        for entry, video_id in zip(self.plan["episodes"], ids[:5] + [None, ids[6]], strict=True):
            if video_id is not None:
                write_json(self.state / "episodes" / entry["id"] / "result.json", {"id": video_id})

        def video(index, privacy, title, *, channel_id=None, publish_at=None):
            status = {"privacyStatus": privacy, "uploadStatus": "processed"}
            if publish_at:
                status["publishAt"] = publish_at
            return {"id": ids[index], "status": status, "statistics": {"viewCount": "1234"},
                    "snippet": {"title": title, "channelId": channel_id or self.channel_id}}

        def get(method, url, *, headers):
            self.assertEqual(method, "GET")
            self.assertEqual(headers, {"Authorization": "Bearer test-token"})
            parts = urlsplit(url)
            if parts.path.endswith("/channels"):
                items = [{"id": self.channel_id, "statistics": {"subscriberCount": "20", "videoCount": "2",
                                                                "viewCount": "3948"}}]
            else:
                self.assertEqual(parse_qs(parts.query)["id"][0].split(","), ids[:5] + [ids[6]])
                items = [video(0, "public", "Short <teste>"),
                         video(1, "private", "Título privado", publish_at="2026-12-02T22:00:00Z"),
                         video(2, "public", "Outro canal", channel_id="UC" + "b" * 22),
                         video(4, "unlisted", "Título não listado"), video(6, "public", "Temporada longa")]
            return 200, {}, json.dumps({"items": items}).encode()

        with patch("channel_metrics.check_channel", return_value=("Meu canal", "test-token")), \
                patch("channel_metrics._http", side_effect=get):
            counts = refresh_metrics(self.state, self.output, self.now)

        self.assertEqual(counts, {"public": 2, "scheduled": 1, "review": 2, "unlisted": 1, "pending": 1})
        html = self.output.read_text(encoding="utf-8")
        for text in ("Short &lt;teste&gt;", "Temporada longa", "1.234", "3.948", "/monetization"):
            self.assertIn(text, html)
        for sensitive in ("Outro canal", "Título privado", "Título não listado", "test-token", ids[3]):
            self.assertNotIn(sensitive, html)

    def test_failed_query_preserves_previous_snapshot(self):
        self.output.parent.mkdir()
        self.output.write_text("Conferido anteriormente", encoding="utf-8")
        with patch("channel_metrics.check_channel", return_value=("Meu canal", "test-token")), \
                patch("channel_metrics._http", return_value=(503, {}, b"")):
            with self.assertRaisesRegex(YouTubeError, "HTTP 503"):
                refresh_metrics(self.state, self.output, self.now)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "Conferido anteriormente")
