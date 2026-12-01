"""Consent and resumable uploads for a single owner-operated YouTube channel."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import webbrowser

from work_state import STATE_DIR

TOKEN_URL = "https://oauth2.googleapis.com/token"
INSERT_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true"
SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
)
CHUNK_SIZE = 4 * 1024 * 1024
TRANSIENT = {408, 429, 500, 502, 503, 504}
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


class YouTubeError(RuntimeError):
    """A safe-to-log error about YouTube authorization or uploading."""

    def __init__(self, message, *, reason=None):
        super().__init__(message)
        self.reason = reason


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http(method, url, *, data=None, headers=None):
    request = Request(url, data=data, headers=headers or {}, method=method)
    try:
        try:
            response = build_opener(NoRedirect()).open(request, timeout=45)
        except HTTPError as error:
            response = error
        with response:
            return response.code, response.headers, response.read(1_000_000)
    except (URLError, OSError, HTTPException):
        return 503, {}, b""


def _json(raw):
    try:
        result = json.loads(raw)
    except (ValueError, UnicodeError):
        return {}
    return result if isinstance(result, dict) else {}


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump(value, handle, ensure_ascii=False, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _credential_path(credentials_dir=None):
    if credentials_dir is None:
        credentials_dir = STATE_DIR / "YouTube"
    return Path(credentials_dir).resolve() / "authorization.json"


def _stored(path, label):
    try:
        with path.open(encoding="utf-8-sig") as handle:
            value = json.load(handle)
    except (OSError, ValueError):
        raise YouTubeError(label) from None
    if not isinstance(value, dict):
        raise YouTubeError(label)
    return value


def _channel_id(channel_id):
    if not isinstance(channel_id, str) or not CHANNEL_ID.fullmatch(channel_id):
        raise YouTubeError("Informe o ID do canal do YouTube no formato UC seguido de 22 caracteres.")


def _grant(**params):
    status, _, body = _http(
        "POST",
        TOKEN_URL,
        data=urlencode(params).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    response = _json(body)
    if status != 200 or not response.get("access_token"):
        if response.get("error") == "invalid_grant":
            raise YouTubeError("A autorização do Google venceu ou foi revogada. Execute authorize novamente.",
                               reason="invalid_grant")
        raise YouTubeError(f"Falha na autorização do Google (HTTP {status}).")
    return response


def _verify_channel(channel_id, access_token):
    status, _, body = _http("GET", CHANNELS_URL, headers={"Authorization": f"Bearer {access_token}"})
    if status != 200:
        raise YouTubeError(f"Falha ao consultar o canal autorizado (HTTP {status}).")
    channels = _json(body).get("items", [])
    if len(channels) != 1:
        raise YouTubeError(f"O YouTube retornou {len(channels)} canais. O canal indicado deve ser o único autorizado.")
    if channels[0].get("id") != channel_id:
        raise YouTubeError("O Google autorizou outro canal. Selecione o canal indicado na tela do Google.")
    return channels[0].get("snippet", {}).get("title", channel_id)


def authorize(client_secrets, channel_id, credentials_dir=None):
    _channel_id(channel_id)
    client = _stored(Path(client_secrets), "Não foi possível ler o JSON do cliente OAuth.").get("installed", {})
    if not isinstance(client, dict) or not client.get("client_id") or not client.get("client_secret"):
        raise YouTubeError("Use o JSON do Google para um cliente OAuth do tipo App para computador.")
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    callback = {}

    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, format, *args):
            pass

        def do_GET(self):
            path = urlsplit(self.path)
            query = parse_qs(path.query)
            received_state = query.get("state", [""])[0]
            if path.path != "/" or not secrets.compare_digest(received_state.encode(), state.encode()):
                self.send_error(400, "Invalid callback")
                return
            callback["code"] = query.get("code", [""])[0]
            message = "Volte ao terminal para concluir a verificacao do canal.".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(message)))
            self.end_headers()
            self.wfile.write(message)

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        redirect_uri = f"http://127.0.0.1:{server.server_port}/"
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": client["client_id"], "redirect_uri": redirect_uri, "response_type": "code",
            "scope": " ".join(SCOPES), "state": state, "code_challenge": challenge,
            "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account",
        })
        if not webbrowser.open(url):
            raise YouTubeError("Abra o navegador padrão do computador para concluir a autorização.")
        deadline = time.monotonic() + 180
        while not callback and time.monotonic() < deadline:
            server.timeout = min(2, max(deadline - time.monotonic(), 0))
            server.handle_request()
    if not callback.get("code"):
        raise YouTubeError("A autorização no navegador não foi concluída em até 3 minutos.")
    identity = {"client_id": client["client_id"], "client_secret": client["client_secret"]}
    token = _grant(
        **identity, code=callback["code"], code_verifier=verifier,
        grant_type="authorization_code", redirect_uri=redirect_uri,
    )
    name = _verify_channel(channel_id, token["access_token"])
    if not token.get("refresh_token"):
        raise YouTubeError("O Google não devolveu uma autorização para trabalho em segundo plano.")
    _write(_credential_path(credentials_dir), {
        **identity, "channel_id": channel_id, "refresh_token": token["refresh_token"],
    })
    return name


def check_channel(channel_id, credentials_dir=None):
    _channel_id(channel_id)
    auth = _stored(_credential_path(credentials_dir), "Conecte o canal com youtube_upload.py authorize.")
    fields = ("client_id", "client_secret", "refresh_token")
    if auth.get("channel_id") != channel_id or any(not auth.get(key) for key in fields):
        raise YouTubeError("A autorização local não corresponde ao canal indicado.")
    token = _grant(**{key: auth[key] for key in fields}, grant_type="refresh_token")
    return _verify_channel(channel_id, token["access_token"]), token["access_token"]


def _metadata(metadata):
    required = {"snippet", "status"}
    if not isinstance(metadata, dict) or not required <= set(metadata) <= required | {"paidProductPlacementDetails"}:
        raise YouTubeError("Informe snippet e status do vídeo.")
    snippet, status = metadata["snippet"], metadata["status"]
    if not isinstance(snippet, dict) or not isinstance(status, dict):
        raise YouTubeError("Formato inválido para snippet ou status do vídeo.")
    if "paidProductPlacementDetails" in metadata:
        placement = metadata["paidProductPlacementDetails"]
        if (not isinstance(placement, dict) or set(placement) != {"hasPaidProductPlacement"}
                or type(placement["hasPaidProductPlacement"]) is not bool):
            raise YouTubeError("Informe se o vídeo tem promoção paga.")
    title, description = snippet.get("title"), snippet.get("description")
    if (not isinstance(title, str) or not title.strip() or len(title) > 100 or "<" in title or ">" in title
            or not isinstance(description, str) or len(description.encode("utf-8")) > 5000
            or "<" in description or ">" in description):
        raise YouTubeError("Revise o título (até 100 caracteres) e a descrição (até 5.000 bytes).")
    if status.get("privacyStatus") not in ("private", "unlisted", "public"):
        raise YouTubeError("Escolha a visibilidade private, unlisted ou public.")
    if any(type(status.get(key)) is not bool for key in ("selfDeclaredMadeForKids", "containsSyntheticMedia")):
        raise YouTubeError("Informe explicitamente as classificações de conteúdo infantil e sintético.")
    if "publishAt" not in status:
        return None
    try:
        when = datetime.fromisoformat(status["publishAt"].replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        raise YouTubeError("Use data e hora ISO 8601 com fuso para o agendamento.") from None
    if when.utcoffset() is None or status["privacyStatus"] != "private":
        raise YouTubeError("O agendamento requer horário com fuso e visibilidade private.")
    return when


def _session_url(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc not in ("www.googleapis.com", "youtube.googleapis.com",
                                                        "upload.youtube.com")
            or not parts.path.startswith("/upload/") or not parts.query or parts.fragment):
        raise YouTubeError("O YouTube devolveu um endereço de envio inesperado.")
    return url


def _next_offset(headers, total):
    received = headers.get("Range")
    if not received:
        return 0
    match = re.fullmatch(r"bytes=0-(\d+)", received)
    if not match or int(match[1]) >= total - 1:
        raise YouTubeError("A posição devolvida pelo YouTube não é conclusiva. Confira no Studio.")
    return int(match[1]) + 1


def _failure(action, status, body):
    error = _json(body).get("error", {})
    errors = error.get("errors", []) if isinstance(error, dict) else []
    reason = errors[0].get("reason", "") if errors else ""
    reason = reason if re.fullmatch(r"[A-Za-z0-9_]{1,80}", reason) else None
    suffix = f", {reason}" if reason else ""
    return YouTubeError(f"Falha ao {action} no YouTube (HTTP {status}{suffix}).", reason=reason)


def upload_video(path, metadata, *, channel_id, journal, credentials_dir=None):
    """Send or resume one MP4. Caller serializes each journal and retains it after upload."""
    _channel_id(channel_id)
    when = _metadata(metadata)
    path, journal = Path(path), Path(journal)
    if path.suffix.lower() != ".mp4" or not path.is_file() or path.stat().st_size == 0:
        raise YouTubeError("O arquivo MP4 para envio está ausente ou vazio.")
    payload = json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    with path.open("rb") as video:
        total = os.fstat(video.fileno()).st_size
        digest = hashlib.sha256(channel_id.encode() + b"\0" + payload)
        for block in iter(lambda: video.read(CHUNK_SIZE), b""):
            digest.update(block)
        signature = digest.hexdigest()
        record = {}
        if journal.exists():
            record = _stored(journal, "O registro de envio está ilegível. Confira no Studio.")
            if set(record) not in ({"signature", "session"}, {"signature", "result"}):
                raise YouTubeError("O registro de envio está incompleto. Confira no Studio.")
            if record["signature"] != signature:
                raise YouTubeError("O vídeo, os dados ou o canal mudaram após iniciar o envio.")
        if "result" in record:
            return record["result"]
        _, token = check_channel(channel_id, credentials_dir)
        auth = {"Authorization": f"Bearer {token}"}
        session = record.get("session")
        if not session:
            if when and when <= datetime.now(timezone.utc):
                raise YouTubeError("O horário de publicação deve estar no futuro.")
            upload_url = f"{INSERT_URL}?{urlencode({'part': ','.join(sorted(metadata)), 'uploadType': 'resumable'})}"
            status, headers, body = _http("POST", upload_url, data=payload, headers={
                **auth, "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(total), "X-Upload-Content-Type": "video/mp4",
            })
            if status not in (200, 201):
                raise _failure("iniciar o envio", status, body)
            session = _session_url(headers.get("Location", ""))
            _write(journal, {"signature": signature, "session": session})
        else:
            session = _session_url(session)

        offset, last_confirmed, attempts = None, -1, 0
        while attempts < 5:
            if offset is None:
                data, content_range = b"", f"bytes */{total}"
            else:
                if when and when <= datetime.now(timezone.utc):
                    raise YouTubeError("O horário expirou antes de concluir o envio. Confira no Studio.")
                video.seek(offset)
                data = video.read(CHUNK_SIZE)
                if not data:
                    raise YouTubeError("O arquivo foi alterado durante o envio.")
                content_range = f"bytes {offset}-{offset + len(data) - 1}/{total}"
            status, headers, body = _http("PUT", session, data=data, headers={
                **auth, "Content-Type": "video/mp4", "Content-Range": content_range,
            })
            if status in (200, 201):
                result = _json(body)
                if (not VIDEO_ID.fullmatch(result.get("id", ""))
                        or result.get("snippet", {}).get("channelId") != channel_id):
                    raise YouTubeError("O YouTube não confirmou o ID e o canal do vídeo. Confira no Studio.")
                _write(journal, {"signature": signature, "result": result})
                return result
            if status == 308:
                next_offset = _next_offset(headers, total)
                attempts = attempts + 1 if next_offset <= last_confirmed else 0
                last_confirmed = max(last_confirmed, next_offset)
                offset = next_offset
            elif status in TRANSIENT:
                time.sleep(min(2 ** attempts, 16))
                attempts += 1
                offset = None
            elif status in (404, 410):
                raise YouTubeError("A sessão expirou. Confira no Studio antes de reiniciar o envio para evitar duplicata.")
            else:
                raise _failure("continuar o envio", status, body)
    raise YouTubeError("Envio interrompido. A próxima execução retomará a mesma sessão.")


def _revoke():
    path = _credential_path()
    auth = _stored(path, "Não há autorização local para revogar.")
    status, _, _ = _http(
        "POST", "https://oauth2.googleapis.com/revoke", data=urlencode({"token": auth["refresh_token"]}).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if status != 200:
        raise YouTubeError(f"O Google não confirmou a revogação (HTTP {status}). Use as permissões da Conta Google.")
    path.unlink()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(required=True, dest="action")
    enable = commands.add_parser("authorize", help="Conectar um canal pelo consentimento do Google.")
    enable.add_argument("--client-secrets", type=Path, required=True)
    enable.add_argument("--channel-id", required=True)
    check = commands.add_parser("check", help="Conferir a autorização sem enviar vídeo.")
    check.add_argument("--channel-id", required=True)
    commands.add_parser("revoke", help="Revogar a autorização deste aplicativo junto ao Google.")
    args = cli.parse_args()
    try:
        if args.action == "authorize":
            name = authorize(args.client_secrets, args.channel_id)
        elif args.action == "check":
            name, _ = check_channel(args.channel_id)
        else:
            _revoke()
            print("Autorização revogada.")
            return 0
        print(f"Canal autorizado: {name} ({args.channel_id})")
        return 0
    except (OSError, YouTubeError) as error:
        print(f"YouTube: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
