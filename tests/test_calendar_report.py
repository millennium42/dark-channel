from datetime import date
from pathlib import Path
import tempfile
import unittest

from calendar_report import write_calendar
from channel import load_episode, make_plan, prepared_path, write_json


class CalendarReportTests(unittest.TestCase):
    def test_links_existing_media_and_escapes_titles(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            agenda = folder / "agenda.json"
            report = folder / "outputs" / "calendario.html"
            state = folder / "state"
            plan = make_plan(date(2026, 12, 7), 1)
            plan["channel_id"] = "UC" + "x" * 22
            entry = plan["episodes"][0]
            entry["title"] = "Brasília & região"
            write_json(agenda, plan)
            media = prepared_path(load_episode(entry), state / "episodes" / entry["id"])
            media.parent.mkdir(parents=True)
            media.touch()

            self.assertEqual(write_calendar(agenda, report, state), 1)

            html = report.read_text(encoding="utf-8")
            self.assertIn("Brasília &amp; região", html)
            self.assertIn(media.resolve().as_uri(), html)
            self.assertIn("3 episódios. MP4 disponíveis: 1.", html)
            self.assertIn("O arquivo local ainda não está disponível.", html)
