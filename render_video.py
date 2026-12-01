"""Render original geography rounds using local fonts, geometry and audio cues."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import wave
from array import array
from collections.abc import Callable
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageColor, ImageDraw, ImageFont


DIMENSIONS = {"short": (1080, 1920), "long": (1920, 1080)}
PACING = {"short": (3, 4, 4, 5), "long": (5, 6, 6, 7)}
RENDER_VERSION = "motion-voice-v1"
FPS = 24
ENTRANCE = {"short": 8, "long": 10}
INK = "#101D29"
PANEL = "#182B3A"
PANEL_LINE = "#294151"
WHITE = "#F5F6ED"
MUTED = "#BECED0"
MINT = "#79ECC8"
GOLD = "#FFD484"
BLUE = "#A7D8FF"
RATE = 22_050


@lru_cache(maxsize=None)
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    windows_fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    try:
        return ImageFont.truetype(str(windows_fonts / ("segoeuib.ttf" if bold else "segoeui.ttf")), size)
    except OSError:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)


def _wrapped(draw: ImageDraw.ImageDraw, value: str, box: tuple[int, int, int, int],
             size: int, color: str = WHITE, *, bold: bool = False, min_size: int = 28) -> None:
    x, y, right, bottom = box
    width = right - x
    for font_size in range(size, min_size - 1, -2):
        font = _font(font_size, bold)
        lines: list[str] = []
        for word in value.split():
            if lines and draw.textlength(f"{lines[-1]} {word}", font=font) <= width:
                lines[-1] += f" {word}"
            else:
                lines.append(word)
        spacing = max(4, font_size // 6)
        wrapped = "\n".join(lines)
        if not lines or any(draw.textlength(line, font=font) > width for line in lines):
            continue
        bounds = draw.multiline_textbbox((0, 0), wrapped, font=font, spacing=spacing)
        if bounds[3] - bounds[1] <= bottom - y:
            draw.multiline_text((x, y - bounds[1]), wrapped, font=font, fill=color, spacing=spacing)
            return
    raise ValueError("Texto do quiz excede o espaço de leitura no vídeo.")


def _map(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], outline: list,
         accent: str | tuple[int, int, int], zoom: float = 1) -> None:
    x, y, right, bottom = box
    draw.rounded_rectangle(box, 32, fill=PANEL, outline=PANEL_LINE, width=2)
    for grid_x in range(x + 36, right - 32, 34):
        for grid_y in range(y + 34, bottom - 32, 34):
            draw.ellipse((grid_x, grid_y, grid_x + 2, grid_y + 2), fill=PANEL_LINE)
    points = [point for polygon in outline for point in polygon]
    west, east = min(p[0] for p in points), max(p[0] for p in points)
    north, south = min(p[1] for p in points), max(p[1] for p in points)
    scale = zoom * min((right - x - 140) / max(east - west, 0.01),
                       (bottom - y - 120) / max(south - north, 0.01))
    cx, cy = (x + right) / 2, (y + bottom) / 2
    for polygon in outline:
        mapped = [(round(cx + (u - (west + east) / 2) * scale),
                   round(cy + (v - (north + south) / 2) * scale)) for u, v in polygon]
        draw.polygon(mapped, fill=accent, outline=WHITE, width=3)


def _clue(draw: ImageDraw.ImageDraw, clue: str, number: int,
          box: tuple[int, int, int, int], active: bool, accent: str) -> None:
    x, y, right, bottom = box
    draw.rounded_rectangle(box, 26, fill=PANEL, outline=accent if active else PANEL_LINE, width=2)
    draw.ellipse((x + 22, y + 24, x + 80, y + 82), fill=accent if active else PANEL_LINE)
    draw.text((x + 51, y + 53), str(number), font=_font(30, True), fill=INK if active else MUTED, anchor="mm")
    _wrapped(draw, clue, (x + 104, y + 27, right - 24, bottom - 18), 40, min_size=30)


def _enter(image: Image.Image, bounds: tuple[int, int, int, int], progress: float, distance: int) -> None:
    if progress == 1:
        return
    x, y, right, bottom = bounds
    box = (x, y, right + 1, bottom + 1)
    content = image.crop(box)
    backdrop = Image.new("RGB", content.size, INK)
    image.paste(backdrop, box)
    image.paste(Image.blend(backdrop, content, progress), (x, y + round(distance * (1 - progress))))


def _scene(item: dict, variant: str, position: int, total: int, shown: int,
           reveal: bool = False, progress: float = 1) -> Image.Image:
    short = variant == "short"
    width, height = DIMENSIONS[variant]
    image = Image.new("RGB", (width, height), INK)
    draw = ImageDraw.Draw(image)
    theme = BLUE if item["kind"] == "map" else GOLD
    accent = MINT if reveal else theme
    left, right = (84, 930) if short else (96, 1824)
    top = 134 if short else 83
    draw.text((left, top), "MAPA EM PISTAS", font=_font(31, True), fill=accent)
    if total > 1:
        draw.text((right, top), f"RODADA {position} DE {total}", font=_font(30, True), fill=MUTED, anchor="ra")
    for index in range(3):
        x = left + 316 + index * 39
        draw.rounded_rectangle((x, top + 15, x + 26, top + 24), 4,
                               fill=accent if index < shown else PANEL_LINE)
    draw.line((left, top + 61, right, top + 61), fill=PANEL_LINE, width=2)

    if short:
        main, clues_x = (left, 253, right, 505), left
        map_box = (left, 535, right, 1010)
        clue_y, clue_height = (1043, 120) if item["outline"] else (550, 202)
        explanation = (left, 1050, right, 1448) if item["outline"] else (left, 550, right, 1220)
    else:
        main, clues_x = (left, 205, 884, 470), 994
        map_box = (left, 205, 884, 891)
        clue_y, clue_height = 452, 136
        explanation = (994, 486, right, 888)
        if item["outline"]:
            main = (994, 205, right, 424)

    if item["outline"]:
        map_color = accent
        if reveal and progress < 1:
            map_color = tuple(round(before + (after - before) * progress)
                              for before, after in zip(ImageColor.getrgb(theme), ImageColor.getrgb(MINT), strict=True))
        _map(draw, map_box, item["outline"], map_color,
             zoom=0.92 + 0.08 * progress if not shown else 1)

    if reveal:
        _wrapped(draw, "A RESPOSTA É", (main[0], main[1], main[2], main[1] + 39), 30, accent, bold=True)
        _wrapped(draw, item["answer"], (main[0], main[1] + 62, main[2], main[3]),
                 95 if short else 89, accent, bold=True, min_size=48)
        x, y, end, bottom = explanation
        draw.rounded_rectangle(explanation, 32, fill=PANEL, outline=PANEL_LINE, width=2)
        draw.text((x + 37, y + 34), "POR QUE ESSA RESPOSTA?", font=_font(31, True), fill=MINT)
        _wrapped(draw, item["explanation"], (x + 37, y + 102, end - 37, bottom - 38),
                 48 if short else 44, min_size=34)
        _enter(image, main, progress, 16)
        _enter(image, explanation, progress, 22)
        return image

    _wrapped(draw, item["question"], main, 79 if short else 76, bold=True, min_size=49)
    for index, clue in enumerate(item["clues"][:shown]):
        y = clue_y + index * (clue_height + 11)
        box = (clues_x, y, right, y + clue_height)
        active = index + 1 == shown
        _clue(draw, clue, index + 1, box, active, accent)
        if active:
            _enter(image, box, progress, 22)
    return image


def _timer(image: Image.Image, variant: str, seconds: int, total_seconds: int,
           accent: str) -> Image.Image:
    frame = image.copy()
    draw = ImageDraw.Draw(frame)
    x, y, right = (84, 1468, 930) if variant == "short" else (96, 944, 1824)
    draw.text((x, y + 7), f"{seconds:02} s", font=_font(40, True), fill=WHITE, anchor="la")
    left = x + 130
    draw.rounded_rectangle((left, y + 27, right, y + 44), 8, fill=PANEL_LINE)
    end = left + round((right - left) * seconds / total_seconds)
    draw.rounded_rectangle((left, y + 27, end, y + 44), 8, fill=accent)
    return frame


@lru_cache(maxsize=4)
def _cue(frequencies: tuple[int, ...]) -> bytes:
    length = 0.32 if len(frequencies) > 1 else 0.16
    samples = array("h")
    for index in range(round(RATE * length)):
        age = index / RATE
        envelope = min(age / 0.02, (length - age) / 0.1, 1)
        note = sum(math.sin(math.tau * f * age) for f in frequencies) / len(frequencies)
        samples.append(round(note * envelope * 3100))
    return samples.tobytes()


def _beats(item: dict, variant: str, narrate: Callable[[str], bytes] | None) -> list[tuple[int, bytes]]:
    reading_seconds = max(7, min(19, math.ceil(len(item["explanation"].split()) / 2.8) + 2))
    durations = (*PACING[variant], reading_seconds)
    if narrate is None:
        return [(seconds, _cue((330 + index * 55,) if index < 4 else (440, 550, 660)))
                for index, seconds in enumerate(durations)]

    lines = [item["question"], *item["clues"], f'{item["answer"].rstrip(".")}. {item["explanation"]}']
    beats = []
    for line, minimum in zip(lines, durations, strict=True):
        signal = narrate(line)
        if not isinstance(signal, bytes) or not signal or len(signal) % 2:
            raise ValueError("A narração deve entregar áudio PCM mono de 16 bits para cada trecho.")
        signal = bytes(2 * round(RATE * 0.125)) + signal
        beats.append((max(minimum, math.ceil(len(signal) / (2 * RATE) + 0.5)), signal))
    return beats


def _audio(path: Path, beats: list[tuple[int, bytes]]) -> None:
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        for duration, signal in beats:
            stream.writeframesraw(signal)
            stream.writeframesraw(bytes(duration * RATE * 2 - len(signal)))


def _ffmpeg(program: str, args: list[str], cwd: Path | None = None) -> str:
    executable = shutil.which(program)
    if executable is None:
        raise RuntimeError(f"{program} não está disponível para a tarefa de produção.")
    result = subprocess.run([executable, *args], cwd=cwd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=600,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(f"{program} falhou. {result.stderr.strip()}")
    return result.stdout


def probe_video(path: Path, variant: str, expected_duration: int | None = None) -> dict:
    """Confirm the created file meets supported delivery formats."""

    width, height = DIMENSIONS[variant]
    raw = _ffmpeg("ffprobe", ["-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    media = json.loads(raw)
    video = next((stream for stream in media["streams"] if stream["codec_type"] == "video"), {})
    audio = next((stream for stream in media["streams"] if stream["codec_type"] == "audio"), {})
    duration = float(media["format"]["duration"])
    if (video.get("width"), video.get("height"), video.get("codec_name"), video.get("pix_fmt"),
        audio.get("codec_name")) != (width, height, "h264", "yuv420p", "aac"):
        raise RuntimeError("O vídeo não atende ao formato de entrega H.264 e AAC.")
    if (not math.isfinite(duration) or duration < 10 or (variant == "short" and duration > 180)
            or (expected_duration is not None and abs(duration - expected_duration) > 0.1)):
        raise RuntimeError("Duração fora da especificação de entrega.")
    return {"duration": duration, "width": width, "height": height, "video_codec": "h264",
            "audio_codec": "aac"}


def render_episode(episode: dict, directory: Path, *, narrate: Callable[[str], bytes] | None = None) -> Path:
    """Render and verify an episode, then atomically move it into the delivery directory."""

    variant, episode_id, items = episode["variant"], episode["id"], episode["items"]
    entrance = ENTRANCE[variant]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,100}", episode_id) or not items:
        raise ValueError("Identificador do episódio inválido ou episódio sem rodadas.")
    if (variant == "short" and len(items) != 1) or any(len(item["clues"]) != 3 for item in items):
        raise ValueError("O Short precisa de uma rodada e cada rodada precisa de três pistas.")
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / f"{episode_id}.mp4"
    beats_per_round = [_beats(item, variant, narrate) for item in items]
    duration = sum(seconds for beats in beats_per_round for seconds, _ in beats)
    if variant == "short" and duration > 180:
        raise ValueError("A narração e as pausas ultrapassam três minutos para um Short.")
    with TemporaryDirectory(prefix="render-", dir=directory) as scratch:
        work = Path(scratch)
        frames = ["ffconcat version 1.0"]

        def add(frame: Image.Image, ticks: int) -> None:
            name = f"frame-{len(frames) // 3:03}.png"
            frame.save(work / name, compress_level=1)
            frames.extend((f"file {name}", f"option framerate {FPS}", f"duration {ticks / FPS:.9f}"))

        for position, (item, beats) in enumerate(zip(items, beats_per_round, strict=True), 1):
            total_seconds = remaining = sum(seconds for seconds, _ in beats[:4])
            accent = BLUE if item["kind"] == "map" else GOLD
            for shown, (seconds, _) in enumerate(beats[:4]):
                scene = _scene(item, variant, position, len(items), shown)
                moving = shown > 0 or bool(item["outline"])
                if moving:
                    for tick in range(entrance):
                        progress = 1 - (1 - tick / entrance) ** 3
                        frame = _scene(item, variant, position, len(items), shown, progress=progress)
                        add(_timer(frame, variant, remaining, total_seconds, accent), 1)
                for step in range(seconds):
                    ticks = FPS - entrance if step == 0 and moving else FPS
                    add(_timer(scene, variant, remaining, total_seconds, accent), ticks)
                    remaining -= 1
            for tick in range(entrance):
                progress = 1 - (1 - tick / entrance) ** 3
                add(_scene(item, variant, position, len(items), 3, reveal=True, progress=progress), 1)
            add(_scene(item, variant, position, len(items), 3, reveal=True), beats[4][0] * FPS - entrance)

        frames.extend(frames[-3:-1])
        (work / "frames.ffconcat").write_text("\n".join(frames) + "\n", encoding="ascii")
        _audio(work / "soundtrack.wav", [beat for beats in beats_per_round for beat in beats])
        _ffmpeg("ffmpeg", ["-hide_banner", "-loglevel", "error", "-nostdin", "-f", "concat", "-safe", "0",
                           "-i", "frames.ffconcat", "-i", "soundtrack.wav", "-t", str(timedelta(seconds=duration)),
                           "-vf", f"fps={FPS}", "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "19",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                           "video.mp4"], work)
        probe_video(work / "video.mp4", variant, duration)
        (work / "video.mp4").replace(output)
    return output
