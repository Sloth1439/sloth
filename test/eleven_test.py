# eleven_test.py — Hume TTS quickstart‑aligned streaming test (no file writes)
# - If HUME_VOICE_NAME is set, uses that library/custom voice by name.
# - Otherwise, seeds a temporary voice from a short line, saves it, and streams with it.
# - Plays audio live via PyAudio (48 kHz, mono, 16‑bit PCM).

import os, sys, asyncio, base64, time
from contextlib import contextmanager
from typing import Generator, Protocol
from dotenv import load_dotenv
from hume import AsyncHumeClient
from hume.tts import (
    FormatPcm,
    PostedContextWithGenerationId,
    PostedUtterance,
    PostedUtteranceVoiceWithName,
)

load_dotenv("/Users/max/Downloads/mac_mini_project/hume.env")
API = os.getenv("HUME_API_KEY")
VOICE_NAME = os.getenv("HUME_VOICE_NAME")  # if provided, we use it directly
VOICE_DESC = os.getenv("HUME_VOICE_DESCRIPTION")  # optional acting instructions

# ---------- Audio output helpers ----------
class AudioPlayer(Protocol):
    def send_audio(self, audio_bytes: bytes) -> None: ...
    def close(self) -> None: ...

class PyaudioPlayer:
    def __init__(self, stream):
        self.stream = stream
    def send_audio(self, audio_bytes: bytes) -> None:
        self.stream.write(audio_bytes)
    def close(self) -> None:
        self.stream.stop_stream(); self.stream.close()

class DummyAudioPlayer:
    def send_audio(self, audio_bytes: bytes) -> None:
        pass
    def close(self) -> None:
        pass

@contextmanager
def get_audio_player() -> Generator[AudioPlayer, None, None]:
    try:
        import pyaudio
        pa = pyaudio.PyAudio()
        stream = pa.open(
            format=pa.get_format_from_width(2),
            channels=1,
            rate=48000,
            output=True,
        )
        player = PyaudioPlayer(stream)
        try:
            yield player
        finally:
            try:
                player.close()
            finally:
                pa.terminate()
    except Exception as e:
        print(f"[WARN] PyAudio unavailable ({e}); skipping playback.")
        yield DummyAudioPlayer()

# ---------- Core logic ----------
async def quick_seed_voice(hume: AsyncHumeClient) -> tuple[str, str]:
    """Create a short sample to seed a new voice and save it to your library.
    Returns (voice_name, generation_id).
    """
    seed_line = os.getenv("HUME_SEED_LINE") or "Seeding a new clear, friendly voice."
    seed_desc = os.getenv("HUME_SEED_DESCRIPTION") or "clear, friendly, neutral pace"
    # Generate one sample (non‑streaming JSON path)
    speech = await hume.tts.synthesize_json(
        utterances=[
            PostedUtterance(
                description=seed_desc,
                text=seed_line,
            )
        ],
        num_generations=1,
    )
    gen_id = speech.generations[0].generation_id
    voice_name = os.getenv("HUME_TEMP_VOICE_NAME") or f"seeded-{int(time.time())}"
    await hume.tts.voices.create(name=voice_name, generation_id=gen_id)
    return voice_name, gen_id

async def stream_once(hume: AsyncHumeClient, text_blocks: list[str], *, voice_name: str, context_gen_id: str | None = None) -> int:
    voice = PostedUtteranceVoiceWithName(name=voice_name)
    utterances = [
        PostedUtterance(text=blk, voice=voice, description=VOICE_DESC) for blk in text_blocks
    ]
    kwargs = {
        "utterances": utterances,
        "format": FormatPcm(type="pcm"),
    }
    if context_gen_id:
        kwargs["context"] = PostedContextWithGenerationId(generation_id=context_gen_id)

    got = 0
    t0 = time.time()
    with get_audio_player() as player:
        async for snippet in hume.tts.synthesize_json_streaming(**kwargs):
            if not snippet.audio:
                continue
            pcm = base64.b64decode(snippet.audio)
            player.send_audio(pcm)
            got += 1
            if got == 1:
                print(f"[INFO] First audio chunk at {time.time() - t0:.2f}s")
    print(f"[OK] Streamed {got} chunks.")
    return got

async def main():
    if not API:
        print("[ERR] HUME_API_KEY missing in hume.env"); return

    hume = AsyncHumeClient(api_key=API)

    # Text to read (split into small blocks for snappier chunking)
    raw = " ".join(sys.argv[1:]).strip() or "This is a quick Hume text to speech streaming test."
    # split roughly every ~120 chars to encourage earlier first chunks
    blocks = []
    while raw:
        blocks.append(raw[:120])
        raw = raw[120:]

    # Use provided VOICE_NAME, or seed a new one automatically
    context_gen_id = None
    if VOICE_NAME:
        print(f"[INFO] Using existing voice name: {VOICE_NAME}")
        voice_name = VOICE_NAME
    else:
        print("[INFO] No HUME_VOICE_NAME set — seeding a temporary voice…")
        voice_name, context_gen_id = await quick_seed_voice(hume)
        print(f"[INFO] Seeded and saved voice: {voice_name}")

    # Stream with the chosen voice, optionally using prior generation for consistency
    await stream_once(hume, blocks, voice_name=voice_name, context_gen_id=context_gen_id)

if __name__ == "__main__":
    asyncio.run(main())