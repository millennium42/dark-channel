"""Create a local review page from an agenda and its rendered files."""

import argparse
from datetime import datetime
from html import escape
from pathlib import Path

from channel import HOME_STATE, ROOT, load_episode, prepared_path, read_json, validate_plan


def write_calendar(agenda: Path, output: Path, state: Path) -> int:
    entries = validate_plan(read_json(agenda))
    rows = []
    ready = 0
    for entry in entries:
        episode = load_episode(entry)
        video = prepared_path(episode, state / "episodes" / entry["id"])
        if video.is_file():
            ready += 1
            media = f'<a href="{escape(video.resolve().as_uri(), quote=True)}">Assistir ao MP4 local</a>'
        else:
            media = "O arquivo local ainda não está disponível."
        when = datetime.fromisoformat(entry["scheduled_brt"])
        kind = "Aula" if "video_sha256" in entry else "Short" if entry["variant"] == "short" else "Vídeo longo"
        rows.append(
            f'<details><summary>{when:%d/%m/%Y às %Hh%M} · {kind} · '
            f'<strong>{escape(entry["title"])}</strong></summary>'
            f'<p class="descricao">{escape(entry["description"])}</p><p>{media}</p></details>'
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        '<!doctype html><html lang="pt-BR"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Calendário editorial</title>'
        '<style>body{margin:2rem auto;padding:0 1rem;max-width:52rem;background:#101d29;color:#f5f6ed;'
        'font:1rem/1.6 system-ui,sans-serif}a{color:#79ecc8}a:focus-visible,summary:focus-visible{'
        'outline:2px solid #ffd484;outline-offset:3px}details{border-top:1px solid #526b7b;padding:1rem 0}'
        'summary{cursor:pointer}.descricao{white-space:pre-wrap;overflow-wrap:anywhere}</style>'
        f'<main><h1>Calendário editorial</h1><p>{len(entries)} episódios. MP4 disponíveis: {ready}. Horários de Brasília.</p>'
        f'{"".join(rows)}</main></html>\n',
        encoding="utf-8",
    )
    return ready


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera um calendário local navegável.")
    parser.add_argument("agenda", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs" / "calendario-anual.html")
    parser.add_argument("--state", type=Path, default=HOME_STATE)
    args = parser.parse_args()
    try:
        ready = write_calendar(args.agenda, args.output, args.state)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"Erro: {error}\n")
    print(f"Calendário local: {args.output} | MP4 disponíveis: {ready}")


if __name__ == "__main__":
    main()
