import os
import time
import wave
import struct
import pvporcupine
import pyaudio

try:
    import whisper  # pip install -U openai-whisper ; requires ffmpeg
    _HAS_WHISPER = True
except Exception:
    _HAS_WHISPER = False

# ---------------------------
# Config
# ---------------------------
ACCESS_KEY = os.getenv("PV_ACCESS_KEY", "coPOGdf+sa8UEsx3YxGM3NMZv+QtBMF7qL24FjncY2dVQ4V3SShYvA==")
WAKE_WORD = os.getenv("WAKE_WORD", "computer")  # built-in Porcupine keywords: "computer", "jarvis", etc.
MIC_DEVICE_INDEX = os.getenv("MIC_DEVICE_INDEX")  # optional: set a specific PyAudio input device index

# Recording params
MAX_RECORD_SECONDS = float(os.getenv("MAX_RECORD_SECONDS", 12))
SILENCE_HOLD_SECONDS = float(os.getenv("SILENCE_HOLD_SECONDS", 0.8))
RMS_SILENCE_THRESHOLD = int(os.getenv("RMS_SILENCE_THRESHOLD", 500))  # tweak if it cuts early/late

# ---------------------------
# Helpers
# ---------------------------

def _pcm_rms(pcm_bytes: bytes) -> float:
    """Compute RMS on 16‑bit mono PCM bytes."""
    count = len(pcm_bytes) // 2
    if count == 0:
        return 0.0
    unpacked = struct.unpack("<" + ("h" * count), pcm_bytes)
    # fast integer RMS
    acc = 0
    for s in unpacked:
        acc += s * s
    mean = acc / count
    return mean ** 0.5


def _record_until_silence(stream, sample_rate, frame_len, silence_hold_s, rms_thresh, max_secs):
    """Read frames from `stream` until we observe `silence_hold_s` of continuous silence,
    or until `max_secs` is reached. Returns raw PCM bytes."""
    frames = []
    silent_frames_needed = max(1, int((silence_hold_s * sample_rate) // frame_len))
    silent_streak = 0
    frames_per_second = max(1, sample_rate // frame_len)
    max_frames = int(max_secs * frames_per_second)

    for i in range(max_frames):
        chunk = stream.read(frame_len, exception_on_overflow=False)
        frames.append(chunk)
        rms = _pcm_rms(chunk)
        if rms < rms_thresh:
            silent_streak += 1
        else:
            silent_streak = 0
        if silent_streak >= silent_frames_needed and i > 5:
            break
    return b"".join(frames)


def _save_wav(path, pcm_bytes, sample_rate):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16‑bit
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)


# ---------------------------
# Main
# ---------------------------

def main():
    # Init Porcupine
    porcupine = pvporcupine.create(access_key=ACCESS_KEY, keywords=[WAKE_WORD])

    pa = pyaudio.PyAudio()

    # Optional device selection
    device_index = None
    if MIC_DEVICE_INDEX is not None and str(MIC_DEVICE_INDEX).strip() != "":
        try:
            device_index = int(MIC_DEVICE_INDEX)
        except ValueError:
            device_index = None

    stream = pa.open(
        rate=porcupine.sample_rate,
        channels=1,
        format=pyaudio.paInt16,
        input=True,
        input_device_index=device_index,
        frames_per_buffer=porcupine.frame_length,
    )

    print(f"[WAKE] Listening for wake word '{WAKE_WORD}' at {porcupine.sample_rate} Hz… (Ctrl+C to quit)")
    if device_index is not None:
        print(f"[AUDIO] Using input device index: {device_index}")

    # Prepare Whisper (optional)
    model = None
    if _HAS_WHISPER:
        model_name = os.getenv("WHISPER_MODEL", "base.en")
        print(f"[ASR] Loading Whisper model '{model_name}'…")
        model = whisper.load_model(model_name)
    else:
        print("[ASR] 'openai-whisper' not installed. Install with: pip install -U openai-whisper ; and 'brew install ffmpeg'")

    try:
        last_detect_time = 0.0
        debounce_s = 1.0
        while True:
            # Read a frame for Porcupine
            pcm = stream.read(porcupine.frame_length, exception_on_overflow=False)
            pcm_i16 = struct.unpack_from(
                "<" + ("h" * porcupine.frame_length), pcm
            )
            result = porcupine.process(pcm_i16)

            if result >= 0:
                now = time.time()
                if now - last_detect_time < debounce_s:
                    continue
                last_detect_time = now
                print(f"\n[WAKE] Wake word '{WAKE_WORD}' detected! Start speaking…")

                # Record until silence
                audio_pcm = _record_until_silence(
                    stream,
                    porcupine.sample_rate,
                    porcupine.frame_length,
                    SILENCE_HOLD_SECONDS,
                    RMS_SILENCE_THRESHOLD,
                    MAX_RECORD_SECONDS,
                )

                # Save temp WAV
                tmp_path = os.path.join(os.getcwd(), "wake_capture.wav")
                _save_wav(tmp_path, audio_pcm, porcupine.sample_rate)
                dur_sec = len(audio_pcm) / 2 / porcupine.sample_rate
                print(f"[REC] Saved {dur_sec:.2f}s of audio → {tmp_path}")

                # Transcribe
                if _HAS_WHISPER and model is not None:
                    print("[ASR] Transcribing…")
                    result = model.transcribe(tmp_path, fp16=False)
                    text = (result.get("text") or "").strip()
                    if text:
                        print(f"[ASR] You said: {text}")
                    else:
                        print("[ASR] (no speech detected or empty transcript)")
                else:
                    print("[ASR] Skipped (Whisper not available). Install deps for transcription.")

                print("[WAKE] Listening again…")

    except KeyboardInterrupt:
        print("\n[EXIT] Stopping…")

    finally:
        try:
            stream.stop_stream()
            stream.close()
        except Exception:
            pass
        pa.terminate()
        porcupine.delete()


if __name__ == "__main__":
    main()