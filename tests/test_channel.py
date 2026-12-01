from datetime import date, datetime, timedelta
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from channel import BRT, digest, extend_plan, load_episode, local_time, make_plan, next_monday, prepared_render, read_json, run_queue, validate_plan, write_json, youtube_metadata
from youtube_upload import YouTubeError, upload_video


def fixture_episode(sequence, variant):
    return {
        "id": f"{variant}-{sequence}",
        "title": f"Pergunta {sequence}",
        "description": "Fonte: https://www.ibge.gov.br/",
        "variant": variant,
        "items": [],
    }


@patch("channel.build_episode", side_effect=fixture_episode)
class QueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        self.start = date(2026, 12, 7)
        self.clock = lambda: datetime(2026, 12, 7, 10, tzinfo=BRT)

    def approve_fixture(self, *, ahead=False):
        plan = make_plan(self.start, 1)
        plan["channel_id"] = "UC" + "x" * 22
        if ahead:
            plan["upload_ahead"] = True
        write_json(self.state / "approved.json", {"plan": plan, "sha256": digest(plan)})
        return plan

    def test_schedule_has_two_formats_and_no_conflicting_times(self, builder):
        plan = make_plan(self.start, 8)
        plan["channel_id"] = "UC" + "x" * 22
        entries = validate_plan(plan)
        self.assertEqual(sum(item["variant"] == "short" for item in entries), 24)
        self.assertEqual(sum(item["variant"] == "long" for item in entries), 4)
        self.assertEqual(entries[-1]["scheduled_brt"], "2027-01-31T18:00:00-03:00")

    def test_yearly_extension_keeps_first_slots_and_dubs_only_unstarted_episodes(self, builder):
        plan = make_plan(date(2026, 11, 30), 8)
        plan["channel_id"] = "UC" + "x" * 22
        for entry in plan["episodes"]:
            entry["scheduled_brt"] = (local_time(entry["scheduled_brt"]) + timedelta(days=1)).isoformat()
        first, second, third = plan["episodes"][:3]
        write_json(self.state / "episodes" / first["id"] / "result.json", {"id": "demoVideo01"})
        write_json(self.state / "episodes" / second["id"] / "upload.json", {"session": "fixture"})
        annual = extend_plan(plan, 53, self.state)
        episodes = annual["episodes"]
        self.assertEqual(len(episodes), 185)
        self.assertEqual(episodes[:2], [first, second])
        self.assertEqual(episodes[2]["id"], third["id"])
        self.assertEqual(episodes[2]["scheduled_brt"], third["scheduled_brt"])
        self.assertTrue(episodes[2]["narration"])
        self.assertTrue(youtube_metadata(annual, episodes[2])["status"]["containsSyntheticMedia"])
        self.assertEqual(episodes[-1]["scheduled_brt"], "2027-12-04T19:00:00-03:00")

    def test_no_consent_or_paused_never_produces_or_uploads(self, builder):
        render = Mock()
        upload = Mock()
        run_queue(self.state, self.clock, render, upload)
        self.approve_fixture()
        (self.state / "paused").touch()
        run_queue(self.state, self.clock, render, upload)
        render.assert_not_called()
        upload.assert_not_called()

    def test_rejects_source_change_after_approval(self, builder):
        self.approve_fixture()
        builder.side_effect = lambda sequence, variant: dict(fixture_episode(sequence, variant), items=["mudou"])
        with self.assertRaisesRegex(ValueError, "mudou"):
            run_queue(self.state, self.clock, Mock(), Mock())

    def test_prepared_lesson_keeps_schedule_and_rejects_changed_video(self, builder):
        plan = self.approve_fixture()
        content = {"id": "aula-rio", "variant": "long", "video_sha256": hashlib.sha256(b"video").hexdigest()}
        lesson = {
            **content,
            "title": "Por onde corre o rio",
            "description": "Uma aula de geografia.",
            "narration": True,
            "scheduled_brt": "2026-12-09T18:00:00-03:00",
            "content_sha256": digest(content),
        }
        plan["episodes"].insert(1, lesson)
        entry = extend_plan(plan, 2, self.state)["episodes"][1]
        self.assertEqual(entry, lesson)
        episode = load_episode(entry)
        folder = self.state / "episodes" / episode["id"]
        path = folder / "prepared" / f"{episode['video_sha256']}.mp4"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"video")
        with patch("render_video.probe_video") as probe:
            self.assertEqual(prepared_render(episode, folder), path)
            probe.assert_called_once_with(path, "long")
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "mudou"):
            prepared_render(episode, folder)

    def test_pause_during_render_stops_before_upload(self, builder):
        self.approve_fixture()
        render = Mock(side_effect=lambda *_: (self.state / "paused").touch())
        upload = Mock()
        run_queue(self.state, self.clock, render, upload)
        render.assert_called_once()
        upload.assert_not_called()

    def test_only_due_video_uploads_and_replay_is_idempotent(self, builder):
        plan = self.approve_fixture()
        render = Mock(return_value=self.state / "fixture.mp4")
        upload = Mock(return_value={"id": "demoVideo01", "status": {"privacyStatus": "private", "publishAt": "2026-12-07T22:00:00Z"}})
        run_queue(self.state, self.clock, render, upload)
        run_queue(self.state, self.clock, render, upload)
        render.assert_called_once()
        upload.assert_called_once()
        self.assertEqual(upload.call_args.kwargs["channel_id"], plan["channel_id"])
        self.assertEqual(upload.call_args.args[1]["status"]["publishAt"], "2026-12-07T22:00:00Z")

    def test_expired_slot_never_uploads_immediately(self, builder):
        self.approve_fixture()
        render = Mock()
        upload = Mock()
        run_queue(self.state, lambda: datetime(2026, 12, 7, 18, 45, tzinfo=BRT), render, upload)
        upload.assert_not_called()

    def test_expired_authorization_stops_further_upload_attempts(self, builder):
        self.approve_fixture(ahead=True)
        upload = Mock(side_effect=YouTubeError("A autorização venceu.", reason="invalid_grant"))
        render = Mock(return_value=self.state / "fixture.mp4")
        with self.assertRaisesRegex(ValueError, "autorização venceu"):
            run_queue(self.state, self.clock, render, upload)
        upload.assert_called_once()
        render.assert_called_once()

    def test_mismatched_visibility_is_visible_and_not_duplicated(self, builder):
        self.approve_fixture()
        render = Mock(return_value=self.state / "fixture.mp4")
        upload = Mock(return_value={"id": "demoVideo01", "status": {"privacyStatus": "public"}})
        with self.assertRaisesRegex(ValueError, "confira o horário"):
            run_queue(self.state, self.clock, render, upload)
        run_queue(self.state, self.clock, render, upload)
        upload.assert_called_once()

    def test_advance_upload_pauses_for_daily_limit_and_resumes_without_duplicates(self, builder):
        self.approve_fixture(ahead=True)
        now = self.clock()
        render = Mock(return_value=self.state / "fixture.mp4")
        upload = Mock()

        def result(path, metadata, **kwargs):
            if upload.call_count == 2:
                raise YouTubeError("limite", reason="uploadLimitExceeded")
            return {"id": f"demoVideo0{upload.call_count}", "status": metadata["status"]}

        upload.side_effect = result
        run_queue(self.state, lambda: now, render, upload)
        self.assertEqual(upload.call_count, 2)
        run_queue(self.state, lambda: now + timedelta(hours=23), render, upload)
        self.assertEqual(upload.call_count, 2)
        run_queue(self.state, lambda: now + timedelta(hours=24), render, upload)
        dates = [call.args[1]["status"]["publishAt"] for call in upload.call_args_list]
        self.assertEqual(dates, ["2026-12-07T22:00:00Z", "2026-12-09T22:00:00Z",
                                 "2026-12-09T22:00:00Z", "2026-12-11T22:00:00Z"])


class LocalWorkflowTest(unittest.TestCase):
    def test_real_episode_reaches_resumable_upload_protocol(self):
        plan = make_plan(next_monday(datetime.now(BRT).date()), 1)
        channel_id = plan["channel_id"] = "UC" + "x" * 22
        first = plan["episodes"][0]
        now = local_time(first["scheduled_brt"]) - timedelta(hours=2)
        upload_count = 0
        session = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=local-fixture"
        status = {}

        def fake_http(method, url, *, data, headers):
            nonlocal upload_count
            if method == "POST":
                self.assertIn("paidProductPlacementDetails", url)
                status.update(json.loads(data)["status"])
                return 200, {"Location": session}, b""
            self.assertEqual(url, session)
            if headers["Content-Range"].startswith("bytes */"):
                return 308, {}, b""
            self.assertEqual(data[4:8], b"ftyp")
            upload_count += 1
            resource = {"id": "demoVideo01", "snippet": {"channelId": channel_id}, "status": status}
            return 200, {}, json.dumps(resource).encode()

        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp)
            write_json(state / "approved.json", {"plan": plan, "sha256": digest(plan)})
            with patch("youtube_upload.check_channel", return_value=("Canal de teste", "EXAMPLE_TOKEN")), patch(
                "youtube_upload._http", side_effect=fake_http
            ):
                run_queue(state, lambda: now, prepared_render, upload_video)
                run_queue(state, lambda: now, prepared_render, upload_video)
            self.assertEqual(upload_count, 1)
            self.assertTrue(read_json(state / "episodes" / first["id"] / "result.json")["verified"])


if __name__ == "__main__":
    unittest.main()
