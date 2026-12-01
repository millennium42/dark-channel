import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from render_video import RATE, _beats, probe_video, render_episode


ROUND = {
    "kind": "clues",
    "question": "Que país é este?",
    "clues": ["Fica na América do Sul.", "Faz fronteira com o Uruguai.", "A capital é Brasília."],
    "answer": "Brasil",
    "explanation": "Brasília é a capital. A fronteira com o Uruguai fica no Rio Grande do Sul.",
    "outline": None,
}


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg indisponível")
class RenderVideoTest(unittest.TestCase):
    def test_short_formats_duration_and_delivery(self):
        episode = {
            "id": "teste-de-render",
            "variant": "short",
            "items": [ROUND],
        }
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            video = render_episode(episode, folder)
            self.assertEqual(list(folder.iterdir()), [video])
            info = probe_video(video, "short")
            self.assertEqual((info["width"], info["height"], info["duration"]), (1080, 1920, 24))
            with self.assertRaisesRegex(RuntimeError, "formato"):
                probe_video(video, "long")
            pixel_colors = []
            for time in ("3.000", "3.125", "3.375"):
                frame = subprocess.check_output([
                    "ffmpeg", "-v", "error", "-ss", time, "-i", str(video),
                    "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1",
                ])
                with Image.open(io.BytesIO(frame)) as image:
                    pixel_colors.append(image.convert("RGB").getpixel((260, 580)))
            self.assertLess(sum(pixel_colors[0]), sum(pixel_colors[1]))
            self.assertLess(sum(pixel_colors[1]), sum(pixel_colors[2]))


class NarrationTimingTest(unittest.TestCase):
    def test_spoken_text_and_duration(self):
        lines = []
        pcm = b"\x00\x01" * (RATE * 4)

        def narrate(text):
            lines.append(text)
            return pcm

        beats = _beats(ROUND, "short", narrate)
        self.assertEqual(lines, [ROUND["question"], *ROUND["clues"], f'Brasil. {ROUND["explanation"]}'])
        self.assertEqual([seconds for seconds, _ in beats], [5, 5, 5, 5, 8])
        self.assertTrue(all(signal.endswith(pcm) for _, signal in beats))
        with self.assertRaisesRegex(ValueError, "PCM"):
            _beats(ROUND, "short", lambda line: b"invalid")
