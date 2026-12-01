"""Produce original narrated geography lessons with the local MoneyPrinterTurbo renderer."""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import math
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from PIL import Image, ImageDraw

from channel import BRT, HOME_STATE, MINIMUM_LEAD, digest, local_time, read_json, validate_plan, write_json
from narration import synthesize
from render_video import (
    BLUE, FPS, GOLD, INK, MINT, MUTED, PANEL, PANEL_LINE, RATE, WHITE,
    _audio, _ffmpeg, _font, _wrapped, probe_video,
)
from vendor.moneyprinterturbo.video_project import VideoProject


def read_lesson(path: Path) -> dict:
    lesson = read_json(path)
    def wording(value, limit):
        return isinstance(value, str) and 1 <= len(value.strip()) <= limit and "<" not in value and ">" not in value

    scenes = lesson["scenes"]
    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,45}", lesson["id"])
            or not wording(lesson["title"], 90) or not wording(lesson["description"], 800)
            or not isinstance(scenes, list) or not 2 <= len(scenes) <= 12):
        raise ValueError("Identificação, descrição ou número de cenas inválido.")
    seen = set()
    for scene in scenes:
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,45}", scene["id"]) or scene["id"] in seen
                or not wording(scene["title"], 64) or not wording(scene["caption"], 130)
                or not isinstance(scene["labels"], list) or len(scene["labels"]) != 3
                or not all(wording(label, 27) for label in scene["labels"])
                or not wording(scene["narration"], 900)
                or len(scene["narration"].strip().split("\n\n")) != 3
                or not all(p.strip() for p in scene["narration"].strip().split("\n\n"))):
            raise ValueError(f"Cena inválida: {scene['id']}")
        seen.add(scene["id"])
    if not lesson["sources"] or any(
        not wording(s["title"], 160) or urlsplit(s["url"]).scheme != "https"
        or not urlsplit(s["url"]).hostname or urlsplit(s["url"]).username
        for s in lesson["sources"]
    ):
        raise ValueError("Indique fontes HTTPS para a aula.")
    return lesson


def scene_frame(scene: dict, position: int, total: int, active: int, progress: float) -> Image.Image:
    image = Image.new("RGB", (1920, 1080), INK)
    draw = ImageDraw.Draw(image)
    draw.text((116, 64), "MAPA EM PISTAS", font=_font(37, True), fill=MINT)
    draw.text((1804, 72), f"CAPÍTULO {position} DE {total}", font=_font(28, True), fill=MUTED, anchor="rt")
    draw.line((116, 124, 1804, 124), fill=PANEL_LINE, width=2)
    _wrapped(draw, scene["title"], (116, 163, 1804, 360), 94, bold=True, min_size=62)
    draw.rounded_rectangle((116, 382, 1804, 791), radius=35, fill=PANEL, outline=PANEL_LINE, width=2)
    for x in range(165, 1755, 46):
        for y in range(422, 753, 46):
            draw.ellipse((x, y, x + 3, y + 3), fill=PANEL_LINE)
    points = ((376, 553), (960, 480), (1544, 536))
    draw.line(points, fill=PANEL_LINE, width=12, joint="curve")
    for index, ((x, y), label) in enumerate(zip(points, scene["labels"], strict=True)):
        if index and index <= active:
            start = points[index - 1]
            fraction = progress if index == active else 1
            end = (start[0] + (x - start[0]) * fraction, start[1] + (y - start[1]) * fraction)
            draw.line((start, end), fill=BLUE, width=12)
        emphasis = GOLD if index == active else MINT if index < active else PANEL_LINE
        radius = 17 + round(8 * progress) if index == active else 17
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=emphasis)
        if index <= active:
            draw.rounded_rectangle((x - 236, 627, x + 236, 735), radius=21, fill=INK, outline=emphasis, width=2)
            _wrapped(draw, label, (x - 211, 653, x + 211, 720), 43, WHITE, bold=True, min_size=32)
    _wrapped(draw, scene["caption"], (116, 843, 1804, 986), 52, MUTED, min_size=42)
    return image


def prepare_scene(scene: dict, position: int, total: int, working: Path) -> tuple[dict, int]:
    working.mkdir()
    frames = ["ffconcat version 1.0"]
    beats = []
    for index, paragraph in enumerate(scene["narration"].strip().split("\n\n")):
        signal = bytes(2 * round(RATE * 0.16)) + synthesize(paragraph)
        seconds = math.ceil(len(signal) / (2 * RATE) + 0.35)
        beats.append((seconds, signal))
        for step in range(1, 9):
            image = scene_frame(scene, position, total, index, 1 - (1 - step / 8) ** 3)
            name = f"{index}-{step}.png"
            image.save(working / name, compress_level=2)
            ticks = seconds * FPS - 7 if step == 8 else 1
            frames.extend((f"file '{name}'", f"option framerate {FPS}", f"duration {ticks / FPS:.9f}"))
    frames.extend((f"file '{name}'", f"option framerate {FPS}"))
    (working / "frames.ffconcat").write_text("\n".join(frames) + "\n", encoding="ascii")
    audio = working / "voz.wav"
    footage = working / "movimento.mp4"
    duration = sum(seconds for seconds, _ in beats)
    _audio(audio, beats)
    _ffmpeg("ffmpeg", [
        "-v", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", "frames.ffconcat",
        "-vf", f"fps={FPS}", "-t", str(duration), "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-threads", "2", "-pix_fmt", "yuv420p", str(footage),
    ], cwd=working)
    return {"id": scene["id"], "footage": str(footage), "audio": str(audio), "narration": scene["narration"]}, duration


def render_lesson(lesson: dict, destination: Path) -> tuple[Path, str]:
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    project = VideoProject(destination / "projeto")
    with TemporaryDirectory(prefix="preparo-", dir=destination) as scratch:
        scenes = lesson["scenes"]
        prepared = []
        duration = 0
        for number, scene in enumerate(scenes, start=1):
            source, seconds = prepare_scene(scene, number, len(scenes), Path(scratch) / scene["id"])
            prepared.append(source)
            duration += seconds
            print(f"Cena {number}/{len(scenes)} pronta: {seconds}s", flush=True)
        revision = project.create_revision({
            "project_id": lesson["id"],
            "settings": {"width": 1920, "height": 1080, "fps": FPS},
            "scenes": prepared,
        })["revision_id"]
        result = project.render(revision)
        export = Path(result["export"]["path"])
        probe_video(export, "long", duration)
        with export.open("rb") as file:
            export_hash = hashlib.file_digest(file, "sha256").hexdigest()
        if export_hash != result["export"]["sha256"]:
            raise ValueError("O arquivo renderizado não corresponde ao registro do MoneyPrinterTurbo.")
        staged = Path(scratch) / "aula.mp4"
        shutil.copyfile(export, staged)
        finished = destination / f"{lesson['id']}.mp4"
        staged.replace(finished)
    print(f"MoneyPrinterTurbo: {len(result['stages'])} etapas, {duration}s e SHA-256 conferido.", flush=True)
    return finished, export_hash


def place_in_plan(lesson: dict, video: Path, video_hash: str, scheduled: str, plan_path: Path) -> None:
    plan = read_json(plan_path)
    entries = validate_plan(plan)
    episode = {"id": f"aula-{lesson['id']}", "variant": "long", "video_sha256": video_hash}
    when = local_time(scheduled)
    if any(e["id"] == episode["id"] or local_time(e["scheduled_brt"]) == when for e in entries):
        raise ValueError("Já existe essa aula ou um vídeo no horário escolhido.")
    if when <= max(datetime.now(BRT) + MINIMUM_LEAD, local_time(entries[0]["scheduled_brt"])):
        raise ValueError("Escolha um horário futuro depois do início da agenda, com tempo para enviar o vídeo.")
    sources = "\n".join(f"{source['title']} — {source['url']}" for source in lesson["sources"])
    entry = {
        **episode, "narration": True, "scheduled_brt": when.isoformat(),
        "title": lesson["title"], "description": f"{lesson['description']}\n\nFontes\n{sources}",
        "content_sha256": digest(episode),
    }
    combined = dict(plan, episodes=sorted([*entries, entry], key=lambda e: local_time(e["scheduled_brt"])))
    validate_plan(combined)
    media = HOME_STATE / "episodes" / episode["id"] / "prepared"
    media.mkdir(parents=True, exist_ok=True)
    source = media / f"{video_hash}.mp4"
    if not source.exists():
        with TemporaryDirectory(prefix="envio-", dir=media) as temporary:
            staged = Path(temporary) / "aula.mp4"
            shutil.copyfile(video, staged)
            with staged.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != video_hash:
                    raise ValueError("O vídeo de origem mudou durante o preparo.")
            staged.replace(source)
    with source.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != video_hash:
            raise ValueError("O vídeo preparado diverge dos bytes esperados pela agenda.")
    write_json(plan_path, combined)
    print(f"Aula incluída em {plan_path} para {entry['scheduled_brt']}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Produz uma aula autoral de geografia para o Mapa em Pistas.")
    parser.add_argument("lesson", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--agenda", type=Path)
    parser.add_argument("--horario")
    args = parser.parse_args()
    if bool(args.agenda) != bool(args.horario):
        parser.error("Informe --agenda e --horario juntos para incluir uma aula na fila.")
    try:
        lesson = read_lesson(args.lesson)
        video, video_hash = render_lesson(lesson, args.destination)
        print(video)
        if args.agenda:
            place_in_plan(lesson, video, video_hash, args.horario, args.agenda)
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        parser.exit(1, f"Erro: {error}\n")


if __name__ == "__main__":
    main()
