"""Dublagem local em português brasileiro com uma voz de licença rastreável."""

from functools import lru_cache
import hashlib
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen

from piper import PiperVoice, SynthesisConfig
from work_state import STATE_DIR


VOICE_ID = "pt_BR-cadu-medium"
VOICE_REVISION = "e9ab671f2a0e50a701b34361136ba3e6a3a9eb0c"
VOICE_DIR = STATE_DIR / "Voice"
VOICE_URL = (
    f"https://huggingface.co/rhasspy/piper-voices/resolve/{VOICE_REVISION}"
    "/pt/pt_BR/cadu/medium"
)
FILES = {
    f"{VOICE_ID}.onnx": "d5a662e3f606d5a49dd29ba9ce90c304ae45dd9543f8b0c773bcb0de282499de",
    f"{VOICE_ID}.onnx.json": "9fa837b7c1237ea5978bcd7be38c130798e8faa064f754873bb4ce5fc498bd88",
    "MODEL_CARD": "ccd97b4369f50e6fba3a4fb730643ef2675f87b43c5d22298404c58f8204a375",
}


def matches(path, expected_hash):
    if not path.is_file():
        return False
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest() == expected_hash


def install():
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        path = VOICE_DIR / name
        if matches(path, expected):
            continue
        with tempfile.NamedTemporaryFile(dir=VOICE_DIR, delete=False) as file:
            temporary = Path(file.name)
            try:
                with urlopen(f"{VOICE_URL}/{name}", timeout=90) as response:
                    shutil.copyfileobj(response, file)
                file.close()
                if not matches(temporary, expected):
                    raise RuntimeError(f"A origem da voz não corresponde ao arquivo esperado: {name}.")
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)


@lru_cache(maxsize=1)
def voice():
    if not all(matches(VOICE_DIR / name, expected) for name, expected in FILES.items()):
        raise RuntimeError("Voz em português ausente ou inválida. Execute narration.py.")
    return PiperVoice.load(VOICE_DIR / f"{VOICE_ID}.onnx")


def synthesize(text: str) -> bytes:
    text = text.strip().replace("km²", "quilômetros quadrados").replace(" km", " quilômetros")
    if not text:
        raise ValueError("A fala precisa de texto.")
    config = SynthesisConfig(volume=0.85, noise_scale=0.5, noise_w_scale=0.333)
    parts = []
    for chunk in voice().synthesize(text, syn_config=config):
        if (chunk.sample_rate, chunk.sample_width, chunk.sample_channels) != (22050, 2, 1):
            raise RuntimeError("A voz não gerou áudio mono de 22.050 Hz.")
        parts.append(chunk.audio_int16_bytes)
    audio = b"".join(parts)
    if len(audio) < 2205 * 2 or len(audio) % 2:
        raise RuntimeError("A voz gerou áudio vazio ou incompleto.")
    return audio


if __name__ == "__main__":
    install()
    print(f"Voz verificada: {VOICE_ID}.")
