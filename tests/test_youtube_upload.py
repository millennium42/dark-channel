import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import youtube_upload as youtube


CHANNEL = "UC" + "a" * 22
SESSION = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=test"
METADATA = {
    "snippet": {"title": "Qual é este país?", "description": "Desafio de geografia.", "categoryId": "27"},
    "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False},
    "paidProductPlacementDetails": {"hasPaidProductPlacement": False},
}
RESULT = {"id": "videoID1234", "snippet": {"channelId": CHANNEL}, "status": {"privacyStatus": "private"}}


class YouTubeUploadTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.path, self.journal = root / "quiz.mp4", root / "upload.json"
        self.path.write_bytes(b"original")

    def upload(self, metadata=METADATA):
        return youtube.upload_video(self.path, metadata, channel_id=CHANNEL, journal=self.journal)

    @patch.object(youtube.time, "sleep")
    @patch.object(youtube, "check_channel", return_value=("Canal", "token"))
    @patch.object(youtube, "_http")
    def test_progress_after_failure_and_persistent_result(self, http, check, sleep):
        http.side_effect = [
            (200, {"Location": SESSION}, b""),
            (308, {}, b""),
            (503, {}, b""),
            (308, {"Range": "bytes=0-2"}, b""),
            (201, {}, json.dumps(RESULT).encode()),
        ]
        self.assertEqual(self.upload(), RESULT)
        session_init = http.call_args_list[0]
        query = parse_qs(urlsplit(session_init.args[1]).query)
        self.assertIn("paidProductPlacementDetails", query["part"][0].split(","))
        self.assertIs(json.loads(session_init.kwargs["data"])["paidProductPlacementDetails"]["hasPaidProductPlacement"],
                      False)
        self.assertEqual(http.call_args_list[-1].kwargs["headers"]["Content-Range"], "bytes 3-7/8")
        self.assertEqual(http.call_args_list[-1].kwargs["data"], b"ginal")
        self.assertEqual(self.upload(), RESULT)
        self.assertEqual(http.call_count, 5)
        self.path.write_bytes(b"different")
        with self.assertRaisesRegex(youtube.YouTubeError, "mudaram"):
            self.upload()

    @patch.object(youtube, "check_channel", return_value=("Canal", "token"))
    @patch.object(youtube, "_http")
    def test_restarted_process_reuses_session_or_stops_if_expired(self, http, check):
        http.side_effect = [(200, {"Location": SESSION}, b""), (403, {}, b""), (404, {}, b"")]
        with self.assertRaisesRegex(youtube.YouTubeError, "HTTP 403"):
            self.upload()
        self.assertIn("session", json.loads(self.journal.read_text(encoding="utf-8")))
        with self.assertRaisesRegex(youtube.YouTubeError, "sessão expirou"):
            self.upload()
        self.assertEqual([call.args[0] for call in http.call_args_list], ["POST", "PUT", "PUT"])

    @patch.object(youtube.time, "sleep")
    @patch.object(youtube, "check_channel", return_value=("Canal", "token"))
    @patch.object(youtube, "_http")
    def test_repeated_no_progress_returns_without_creating_new_session(self, http, check, sleep):
        http.side_effect = [(200, {"Location": SESSION}, b"")] + [(308, {}, b""), (503, {}, b"")] * 5
        with self.assertRaisesRegex(youtube.YouTubeError, "próxima execução"):
            self.upload()
        self.assertEqual(sum(call.args[0] == "POST" for call in http.call_args_list), 1)
        self.assertLessEqual(http.call_count, 8)

    @patch.object(youtube, "check_channel")
    def test_rejects_scheduling_public_video_and_unreadable_journal(self, check):
        public = {
            **METADATA,
            "status": {**METADATA["status"], "privacyStatus": "public", "publishAt": "2099-01-01T12:00:00Z"},
        }
        with self.assertRaisesRegex(youtube.YouTubeError, "visibilidade private"):
            self.upload(public)
        self.journal.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(youtube.YouTubeError, "registro de envio está incompleto"):
            self.upload()
        check.assert_not_called()

    @patch.object(youtube, "_http", return_value=(200, {}, b'{"items":[{"id":"another"}]}'))
    def test_rejects_wrong_channel(self, http):
        with self.assertRaisesRegex(youtube.YouTubeError, "canal indicado"):
            youtube._verify_channel(CHANNEL, "token")

    @patch.object(youtube, "_http", return_value=(200, {}, b'{"items":[]}'))
    def test_explains_missing_channel(self, http):
        with self.assertRaisesRegex(youtube.YouTubeError, "retornou 0 canais"):
            youtube._verify_channel(CHANNEL, "token")

    def test_rejects_session_that_could_expose_auth(self):
        with self.assertRaisesRegex(youtube.YouTubeError, "endereço"):
            youtube._session_url("https://www.googleapis.com.evil.test/upload/?upload_id=other")


if __name__ == "__main__":
    unittest.main()
