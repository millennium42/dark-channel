"""Gera o painel local do Mapa em Pistas com uma leitura do YouTube."""

from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode

from channel import BRT, HOME_STATE, MINIMUM_LEAD, ROOT, digest, local_time, read_json, validate_plan
from youtube_upload import VIDEO_ID, YouTubeError, _http, _json, check_channel

API = "https://www.googleapis.com/youtube/v3/"
OUTPUT = ROOT / "outputs" / "painel-canal.html"
STATUS = {
    "public": "Públicos na agenda",
    "scheduled": "Agendados no YouTube",
    "pending": "Aguardando envio",
    "review": "Precisam de conferência",
    "private": "Privados sem agendamento",
    "unlisted": "Não listados",
    "missed": "Horário de envio encerrado",
}


def _items(resource: str, token: str, **params: str) -> list[dict]:
    code, _, body = _http("GET", API + resource + "?" + urlencode(params),
                          headers={"Authorization": f"Bearer {token}"})
    if code != 200:
        raise YouTubeError(f"Falha ao ler as métricas do YouTube (HTTP {code}).")
    items = _json(body).get("items")
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise YouTubeError("O YouTube devolveu uma resposta incompleta para o painel.")
    return items


def _visibility(video: dict, now: datetime) -> str:
    status = video.get("status", {})
    if status.get("uploadStatus") in {"failed", "rejected", "deleted"}:
        return "review"
    privacy = status.get("privacyStatus")
    if privacy == "private" and status.get("publishAt"):
        try:
            published_at = datetime.fromisoformat(status["publishAt"])
            return "scheduled" if published_at > now else "review"
        except (TypeError, ValueError):
            return "review"
    return privacy if privacy in {"public", "private", "unlisted"} else "review"


def _number(value: object) -> str:
    digits = str(value)
    return f"{int(digits):,}".replace(",", ".") if digits.isascii() and digits.isdecimal() else "—"


def refresh_metrics(state: Path, path: Path, now: datetime) -> Counter:
    """Atualiza o painel após conferir a autorização e a resposta do YouTube."""
    approval = read_json(state / "approved.json")
    plan = approval["plan"]
    if digest(plan) != approval["sha256"]:
        raise ValueError("O calendário ativo não coincide com a autorização registrada.")
    entries = validate_plan(plan)
    channel_id = plan["channel_id"]
    channel_name, token = check_channel(channel_id, credentials_dir=state / "YouTube")
    channels = _items("channels", token, part="statistics", mine="true")
    if len(channels) != 1 or channels[0].get("id") != channel_id:
        raise YouTubeError("O YouTube devolveu estatísticas para outro canal.")
    statistics = channels[0].get("statistics", {})

    receipts = {}
    for entry in entries:
        receipt = state / "episodes" / entry["id"] / "result.json"
        if receipt.is_file():
            video_id = read_json(receipt).get("id", "")
            receipts[entry["id"]] = video_id if isinstance(video_id, str) and VIDEO_ID.fullmatch(video_id) else None
    id_counts = Counter(video_id for video_id in receipts.values() if video_id is not None)
    video_ids = [video_id for video_id, count in id_counts.items() if count == 1]
    videos = {}
    for offset in range(0, len(video_ids), 50):
        batch = video_ids[offset:offset + 50]
        for video in _items("videos", token, part="snippet,status,statistics", id=",".join(batch)):
            if video.get("id") in batch and video.get("snippet", {}).get("channelId") == channel_id:
                videos[video["id"]] = video

    counts = Counter()
    public_rows = {"short": [], "long": []}
    for entry in entries:
        episode_id = entry["id"]
        video = videos.get(receipts.get(episode_id))
        if video is not None:
            status = _visibility(video, now)
        elif episode_id in receipts:
            status = "review"
        else:
            status = "missed" if local_time(entry["scheduled_brt"]) - now <= MINIMUM_LEAD else "pending"
        counts[status] += 1
        if status == "public":
            public_rows[entry["variant"]].append(video)

    subscriber_count = None if statistics.get("hiddenSubscriberCount") else statistics.get("subscriberCount")
    cards = (
        ("Inscritos no canal", _number(subscriber_count)),
        ("Vídeos públicos no canal", _number(statistics.get("videoCount"))),
        ("Visualizações totais do canal", _number(statistics.get("viewCount"))),
    )
    channel_stats = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in cards)
    queue = "".join(f"<div><dt>{label}</dt><dd>{counts[key]}</dd></div>" for key, label in STATUS.items()
                    if key in {"public", "scheduled", "pending"} or counts[key])
    tables = []
    for variant, label in (("short", "Shorts da agenda"), ("long", "Vídeos longos da agenda")):
        rows = []
        for video in public_rows[variant]:
            title = escape(video["snippet"].get("title") or "Vídeo do Mapa em Pistas")
            views = _number(video.get("statistics", {}).get("viewCount"))
            rows.append(f'<tr><th scope="row"><a href="https://www.youtube.com/watch?v={video["id"]}">'
                        f"{title}</a></th><td>{views}</td></tr>")
        tables.append(f"<h3>{label}</h3>" + (
            '<table><thead><tr><th scope="col">Vídeo</th><th scope="col">Visualizações</th></tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table>" if rows else "<p>Sem vídeos públicos neste formato.</p>"
        ))

    updated = now.astimezone(BRT).strftime("%d/%m/%Y às %Hh%M")
    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Painel do canal · {escape(channel_name)}</title>
<style>
body {{ margin: 0; font: 1rem/1.55 system-ui, sans-serif; color: #15282e; background: #f2f7f6; }}
main {{ max-width: 70rem; padding: 2rem 1rem; margin: auto; }}
h1 {{ margin: 0; font-size: clamp(2rem, 7vw, 3.5rem); }}
h2 {{ margin-top: 2.1rem; }}
dl {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); gap: .7rem; }}
dl div {{ background: #fff; border: 1px solid #bacdca; padding: .85rem; border-radius: .55rem; }}
dd {{ margin: .25rem 0 0; font-size: 1.8rem; font-weight: 700; }}
a {{ color: #005d58; text-underline-offset: .15em; }}
a:focus-visible {{ outline: 2px solid #004743; outline-offset: 3px; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border-bottom: 1px solid #bacdca; padding: .5rem; text-align: left; }}
</style>
</head>
<body>
<main>
<h1>{escape(channel_name)}</h1>
<p>Última consulta em {updated}, horário de Brasília.</p>
<h2>Dados do YouTube</h2><dl>{channel_stats}</dl>
<p>As visualizações aqui são os totais informados pelo YouTube. Consulte horas públicas qualificadas,
visualizações qualificadas de Shorts e a situação da inscrição em
<a href="https://studio.youtube.com/channel/{channel_id}/monetization">Monetização no YouTube Studio</a>.</p>
<h2>Agenda local</h2>
<p>{len(entries)} episódios autorizados. A agenda local é a fonte da lista de episódios exibida aqui.</p>
<dl>{queue}</dl>
<p><a href="calendario-anual.html">Abrir o calendário com os vídeos</a></p>
<h2>Visualizações dos episódios públicos</h2>
{''.join(tables)}
</main>
</body>
</html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output_file:
        temporary = Path(output_file.name)
    try:
        temporary.write_text(html, encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return counts


if __name__ == "__main__":
    try:
        refresh_metrics(HOME_STATE, OUTPUT, datetime.now(BRT))
    except (KeyError, OSError, TypeError, ValueError, YouTubeError) as error:
        raise SystemExit(f"Painel não atualizado. {error}") from None
    print(f"Painel atualizado em {OUTPUT}")
