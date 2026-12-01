"""Agenda, autorização de um lote e produção recorrente de Mapa em Pistas."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from quiz_content import CatalogExhausted, build_episode
from work_state import STATE_DIR as HOME_STATE
from youtube_upload import CHANNEL_ID, YouTubeError, check_channel, upload_video

ROOT = Path(__file__).resolve().parent
BRT = timezone(timedelta(hours=-3), "BRT")
LEAD_TIME = timedelta(hours=36)
MINIMUM_LEAD = timedelta(minutes=45)
VISIBILITIES = ("public", "private", "unlisted")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def state_lock(state):
    state.mkdir(parents=True, exist_ok=True)
    with (state / "worker.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("Já há uma execução ativa. Aguarde o término.") from error
        yield


def next_monday(today):
    return today + timedelta(days=7 - today.weekday())


def local_time(value):
    result = datetime.fromisoformat(value)
    if result.utcoffset() != BRT.utcoffset(None):
        raise ValueError("Data do calendário precisa indicar UTC-03:00.")
    return result


def make_plan(start, weeks, short_from=1, long_from=1):
    if start.weekday() != 0:
        raise ValueError("Escolha uma segunda-feira para o início do lote.")
    if not 1 <= weeks <= 53 or min(short_from, long_from) < 1:
        raise ValueError("Use 1 a 53 semanas e episódios numerados a partir de 1.")

    slots = []
    for week in range(weeks):
        for weekday in (0, 2, 4):
            slots.append((7 * week + weekday, 19, "short", short_from))
            short_from += 1
        if week % 2 == 1:
            slots.append((7 * week + 6, 18, "long", long_from))
            long_from += 1

    entries = []
    for offset, hour, variant, sequence in slots:
        episode = build_episode(sequence, variant)
        entries.append({
            "id": episode["id"],
            "variant": variant,
            "sequence": sequence,
            "scheduled_brt": datetime.combine(start + timedelta(days=offset), time(hour), BRT).isoformat(),
            "title": episode["title"],
            "description": episode["description"],
            "content_sha256": digest(episode),
        })
    return {"channel_id": "", "visibility": "public", "made_for_kids": False, "episodes": entries}


def load_episode(entry):
    if "video_sha256" in entry:
        if entry["variant"] != "long" or not re.fullmatch(r"[a-f0-9]{64}", entry["video_sha256"]):
            raise ValueError("Arquivo de aula inválido na agenda.")
        episode = {key: entry[key] for key in ("id", "variant", "video_sha256")}
    else:
        episode = build_episode(entry["sequence"], entry["variant"])
    if episode["id"] != entry["id"] or digest(episode) != entry["content_sha256"]:
        raise ValueError(f"Conteúdo de {entry['id']} mudou após a criação da agenda.")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,90}", episode["id"]):
        raise ValueError("Identificador de episódio inválido.")
    if entry.get("narration"):
        episode["narration"] = True
    return episode


def validate_plan(plan):
    if not CHANNEL_ID.fullmatch(plan["channel_id"]):
        raise ValueError("Informe na agenda o ID UC... do canal de destino.")
    if plan["visibility"] not in VISIBILITIES or type(plan["made_for_kids"]) is not bool:
        raise ValueError("Escolha a visibilidade e confirme a configuração de público infantil.")
    ahead = plan.get("upload_ahead", False)
    if type(ahead) is not bool or (ahead and plan["visibility"] != "public"):
        raise ValueError("O envio antecipado exige publicação com data marcada.")
    entries = plan["episodes"]
    if not entries:
        raise ValueError("Agenda vazia.")
    seen = set()
    previous = None
    for entry in entries:
        if entry["id"] in seen:
            raise ValueError("A agenda contém episódio duplicado.")
        seen.add(entry["id"])
        if type(entry.get("narration", False)) is not bool:
            raise ValueError(f"Configuração de narração inválida em {entry['id']}.")
        scheduled = local_time(entry["scheduled_brt"])
        if previous is not None and scheduled <= previous:
            raise ValueError("Horários da agenda precisam estar em ordem e ser distintos.")
        previous = scheduled
        if (not 1 <= len(entry["title"]) <= 100 or
                not 1 <= len(entry["description"].encode("utf-8")) <= 5000 or
                any(char in entry["title"] + entry["description"] for char in "<>")):
            raise ValueError(f"Título ou descrição de {entry['id']} fora dos limites do YouTube.")
        load_episode(entry)
    return entries


def extend_plan(plan, weeks, state):
    existing = validate_plan(plan)
    start = local_time(existing[0]["scheduled_brt"]).date()
    shift = timedelta(days=start.weekday())
    generated = make_plan(start - shift, weeks)["episodes"]
    last_sequence = {variant: max((e["sequence"] for e in existing if e["variant"] == variant and "sequence" in e),
                                  default=0)
                     for variant in ("short", "long")}
    entries = [dict(e) for e in existing]
    for entry in generated:
        if entry["sequence"] <= last_sequence[entry["variant"]]:
            continue
        entry["scheduled_brt"] = (local_time(entry["scheduled_brt"]) + shift).isoformat()
        entries.append(entry)
    for entry in entries:
        folder = state / "episodes" / entry["id"]
        if not (folder / "result.json").exists() and not (folder / "upload.json").exists():
            entry["narration"] = True
    extended = dict(plan, episodes=sorted(entries, key=lambda e: local_time(e["scheduled_brt"])))
    validate_plan(extended)
    return extended


def approve(path, state):
    plan = read_json(path)
    entries = validate_plan(plan)
    name, _ = check_channel(plan["channel_id"], credentials_dir=state / "YouTube")
    print(f"Canal do YouTube: {name} ({plan['channel_id']}) | visibilidade: {plan['visibility']}")
    print(f"Conteúdo para crianças: {'sim' if plan['made_for_kids'] else 'não'}")
    print(f"Episódios deste lote: {len(entries)} | agenda revisável: {path}")
    for entry in entries:
        print(f"{entry['scheduled_brt']}  {entry['title']}")
    print("Confira título, descrição, horário e respostas na agenda e no catálogo antes de autorizar.")
    if plan["visibility"] != "public":
        print("Vídeos privados ou não listados são enviados até 36 horas antes do horário da agenda.")
    elif plan.get("upload_ahead"):
        print("Os envios deste lote podem ser antecipados. As publicações seguem os horários listados.")
    print("Termos: https://www.youtube.com/t/terms")
    print("O consentimento cobre os envios automáticos deste lote e pode ser interrompido com pause.")
    phrase = f"AUTORIZO {plan['channel_id']} {plan['visibility']}"
    if input(f"Digite {phrase} para autorizar: ").strip() != phrase:
        raise ValueError("Autorização do lote não confirmada.")
    with state_lock(state):
        existing = state / "approved.json"
        if existing.exists() and read_json(existing)["plan"]["channel_id"] != plan["channel_id"]:
            raise ValueError("Este estado já pertence a outro canal.")
        write_json(existing, {"plan": plan, "sha256": digest(plan), "approved_at": datetime.now(timezone.utc).isoformat()})
        (state / "paused").unlink(missing_ok=True)


def youtube_metadata(plan, entry):
    visibility = plan["visibility"]
    status = {
        "privacyStatus": visibility,
        "selfDeclaredMadeForKids": plan["made_for_kids"],
        "containsSyntheticMedia": entry.get("narration", False),
    }
    if visibility == "public":
        status["privacyStatus"] = "private"
        status["publishAt"] = local_time(entry["scheduled_brt"]).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "snippet": {
            "title": entry["title"],
            "description": entry["description"],
            "categoryId": "27",
            "defaultLanguage": "pt-BR",
        },
        "status": status,
        "paidProductPlacementDetails": {"hasPaidProductPlacement": False},
    }


def upload_deferred_until(state):
    path = state / "upload_deferred_until.json"
    return datetime.fromisoformat(read_json(path)) if path.exists() else None


def run_queue(state, clock, render, upload):
    with state_lock(state):
        receipt = state / "approved.json"
        if (state / "paused").exists() or not receipt.exists():
            print("Fila pausada ou aguardando autorização. Nenhum upload.")
            return
        approved = read_json(receipt)
        plan = approved["plan"]
        if digest(plan) != approved["sha256"]:
            raise ValueError("Agenda aprovada foi alterada. Autorize a nova versão.")
        entries = validate_plan(plan)
        deferred = upload_deferred_until(state)
        if deferred and clock() < deferred:
            print(f"Limite diário do YouTube. A próxima tentativa pode ocorrer a partir de {deferred.astimezone(BRT).isoformat()}.")
            return
        failures = []
        for entry in entries:
            if (state / "paused").exists():
                break
            scheduled = local_time(entry["scheduled_brt"])
            episode_dir = state / "episodes" / entry["id"]
            result_path = episode_dir / "result.json"
            if result_path.exists() or (not plan.get("upload_ahead") and scheduled - clock() > LEAD_TIME):
                continue
            if scheduled - clock() <= MINIMUM_LEAD:
                print(f"Janela encerrada para {entry['id']}. O envio automático foi ignorado.")
                continue
            episode = load_episode(entry)
            episode_dir.mkdir(parents=True, exist_ok=True)
            try:
                path = render(episode, episode_dir)
                if (state / "paused").exists():
                    break
                if scheduled - clock() <= MINIMUM_LEAD:
                    print(f"Janela encerrada durante a renderização de {entry['id']}.")
                    continue
                metadata = youtube_metadata(plan, entry)
                result = upload(
                    path,
                    metadata,
                    channel_id=plan["channel_id"],
                    journal=episode_dir / "upload.json",
                    credentials_dir=state / "YouTube",
                )
                video_id = result["id"]
                actual = result.get("status", {})
                expected = metadata["status"]
                verified = actual.get("privacyStatus") == expected["privacyStatus"]
                if "publishAt" in expected:
                    actual_at = actual.get("publishAt")
                    verified = verified and bool(actual_at) and (
                        datetime.fromisoformat(actual_at) == datetime.fromisoformat(expected["publishAt"])
                    )
                write_json(result_path, {"id": video_id, "confirmed_at": clock().isoformat(), "verified": verified})
                if not verified:
                    failures.append(f"{entry['id']}: confira o horário e a visibilidade no YouTube Studio.")
                print(f"Vídeo recebido pelo YouTube: https://www.youtube.com/watch?v={video_id}")
            except YouTubeError as error:
                if error.reason == "uploadLimitExceeded":
                    deferred = clock() + timedelta(days=1)
                    write_json(state / "upload_deferred_until.json", deferred.isoformat())
                    print(f"Limite diário do YouTube. A próxima tentativa pode ocorrer a partir de {deferred.astimezone(BRT).isoformat()}.")
                    break
                failures.append(f"{entry['id']}: {error}")
                if error.reason == "invalid_grant":
                    break
            except (RuntimeError, OSError, ValueError) as error:
                failures.append(f"{entry['id']}: {error}")
        if failures:
            raise ValueError("\n".join(failures))


def lazy_render(episode, directory):
    from render_video import render_episode

    if episode.get("narration"):
        from narration import synthesize
        return render_episode(episode, directory, narrate=synthesize)
    return render_episode(episode, directory)


def prepared_path(episode, directory):
    if "video_sha256" in episode:
        return directory / "prepared" / f"{episode['video_sha256']}.mp4"
    cache = digest(episode)
    if episode.get("narration"):
        from narration import VOICE_REVISION
        from render_video import RENDER_VERSION
        cache = digest((episode, RENDER_VERSION, VOICE_REVISION))
    return directory / cache / f"{episode['id']}.mp4"


def prepared_render(episode, directory):
    from render_video import probe_video

    path = prepared_path(episode, directory)
    if "video_sha256" in episode:
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != episode["video_sha256"]:
                raise ValueError("O arquivo da aula mudou após a autorização.")
    if path.is_file():
        probe_video(path, episode["variant"])
        return path
    return lazy_render(episode, path.parent)


def stage_media(plan, state):
    with state_lock(state):
        entries = validate_plan(plan)
        work = []
        for entry in entries:
            folder = state / "episodes" / entry["id"]
            if (folder / "result.json").is_file():
                continue
            work.append((load_episode(entry), folder))
        failures = []
        with ProcessPoolExecutor(max_workers=3) as pool:
            pending = {pool.submit(prepared_render, episode, folder): episode["id"] for episode, folder in work}
            for number, future in enumerate(as_completed(pending), start=1):
                try:
                    future.result()
                except (OSError, RuntimeError, ValueError) as error:
                    failures.append(f"{pending[future]}: {error}")
                if number % 10 == 0 or number == len(work):
                    print(f"{number}/{len(work)} vídeos conferidos, {len(failures)} com falha.", flush=True)
        if failures:
            raise ValueError("\n".join(failures))
        print(f"Agenda completa: {len(entries) - len(work)} envios anteriores e {len(work)} vídeos locais prontos.")


def show_status(state):
    receipt = state / "approved.json"
    if not receipt.exists():
        print("Aguardando autorização de um lote.")
        return
    if (state / "paused").exists():
        print("Fila pausada.")
    now = datetime.now(BRT)
    deferred = upload_deferred_until(state)
    if deferred and now < deferred:
        print(f"Limite diário do YouTube até {deferred.astimezone(BRT).isoformat()}.")
    for entry in read_json(receipt)["plan"]["episodes"]:
        episode_dir = state / "episodes" / entry["id"]
        result_path = episode_dir / "result.json"
        if result_path.exists():
            result = read_json(result_path)
            label = ("enviado " if result["verified"] else "conferir no Studio ") + result["id"]
        elif local_time(entry["scheduled_brt"]) - now <= MINIMUM_LEAD:
            label = "janela encerrada"
        elif (episode_dir / "upload.json").exists():
            label = "envio iniciado"
        else:
            label = "na fila"
        print(f"{entry['scheduled_brt']} | {label} | {entry['title']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=HOME_STATE, help="Pasta local de execução.")
    commands = parser.add_subparsers(dest="command", required=True)
    pilot = commands.add_parser("pilot", help="Gera os vídeos de teste localmente.")
    pilot.add_argument("--output", type=Path, default=ROOT / "outputs" / "pilot")
    pilot.add_argument("--narrate", action="store_true", help="Usa a voz em português brasileiro.")
    plan = commands.add_parser("plan", help="Monta agenda editável, sem publicar.")
    plan.add_argument("--start", type=date.fromisoformat, default=next_monday(datetime.now(BRT).date()))
    plan.add_argument("--weeks", type=int, default=8)
    plan.add_argument("--short-from", type=int, default=1)
    plan.add_argument("--long-from", type=int, default=1)
    plan.add_argument("--channel-id", help="ID do canal para validar a agenda.")
    plan.add_argument("--visibility", choices=sorted(VISIBILITIES), default="private")
    plan.add_argument("--narrate", action="store_true", help="Inclui narração em português brasileiro.")
    plan.add_argument("--upload-ahead", action="store_true", help="Antecipa envios com publicação agendada.")
    plan.add_argument("--output", type=Path, default=ROOT / "outputs" / "agenda.json")
    extend = commands.add_parser("extend", help="Amplia a agenda e adiciona voz aos vídeos pendentes.")
    extend.add_argument("agenda", type=Path)
    extend.add_argument("--weeks", type=int, default=53)
    extend.add_argument("--output", type=Path, required=True)
    stage = commands.add_parser("stage", help="Renderiza e verifica toda a fila localmente.")
    stage.add_argument("agenda", type=Path)
    permission = commands.add_parser("approve", help="Autoriza explicitamente o lote escolhido.")
    permission.add_argument("agenda", type=Path)
    commands.add_parser("run", help="Processa o lote autorizado na janela programada.")
    commands.add_parser("status", help="Mostra a fila autorizada.")
    commands.add_parser("pause", help="Suspende novos envios sem apagar a fila.")
    args = parser.parse_args()

    try:
        if args.command == "pilot":
            for variant in ("short", "long"):
                episode = build_episode(1, variant)
                if args.narrate:
                    episode["narration"] = True
                print(lazy_render(episode, args.output))
                write_json(args.output / f"{variant}.json", episode)
        elif args.command == "plan":
            if args.output.exists():
                raise ValueError("Este arquivo de agenda já existe. Escolha outro nome para preservar a revisão.")
            draft = make_plan(args.start, args.weeks, args.short_from, args.long_from)
            if args.upload_ahead and args.visibility != "public":
                raise ValueError("O envio antecipado exige --visibility public.")
            draft["visibility"] = args.visibility
            if args.upload_ahead:
                draft["upload_ahead"] = True
            if args.narrate:
                for entry in draft["episodes"]:
                    entry["narration"] = True
            if args.channel_id:
                draft["channel_id"] = args.channel_id
                validate_plan(draft)
            write_json(args.output, draft)
            print(f"{len(draft['episodes'])} episódios na agenda: {args.output}")
        elif args.command == "extend":
            if args.output.exists():
                raise ValueError("O arquivo de saída já existe. Escolha um nome novo.")
            extended = extend_plan(read_json(args.agenda), args.weeks, args.state)
            write_json(args.output, extended)
            print(f"{len(extended['episodes'])} episódios na agenda: {args.output}")
        elif args.command == "stage":
            stage_media(read_json(args.agenda), args.state)
        elif args.command == "approve":
            approve(args.agenda, args.state)
        elif args.command == "run":
            run_queue(args.state, lambda: datetime.now(timezone.utc), prepared_render, upload_video)
        elif args.command == "status":
            show_status(args.state)
        else:
            args.state.mkdir(parents=True, exist_ok=True)
            (args.state / "paused").touch()
            print("Fila pausada. Um upload iniciado pode terminar. Confira os vídeos no YouTube Studio.")
    except (ValueError, KeyError, TypeError, OSError, CatalogExhausted, YouTubeError) as error:
        parser.exit(1, f"Erro: {error}\n")


if __name__ == "__main__":
    main()
