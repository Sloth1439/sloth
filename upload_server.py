#!/usr/bin/env python3
from flask import jsonify, request, redirect, url_for, Flask, render_template, Response, send_from_directory, send_file
import socket
import itertools
from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from elevenlabs import play
from rotary_page import bp as rotary_bp
from oscope_page import bp as oscope_bp
import os
from werkzeug.utils import secure_filename
import serial
import time
import json
import threading
import requests
from yt_dlp import YoutubeDL
from urllib.parse import quote      # add near imports
import pvporcupine
import pyaudio
import struct
import numpy as np
import sounddevice as sd
from PIL import Image, ImageDraw
import io
import mimetypes
import re
import queue
from collections import deque
import webrtcvad
import wave
import tempfile
import asyncio
import base64
import sys
import subprocess
from pathlib import Path
from hume.client import HumeClient
from hume.tts import (
    PostedUtterance,
    FormatPcm,
    PostedUtteranceVoiceWithName,
    PostedUtteranceVoiceWithId,
)

# === Hume speech output: write WAVs then auto‑play via macOS `afplay` ===
# We write one WAV per utterance into a temp folder and play them sequentially.
SPEECH_OUT_DIR = Path(tempfile.gettempdir()) / f"hume-wavs-{int(time.time()*1000)}"
SPEECH_OUT_DIR.mkdir(parents=True, exist_ok=True)

SPEECH_QUEUE: queue.Queue[Path] = queue.Queue()

def _playback_worker():
    while True:
        wav_path = SPEECH_QUEUE.get()
        try:
            if sys.platform == "darwin":
                # Use the system player so audio always routes to the current default output device
                print(f"[TTS] Playing via afplay: {wav_path}")
                rc = subprocess.run(["afplay", str(wav_path)], check=False).returncode
                print(f"[TTS] afplay finished (rc={rc}): {wav_path}")
            else:
                print(f"[TTS] Non‑macOS platform {sys.platform}; wrote {wav_path} but did not auto‑play.")
        finally:
            SPEECH_QUEUE.task_done()

# Start the playback worker thread once at import time
threading.Thread(target=_playback_worker, daemon=True).start()


# Determine host URL for handshake (robust on macOS where gethostname may not resolve)
def _get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # No traffic is actually sent; this coerces the OS to select an active interface
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        # Fallback to loopback if offline
        return "127.0.0.1"


# Internal/advertised host URLs
HOST_URL_INTERNAL = "http://127.0.0.1:5000"  # stable loopback for local requests
ADVERTISED_HOST = os.getenv("ADVERTISED_HOST") or f"http://{_get_local_ip()}:5000"
print(f"[MAC] ADVERTISED_HOST set to {ADVERTISED_HOST}")


load_dotenv("/Users/max/Downloads/mac_mini_project/elevenLabs.env")
# Load Hume TTS API key from a separate env file
load_dotenv("/Users/max/Downloads/mac_mini_project/hume.env")

elevenlabs = ElevenLabs(
    api_key=os.getenv("ELEVENLABS_API_KEY"),
)

# --- Hume TTS config ---
HUME_API_KEY = os.getenv("HUME_API_KEY")
HUME_VOICE_NAME = os.getenv("HUME_VOICE_NAME") or os.getenv("HUME_VOICE_ID") or "Colton Rivers"
print(f"[TTS] Using Hume voice: {HUME_VOICE_NAME}")

# --- ElevenLabs (SFX only) ---
elevenlabs = ElevenLabs(
    api_key=os.getenv("ELEVENLABS_API_KEY"),
)


def _hume_stream_and_play(text: str):
    """
    Use Hume TTS (Octave) to synthesize speech, save it as a single 48kHz mono 16‑bit WAV,
    and enqueue it for playback via `afplay`.
    """
    if not text:
        return
    if not HUME_API_KEY:
        print("[TTS] HUME_API_KEY not set")
        return

    # --- SYNC implementation using HumeClient (matches official guide) ---
    voice_ref = (HUME_VOICE_NAME or "").strip()
    if not voice_ref:
        voice_ref = "aristocrat"
        print("[TTS] No voice configured; defaulting to Hume library voice 'aristocrat' (provider=HUME_AI)")

    # Build a voice object: UUIDs use ID, otherwise use name; provider MUST be HUME_AI for library voices
    is_uuid = bool(re.match(r"^[0-9a-fA-F-]{36}$", voice_ref))
    voice_obj = (
        PostedUtteranceVoiceWithId(id=voice_ref, provider="HUME_AI")
        if is_uuid else
        PostedUtteranceVoiceWithName(name=voice_ref, provider="HUME_AI")
    )

    try:
        client = HumeClient(api_key=HUME_API_KEY)
        result = client.tts.synthesize_json(
            utterances=[
                PostedUtterance(
                    text=text,
                    voice=voice_obj,
                    # Optional acting direction — same as your working test
                    description="A refined, British aristocrat",
                )
            ],
        )
    except Exception as e:
        print(f"[TTS] synthesize_json error: {e}")
        return

    # Extract base64 audio (Hume returns a full WAV for non‑streaming by default)
    try:
        b64 = result.generations[0].audio
        if not b64:
            print("[TTS] No audio returned in generations[0].audio")
            return
        wav_bytes = base64.b64decode(b64)
    except Exception as e:
        print(f"[TTS] decode error: {e}")
        return

    # Write WAV and enqueue for playback (no text in filename)
    fname = f"speech_{int(time.time()*1000)}.wav"
    wav_path = SPEECH_OUT_DIR / fname
    try:
        with open(wav_path, 'wb') as f:
            f.write(wav_bytes)
        print(f"[TTS] Wrote {wav_path} ({len(wav_bytes)} bytes)")
        print(f"[TTS] Enqueue for playback: {wav_path}")
        SPEECH_QUEUE.put(wav_path)
    except Exception as e:
        print(f"[TTS] Failed writing WAV: {e}")


def _speak_async(text: str):
    if not text:
        return
    try:
        _hume_stream_and_play(text)
    except Exception as e:
        print(f"[TTS] Hume TTS error: {e}")

def speak_text(text: str):
    """Fire‑and‑forget TTS: synthesize to WAV, then auto‑play via the queue worker."""
    try:
        threading.Thread(target=_speak_async, args=(text,), daemon=True).start()
    except Exception as e:
        print(f"[TTS] Failed to start TTS thread: {e}")



# --- ElevenLabs SFX REST helper (SFX ONLY; speech handled by Hume) ---
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")

ALLOWED_SFX_OUTPUT_FORMATS = {
    "mp3_22050_32","mp3_44100_32","mp3_44100_64","mp3_44100_96",
    "mp3_44100_128","mp3_44100_192","pcm_8000","pcm_16000","pcm_22050",
    "pcm_24000","pcm_44100","pcm_48000","ulaw_8000","alaw_8000",
    "opus_48000_32","opus_48000_64","opus_48000_96","opus_48000_128",
    "opus_48000_192"
}

def generate_sound_effect_rest(
    text: str,
    duration_seconds: float | None = None,
    prompt_influence: float | None = 0.3,
    output_format: str = "mp3_44100_128",
) -> tuple[str, str]:
    """
    Call ElevenLabs REST /v1/sound-generation to create a sound effect.
    Returns (filename, saved_path). Raises Exception on failure.
    """
    if not ELEVENLABS_API_KEY:
        raise RuntimeError("ELEVENLABS_API_KEY not set")

    if output_format not in ALLOWED_SFX_OUTPUT_FORMATS:
        raise ValueError(f"Invalid output_format '{output_format}'")

    url = "https://api.elevenlabs.io/v1/sound-generation"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
    }
    params = {"output_format": output_format}
    payload = {
        "text": text,
        "duration_seconds": duration_seconds,
        "prompt_influence": prompt_influence,
    }

    r = requests.post(url, headers=headers, params=params, json=payload, stream=True, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text}")

    # pick extension from format
    ext = "mp3" if output_format.startswith("mp3") else (
        "wav" if output_format.startswith("pcm") else (
            "opus" if output_format.startswith("opus") else (
                "ulaw" if output_format.startswith("ulaw") else (
                    "alaw" if output_format.startswith("alaw") else "bin"
                )
            )
        )
    )

    safe_base = secure_filename((text[:60] or "sfx"))
    timestamp = int(time.time())
    filename = f"{safe_base}_{timestamp}.{ext}"
    out_path = os.path.join(DOWNLOAD_FOLDER, filename)

    with open(out_path, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)

    return filename, out_path

def _sfx_mime_for_format(fmt: str) -> str:
    """Return an appropriate audio MIME type for the ElevenLabs output_format."""
    if fmt.startswith("mp3"):
        return "audio/mpeg"
    if fmt.startswith("opus"):
        # Most browsers expect Opus inside Ogg container; ElevenLabs returns raw Opus stream.
        # Use audio/ogg;codecs=opus for best compatibility, but fall back to audio/opus.
        return "audio/ogg"
    if fmt.startswith("pcm"):
        # raw PCM is typically WAV when wrapped; here it's raw — browsers won't play raw PCM.
        # Keep for completeness; clients should prefer mp3_* formats.
        return "audio/wav"
    if fmt.startswith("ulaw") or fmt.startswith("alaw"):
        return "audio/basic"
    return "application/octet-stream"

# --- Local LLM Server Configuration ---
# Compute local_ip for LM_SERVER_URL
import socket
hostname = socket.gethostname()
local_ip = socket.gethostbyname(hostname)
LM_SERVER_URL = f'http://{local_ip}:1234'
MODEL_NAME = 'deepseek-r1-distill-qwen-7b'


try:
    import whisper  # openai-whisper
    WHISPER_AVAILABLE = True
except Exception:
    whisper = None
    WHISPER_AVAILABLE = False

PORCUPINE_API_KEY = 'coPOGdf+sa8UEsx3YxGM3NMZv+QtBMF7qL24FjncY2dVQ4V3SShYvA=='
YOUTUBE_API_KEY = 'AIzaSyAHG5w2d3AgRzjAHno6-R3hdkTY91-HE0c' 
DOWNLOAD_FOLDER = 'downloads'
UPLOAD_FOLDER = 'uploads'




app = Flask(__name__, template_folder='templates')

app.register_blueprint(rotary_bp)
app.register_blueprint(oscope_bp)

os.makedirs('uploads', exist_ok=True)
os.makedirs('downloads', exist_ok=True)

# SERIAL CONFIGURATION
SERIAL_PORT = '/dev/cu.usbserial-A10LOKFK'
BAUD_RATE = 115200

ser = None
try:
    ser = serial.Serial(
            SERIAL_PORT,
            BAUD_RATE,
            timeout=1,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            xonxoff=False,   # disable software flow control
            rtscts=False,    # disable hardware RTS/CTS
            dsrdtr=False     # disable DSR/DTR
        )
    time.sleep(2)
    time.sleep(2)
except Exception as e:
    print(f"[ERROR] Could not open serial port: {e}")


print(f"[MAC] Serial port {'available' if ser else 'unavailable'} on {SERIAL_PORT}")

# --- SECOND SERIAL (Sensor) ---
# Prefer env override; default to the usbmodem device you probed.
SENSOR_SERIAL_PORT = os.getenv('SENSOR_SERIAL_PORT') or '/dev/cu.usbmodem3101'
BAUD_RATE_SENSOR = 115200

ser_sensor = None

def _sensor_port_candidates():
    """
    Return a preference-ordered list of candidate sensor ports.
    We prefer /dev/cu.* (callout devices) over /dev/tty.* on macOS.
    """
    import glob
    cu = sorted(glob.glob('/dev/cu.usbmodem*')) + sorted(glob.glob('/dev/cu.usbserial*'))
    tty = sorted(glob.glob('/dev/tty.usbmodem*')) + sorted(glob.glob('/dev/tty.usbserial*'))
    # De-duplicate while preserving order
    seen = set()
    out = []
    for p in [SENSOR_SERIAL_PORT] + cu + tty:
        if p and p not in seen and os.path.exists(p):
            seen.add(p); out.append(p)
    return out

def _open_sensor_serial(port):
    """Try to open the given port; return serial.Serial or None."""
    try:
        s = serial.Serial(port, BAUD_RATE_SENSOR, timeout=1)
        time.sleep(1.5)  # let it settle
        print(f"[SENSOR] Opened sensor port {port} @ {BAUD_RATE_SENSOR}")
        return s
    except Exception as e:
        print(f"[SENSOR] Could not open {port}: {e}")
        return None

# Do not open here eagerly; the listener thread will handle (re)opening and discovery.
print(f"[MAC] SENSOR desired port is {SENSOR_SERIAL_PORT} (env SENSOR_SERIAL_PORT can override)")

@app.route('/upload', methods=['POST'])
def upload_video():
    if 'file' not in request.files:
        return "No file part", 400
    file = request.files['file']
    if file.filename == '':
        return "No selected file", 400
    filename = secure_filename(file.filename)
    filepath = os.path.join('uploads', filename)
    file.save(filepath)
    return redirect('/')


@app.route('/download', methods=['GET'])
def download():
    video_id = request.args.get('video_id')
    if not video_id:
        return redirect(url_for('index'))

    # Reject placeholders or malformed IDs early (YouTube video IDs are 11 chars of [A-Za-z0-9_-])
    vid = (video_id or '').strip()
    if vid.lower() == 'undefined' or not re.fullmatch(r'[A-Za-z0-9_-]{11}', vid):
        return jsonify({'error': 'Invalid video_id'}), 400

    url = f'https://www.youtube.com/watch?v={vid}'
    thread = threading.Thread(target=download_video, args=(url,), daemon=True)
    thread.start()

    return '', 204

def perform_youtube_search(query):
    """Helper to perform YouTube search and return results list."""
    search_url = 'https://www.googleapis.com/youtube/v3/search'
    params = {
        'part': 'snippet',
        'q': query,
        'type': 'video',
        'key': YOUTUBE_API_KEY,
        'maxResults': 10
    }
    response = requests.get(search_url, params=params)
    response.raise_for_status()
    items = response.json().get('items', [])
    results = []
    for item in items:
        title = item['snippet']['title']
        video_id = item['id']['videoId']
        results.append({
            'title': f'<a href="/download?video_id={video_id}">{title}</a>',
            'video_id': video_id
        })
    return results

@app.route('/search', methods=['GET', 'POST'])
def search_results():
    query = request.args.get('q') or (request.json.get('query') if request.is_json else None)
    if not query:
        return jsonify({'error': 'Missing search query'}), 400
    try:
        results = perform_youtube_search(query)
        return jsonify(results)
    except Exception as e:
        return jsonify({'error': f'Error fetching search results: {str(e)}'}), 500
def download_video(url):
    ydl_opts = {
        'outtmpl': os.path.join(DOWNLOAD_FOLDER, '%(title)s.%(ext)s'),
        'format': 'bestvideo+bestaudio/best',
        'quiet': True,
        'no_warnings': True,
        'merge_output_format': 'mp4'
    }
    try:
        with YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
    except Exception as e:
        print(f"Download error: {e}")

@app.route('/play_video', methods=['POST'])
def play_video():
    print("[MAC] Received /play_video request")
    if request.is_json:
        data = request.get_json()
    else:
        return jsonify({"error": "Invalid content type. Must be application/json."}), 400

    filename = data.get('filename')
    folder = data.get('folder', 'downloads')
    print(f"[MAC] Extracted filename: {filename}, folder: {folder}")
    if not filename:
        return jsonify({"error": "Missing filename"}), 400
    filepath = os.path.abspath(os.path.join(folder, filename))
    print(f"[MAC] Absolute path to file: {filepath}")
    if not os.path.isfile(filepath):
        print(f"[ERROR] File does not exist: {filepath}")
        return "File not found", 404
    if ser:
        try:
            print("[MAC] Preparing to send serial play_video command")
            print(f"[MAC] Sending serial data to Pi: {json.dumps({'event': 'play_video', 'filename': filename})}")
            ser.write((json.dumps({"event": "play_video", "filename": filename}) + '\n').encode())
            ser.flush()
            return jsonify({"message": "Playback command sent to Pi"}), 200
        except Exception as e:
            return jsonify({"error": f"Failed to send serial command: {str(e)}"}), 500
    else:
        return jsonify({"error": "Serial connection not available"}), 500

wake_event = None

# --- UI event bus (SSE) for frontend widgets like the volume slider ---
ui_event = None
latest_volume = None

# --- MLX90632 live state (from Pi over serial) ---
mlx_lock = threading.Lock()
mlx_latest = {"ta_f": None, "to_f": None, "ts": 0.0, "ok": None}

@app.route('/ui_events')
def ui_events():
    """
    Server-Sent Events stream for lightweight UI updates (e.g., volume slider).
    Client JS can subscribe and react to events:
      - {"type": "volume_status", "volume": 42, "ok": true, "ts": 1736020000.0}
    """
    def event_stream():
        global ui_event
        last_sent = None
        while True:
            if ui_event != last_sent:
                yield f"data: {json.dumps(ui_event)}\n\n"
                last_sent = ui_event
            time.sleep(0.5)
    return Response(event_stream(), mimetype='text/event-stream')

# --- Wake-word follow-up transcription helpers ---
_whisper_model = None

def _ensure_whisper_loaded(model_name: str = "small"):
    global _whisper_model
    if not WHISPER_AVAILABLE:
        return None
    if _whisper_model is None:
        try:
            _whisper_model = whisper.load_model(model_name)
        except Exception as e:
            print(f"[ASR] Failed to load whisper model: {e}")
            _whisper_model = None
    return _whisper_model

def transcribe_pcm16_mono_bytes(
    pcm_bytes: bytes,
    sample_rate: int = 16000,
    *,
    temperature: float = 0.0,
    beam_size: int = 5,
    initial_prompt: str = "Voice assistant commands about videos, downloads, oscilloscope, Bluetooth, volume.",
) -> str:
    """
    Write raw PCM16 mono bytes to a temp WAV and run Whisper with tuned decoding; return text (or empty).
    """
    if not WHISPER_AVAILABLE:
        print("[ASR] 'openai-whisper' not available. Install with: pip install -U openai-whisper ; and 'brew install ffmpeg'")
        return ""
    model = _ensure_whisper_loaded()
    if model is None:
        return ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tf:
            with wave.open(tf.name, 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)  # 16-bit
                wf.setframerate(sample_rate)
                wf.writeframes(pcm_bytes)
            # Deterministic, slightly more accurate decoding on CPU
            result = model.transcribe(
                tf.name,
                fp16=False,
                language="en",
                temperature=temperature,
                beam_size=beam_size,
                best_of=1,
                condition_on_previous_text=False,
                initial_prompt=initial_prompt,
            )
            text = (result.get("text") or "").strip()
            return text
    except Exception as e:
        print(f"[ASR] Transcription error: {e}")
        return ""

@app.route('/events')
def sse_events():
    def event_stream():
        global wake_event
        last_sent = None
        while True:
            if wake_event != last_sent:
                yield f"data: {json.dumps({'event': wake_event})}\n\n"
                last_sent = wake_event
            time.sleep(0.5)
    return Response(event_stream(), mimetype='text/event-stream')

def wake_word_listener():
    global wake_event
    # Slightly higher sensitivity for easier wake-ups
    porcupine = pvporcupine.create(
        access_key=PORCUPINE_API_KEY,
        keywords=["computer"],
        sensitivities=[0.7]
    )
    pa = pyaudio.PyAudio()
    stream = pa.open(
        rate=porcupine.sample_rate,
        channels=1,
        format=pyaudio.paInt16,
        input=True,
        frames_per_buffer=porcupine.frame_length
    )
    print(f"[MAC] Wake word listener started. Say 'Hey computer' to trigger.")

    # Keep ~0.75s of pre-roll so we capture the first words after the wake
    pre_roll_sec = 0.75
    pre_roll_frames = int(pre_roll_sec * porcupine.sample_rate / porcupine.frame_length)
    prerecord_chunks = deque(maxlen=pre_roll_frames)  # holds raw bytes of each chunk

    # VAD configuration (WebRTC)
    vad = webrtcvad.Vad(2)  # 0-3 (3 is most aggressive)
    VAD_FRAME_MS = 20
    VAD_FRAME_SAMPLES = int(porcupine.sample_rate * VAD_FRAME_MS / 1000)  # 320 @ 16k
    VAD_FRAME_BYTES = VAD_FRAME_SAMPLES * 2  # 16-bit mono

    while True:
        # Read one Porcupine frame (bytes)
        pcm = stream.read(porcupine.frame_length, exception_on_overflow=False)
        prerecord_chunks.append(pcm)

        # Evaluate wake
        pcm_unpacked = struct.unpack_from("h" * porcupine.frame_length, pcm)
        result = porcupine.process(pcm_unpacked)
        if result < 0:
            continue

        # Wake detected
        print(f"[MAC] Wake word 'computer' detected!")
        wake_event = {"type": "wake_word_detected", "ts": time.time()}
        print("[MAC] SSE event set: wake_word_detected")

        # Capture post-wake speech with VAD early-stop
        max_post_sec = 6.0          # hard cap
        min_speech_ms = 300         # require at least a short burst of speech
        end_silence_ms = 800        # stop after this much trailing silence
        seen_voice = False
        silence_ms = 0

        # Start with the pre-roll
        captured = b"".join(prerecord_chunks)
        vad_buf = b""

        start_t = time.time()
        stop = False
        while (time.time() - start_t) < max_post_sec and not stop:
            chunk = stream.read(porcupine.frame_length, exception_on_overflow=False)
            captured += chunk
            vad_buf += chunk

            # Slice vad_buf into 20ms frames for VAD
            while len(vad_buf) >= VAD_FRAME_BYTES:
                frame = vad_buf[:VAD_FRAME_BYTES]
                vad_buf = vad_buf[VAD_FRAME_BYTES:]
                if vad.is_speech(frame, porcupine.sample_rate):
                    seen_voice = True
                    silence_ms = 0
                else:
                    silence_ms += VAD_FRAME_MS
                    if seen_voice and silence_ms >= end_silence_ms:
                        stop = True
                        break

        # Transcribe if Whisper is available
        if WHISPER_AVAILABLE:
            text = transcribe_pcm16_mono_bytes(
                captured,
                sample_rate=porcupine.sample_rate,
                temperature=0.0,
                beam_size=5,
                initial_prompt="Voice assistant commands about videos, downloads, oscilloscope, Bluetooth, volume."
            )
            if text:
                # Emit transcription event
                wake_event = {"type": "transcription", "text": text, "ts": time.time()}
                print(f"[ASR] Transcribed: {text}")

                # Forward the text to the existing /ai/chat route (same architecture as the UI)
                try:
                    resp = requests.post(f"{HOST_URL_INTERNAL}/ai/chat",
                                         json={"message": text},
                                         timeout=30)
                    if resp.ok:
                        try:
                            payload = resp.json()
                        except Exception:
                            payload = {"response": resp.text}

                        ai_text = payload.get("response")
                        if ai_text is None:
                            ai_text = json.dumps(payload, ensure_ascii=False)

                        print(f"[AI] {ai_text}")
                        wake_event = {"type": "ai_response", "text": ai_text, "ts": time.time()}
                        # Speak the AI response aloud (non-blocking)
                        speak_text(ai_text)
                    else:
                        print(f"[AI] /ai/chat HTTP {resp.status_code}: {resp.text}")
                except Exception as e:
                    print(f"[AI] Failed to call /ai/chat: {e}")
            else:
                print("[ASR] No speech detected or empty transcription.")
        else:
            print("[ASR] Whisper not installed; skipping transcription.")

threading.Thread(target=wake_word_listener, daemon=True).start()

latest_selection = 0

# Queues to capture specific reply events coming back from the Pi over serial
response_queues = {
    "bt_devices": queue.Queue(),
    "bt_pair_result": queue.Queue(),
    "bt_connect_result": queue.Queue(),
    "bt_paired": queue.Queue(),
    "pi_volume": queue.Queue(),
    "volume_status": queue.Queue(),
    "ack": queue.Queue(),
}

# Helper: Send the host URL to the Pi over serial (idempotent)
def handshake_send_host():
    """Send the host URL to the Pi over serial (idempotent)."""
    global ser
    if not ser:
        print("[MAC] handshake_send_host: serial not available")
        return False
    try:
        payload = {"event": "host", "host": ADVERTISED_HOST}
        ser.write((json.dumps(payload) + "\n").encode())
        ser.flush()
        print(f"[MAC] (handshake) Sent host URL to Pi: {ADVERTISED_HOST}")
        return True
    except Exception as e:
        print(f"[MAC] (handshake) Failed to send host: {e}")
        return False

# --- mmWave sensor live state (parsed from serial "BR=.. HR=.." lines) ---
sensor_lock = threading.Lock()
# latest reading
sensor_state = {"br": None, "hr": None, "ts": 0.0}
# ring buffer of recent readings (timestamp, br, hr)
sensor_history = deque(maxlen=120)  # ~ last 2 minutes if we log ~1 Hz

# Helper: robustly parse BR/HR from a free-form line (order/format tolerant)
_num_pat = r'([0-9]+(?:\.[0-9]+)?)'
def _parse_br_hr_line(line: str):
    """
    Accepts variants like:
      "BR=17 HR=72"
      "HR=72 BR=17"
      "BR = 17.3, HR = 71.8"
      "BR:17 HR:72 extra"
    Returns (br, hr) as floats or (None, None) if not found.
    """
    try:
        br = None
        hr = None
        m_br = re.search(r'BR\s*[:=]\s*' + _num_pat, line, re.IGNORECASE)
        m_hr = re.search(r'HR\s*[:=]\s*' + _num_pat, line, re.IGNORECASE)
        if m_br:
            br = float(m_br.group(1))
        if m_hr:
            hr = float(m_hr.group(1))
        return br, hr
    except Exception:
        return (None, None)

# Helper: pop first line from buffer using either LF or CR as delimiter.
# Returns (line, new_buffer) where line has no trailing CR/LF.
_line_terminator_re = re.compile(r'[\r\n]')
def _pop_serial_line(buf: str):
    m = _line_terminator_re.search(buf)
    if not m:
        return None, buf
    line = buf[:m.start()]
    # Skip any contiguous CR/LF that follow
    i = m.end()
    while i < len(buf) and buf[i] in ('\r', '\n'):
        i += 1
    return line, buf[i:]

# --- Dedicated SENSOR serial port listener ---
def sensor_serial_listener():
    """Listen to the dedicated sensor serial port and parse 'BR=.. HR=..' lines."""
    print("[SENSOR] Starting sensor serial listener thread...")
    global ser_sensor
    buffer = ""
    last_data_ts = 0.0
    no_data_seconds = 0.0
    while True:
        try:
            # Ensure port is open
            if ser_sensor is None or not ser_sensor.is_open:
                # Try preferred env/default first, then fall back to discovery list
                for port in _sensor_port_candidates():
                    ser_sensor = _open_sensor_serial(port)
                    if ser_sensor:
                        break
                if ser_sensor is None:
                    time.sleep(1.0)
                    continue

            # Read one line (CR or LF terminated)
            try:
                incoming = ser_sensor.readline().decode("utf-8", errors="replace")
            except Exception as e:
                print(f"[SENSOR] readline error: {e}")
                try:
                    ser_sensor.close()
                except Exception:
                    pass
                ser_sensor = None
                time.sleep(0.5)
                continue

            if incoming:
                buffer += incoming
                # Reset no-data timer when any bytes arrive
                last_data_ts = time.time()

            # Process any complete line terminated by CR or LF
            progressed = False
            while True:
                line, buffer = _pop_serial_line(buffer)
                if line is None:
                    break
                progressed = True
                line = line.strip()
                if not line:
                    continue
                br, hr = _parse_br_hr_line(line)
                if br is not None or hr is not None:
                    ts = time.time()
                    with sensor_lock:
                        sensor_state["br"] = br if br is not None else sensor_state["br"]
                        sensor_state["hr"] = hr if hr is not None else sensor_state["hr"]
                        sensor_state["ts"] = ts
                        sensor_history.append((ts, sensor_state["br"], sensor_state["hr"]))
            # If no progress and no incoming for a while, rotate port (handles unplug/replug)
            now = time.time()
            if last_data_ts == 0.0:
                no_data_seconds += 0.2
            else:
                no_data_seconds = max(0.0, now - last_data_ts)
            if no_data_seconds > 8.0:
                print("[SENSOR] No data for >8s; rotating sensor port…")
                try:
                    ser_sensor.close()
                except Exception:
                    pass
                ser_sensor = None
                buffer = ""
                last_data_ts = 0.0
                no_data_seconds = 0.0

            # Light sleep to avoid busy loop
            time.sleep(0.2 if not progressed else 0.05)

        except Exception as e:
            print(f"[SENSOR] Serial listener error: {e}")
            try:
                if ser_sensor:
                    ser_sensor.close()
            except Exception:
                pass
            ser_sensor = None
            time.sleep(0.5)

def serial_listener():
    global latest_selection, ui_event, latest_volume
    print("[MAC] Starting serial listener thread...")
    buffer = ""
    while True:
        try:
            if ser and ser.in_waiting > 0:
                incoming = ser.read(ser.in_waiting).decode("utf-8", errors="replace")
                buffer += incoming
                while True:
                    line, buffer = _pop_serial_line(buffer)
                    if line is None:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    print(f"[MAC] Raw serial line: {line}")
                    try:
                        data = json.loads(line)
                        # --- Handle selection_changed event from Mac (to Pi) before any other event ---
                        if data.get("event") == "selection_changed" and "value" in data:
                            latest_selection = data["value"]
                            print(f"[MAC] Selection updated via serial: {latest_selection}")
                            continue
                        ev = data.get("event")
                        # --- Handle ack event ---
                        if ev == "ack":
                            if "ack" in response_queues:
                                response_queues["ack"].put(data)
                            continue
                        # --- Handle selection_changed event from Pi ---
                        if ev == "selection_changed" and "value" in data:
                            latest_selection = data["value"]
                            print(f"[MAC] Selection updated via serial: {latest_selection}")
                        if ev == 'pi_ready':
                            try:
                                ser.write((json.dumps({"event": "host", "host": ADVERTISED_HOST}) + "\n").encode())
                                ser.flush()
                                print(f"[MAC] Sent host URL to Pi: {ADVERTISED_HOST}")
                            except Exception as e:
                                print(f"[MAC] Failed sending host to Pi: {e}")
                            continue
                        ev = data.get("event")
                        if ev == 'volume_set_result' or ev == 'volume_status':
                            # Normalize volume fields
                            vol = data.get("volume", data.get("value"))
                            ok = data.get("ok", True)
                            try:
                                response_queues['volume_status'].put_nowait(data)
                            except queue.Full:
                                pass
                            # Update globals and push a UI event over SSE
                            latest_volume = vol
                            ui_event = {"type": "volume_status", "volume": vol, "ok": ok, "ts": time.time()}
                        elif ev == "mlx90632" or ev == "mlx90632_status":
                            # Accept both continuous stream ("mlx90632") and one-shot reply ("mlx90632_status")
                            ta = data.get("ta_f")
                            to = data.get("to_f")
                            ok = data.get("ok", True)
                            ts = time.time()
                            with mlx_lock:
                                if isinstance(ta, (int, float)):
                                    mlx_latest["ta_f"] = float(ta)
                                if isinstance(to, (int, float)):
                                    mlx_latest["to_f"] = float(to)
                                mlx_latest["ts"] = ts
                                mlx_latest["ok"] = ok
                            # Broadcast to UI via SSE
                            ui_event = {"type": "mlx90632", "ta_f": mlx_latest["ta_f"], "to_f": mlx_latest["to_f"], "ok": ok, "ts": ts}
                        elif ev in response_queues:
                            try:
                                response_queues[ev].put_nowait(data)
                            except queue.Full:
                                pass
                    except json.JSONDecodeError:
                        # HR/BR should not arrive over this serial link (Pi). Ignore non‑JSON lines here.
                        print(f"[MAC] Ignoring non‑JSON line on Pi serial: {line}")
            else:
                time.sleep(0.5)
        except Exception as e:
            print(f"[MAC] Serial listener error: {e}")
            time.sleep(0.5)

print("[DEBUG] About to start serial listener thread (ser may be None)")
if ser is None:
    print("[DEBUG] ser is None – PI serial listener will idle until port opens")
else:
    print(f"[DEBUG] ser is open on {SERIAL_PORT}")
threading.Thread(target=serial_listener, daemon=True).start()

print("[DEBUG] About to start SENSOR serial listener thread (ser_sensor may be None)")
if ser_sensor is None:
    print("[DEBUG] ser_sensor is None – SENSOR serial listener will idle until port opens")
else:
    print(f"[DEBUG] ser_sensor is open on {SENSOR_SERIAL_PORT}")
threading.Thread(target=sensor_serial_listener, daemon=True).start()

webpages = ['/', '/oscope', '/visuals']  # Add more as needed
def send_serial_command(command_dict):
    if not ser:
        print("[ERROR] Serial not initialized.")
        return None
    try:
        print(f"[MAC] Sending command: {command_dict}")
        ser.write((json.dumps(command_dict) + '\n').encode())
        response = ser.readline().decode(errors='ignore').strip()
        return json.loads(response) if response else None
    except Exception as e:
        print(f"[ERROR] Serial communication failed: {e}")
        return None


# Helper: send a command and wait for reply event from serial
def send_and_wait(cmd_dict, expect_event, timeout=8.0):
    """
    Send a command over serial and wait (up to timeout seconds) for one reply event.
    Returns the parsed dict or None if it times out.
    """
    # Flush any stale replies for this expected event
    q = response_queues.get(expect_event)
    if q:
        while not q.empty():
            try:
                q.get_nowait()
            except queue.Empty:
                break

    if not ser:
        print("[ERROR] Serial not available")
        return None
    try:
        ser.write((json.dumps(cmd_dict) + "\n").encode())
        ser.flush()
    except Exception as e:
        print(f"[ERROR] serial write: {e}")
        return None

    try:
        return response_queues[expect_event].get(timeout=timeout)
    except queue.Empty:
        print(f"[WARN] Timeout waiting for {expect_event}")
        print(f"[WARN] send_and_wait timeout for event {expect_event}")
        return None
    


# --- Sensor REST API (for frontend polling) ---

@app.route('/sensors/latest', methods=['GET'])
def sensors_latest():
    with sensor_lock:
        br = sensor_state["br"]
        hr = sensor_state["hr"]
        ts = sensor_state["ts"]
    port_info = getattr(ser_sensor, 'port', None) if ser_sensor and getattr(ser_sensor, 'is_open', False) else None
    print(f"[API] /sensors/latest called -> br={br} hr={hr} ts={ts}  (port={port_info})")
    return jsonify({"br": br, "hr": hr, "ts": ts})

@app.route('/sensors/history', methods=['GET'])
def sensors_history():
    limit = request.args.get('limit', default=60, type=int)
    with sensor_lock:
        items = list(sensor_history)[-limit:]
    out = [{"ts": ts, "br": br, "hr": hr} for (ts, br, hr) in items]
    return jsonify(out)


# --- MLX90632 IR sensor REST API ---
@app.route('/sensors/ir_latest', methods=['GET'])
def sensors_ir_latest():
    with mlx_lock:
        return jsonify({
            "ta_f": mlx_latest["ta_f"],
            "to_f": mlx_latest["to_f"],
            "ts": mlx_latest["ts"],
            "ok": mlx_latest["ok"],
        })

@app.route('/sensors/ir_stream')
def sensors_ir_stream():
    def generate():
        last_ts = 0.0
        while True:
            with mlx_lock:
                cur = dict(mlx_latest)
            if cur["ts"] and cur["ts"] != last_ts:
                last_ts = cur["ts"]
                yield f"data: {json.dumps(cur)}\n\n"
            time.sleep(0.5)
    return Response(generate(), mimetype='text/event-stream')













# Route to serve the video player page

@app.route('/')
def index():
    return render_template('index.html', webpages=webpages, selection=latest_selection)

# --- Visuals page route ---
@app.route('/visuals')
def visuals():
    return render_template('visuals.html')

@app.route('/selection')
def get_selection():
    return jsonify(selection=latest_selection)

@app.route('/static/<path:path>')
def send_static(path):
    return send_from_directory('static', path)



# --- /video route: Stream live audio waveform as JPEG images ---
# Audio stream config (lower sample rate + moderate chunk for lower frame rate & CPU)
SAMPLE_RATE = 22050
CHUNK = 512
DEVICE_INDEX = 1  # Update this to correct device index

# --- Visual noise gate (display-only) ---
AMP_GATE = 0.008     # reduced gate so even softer speech produces visible peaks
RMS_START = 0.03     # start animating when block RMS >= this (raised)
RMS_STOP = 0.028      # stop animating when block RMS < this for a few frames (raised)
QUIET_HOLD_FRAMES = 4 # consecutive low-RMS frames before freezing (slightly longer)

# Adaptive thresholds for quiet/low-frequency audio (visuals only)
QUIET_RMS_LEVEL = 0.020
QUIET_ZCR_LEVEL = 0.020

try:
    sd.default.device = (DEVICE_INDEX, None)
except Exception as e:
    print(f"[ERROR] Could not set sounddevice input: {e}")

# Helper: simple zero-crossing rate estimator (ratio of sign changes)
def zero_crossing_rate(x: np.ndarray) -> float:
    if x is None or len(x) < 2:
        return 0.0
    signs = np.sign(x)
    # Treat zeros as previous sign to avoid spurious crossings
    for i in range(1, len(signs)):
        if signs[i] == 0:
            signs[i] = signs[i-1]
    changes = np.abs(np.diff(signs)) > 0
    return float(np.sum(changes) / (len(x) - 1))

@app.route('/video')
def video_feed():
    def generate():
        # Open one continuous input stream
        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype='float32',
            blocksize=CHUNK
        ) as stream:
            active = False
            quiet_count = 0
            buf = io.BytesIO()
            prev_smooth = None  # per-pixel EMA state for temporal smoothing
            # Infinite loop driving the MJPEG frames
            for _ in itertools.repeat(None):
                try:
                    # read one block (CHUNK samples)
                    audio_block, overflow = stream.read(CHUNK)
                    if overflow:
                        print("[WARN] audio overflow:", overflow)

                    # pick channel 0 and scale
                    signal = audio_block[:, 0]  # lower visual gain to reduce displayed amplitude further

                    # block RMS for hysteresis (display-only)
                    rms = float(np.sqrt(np.mean(signal ** 2)))

                    # Compute zero-crossing rate (ZCR) for adaptive visuals
                    zcr = zero_crossing_rate(signal)

                    # hysteresis update
                    if active:
                        if rms < RMS_STOP:
                            quiet_count += 1
                            if quiet_count >= QUIET_HOLD_FRAMES:
                                active = False
                                quiet_count = 0
                    else:
                        if rms >= RMS_START:
                            active = True
                            quiet_count = 0

                    # prepare image canvas
                    img = Image.new("RGB", (640, 360), (0, 0, 0))
                    draw = ImageDraw.Draw(img)
                    width, height = img.size
                    mid_y = height // 2

                    if not active:
                        # Freeze: draw a steady midline only
                        draw.line([(0, mid_y), (width, mid_y)], fill=(0, 255, 0), width=2)
                    else:
                        # Adaptive visual rendering: gentler at normal levels, tighter at quiet/low‑freq
                        is_quietish = (rms < QUIET_RMS_LEVEL) or (zcr < QUIET_ZCR_LEVEL)

                        if is_quietish:
                            # Slightly longer window to reduce jitter in quiet passages
                            smooth_win = 160
                        else:
                            # Longer window for calmer motion at normal levels
                            smooth_win = 280

                        # Primary smoothing (no decimation). We’ll resample to per-pixel points instead.
                        smooth_raw = np.convolve(signal, np.ones(smooth_win) / smooth_win, mode='same')
                        if len(smooth_raw) >= 5:
                            # Gentle secondary smoothing for visual continuity
                            smooth_raw = np.convolve(smooth_raw, np.ones(5) / 5, mode='same')

                        # Visual amplitude gate: zero-out tiny wiggles
                        smooth_raw = np.where(np.abs(smooth_raw) < AMP_GATE, 0.0, smooth_raw)

                        # Subtle idle wiggle so background silence isn't perfectly flat
                        # (visual only; does not affect audio in any way)
                        t0 = time.time()
                        if is_quietish and len(smooth_raw) > 0:
                            idle_amp = 0.008
                            period = 1.2  # seconds
                            phases = np.linspace(0.0, 2.0 * np.pi, num=len(smooth_raw), endpoint=False)
                            smooth_raw = smooth_raw + idle_amp * np.sin(2.0 * np.pi * (t0 % period) / period + phases)

                        # --- Resample to one point per horizontal pixel for a smooth polyline ---
                        if len(smooth_raw) >= 2:
                            src_x = np.linspace(0, width - 1, num=len(smooth_raw))
                            tgt_x = np.arange(width)
                            smooth = np.interp(tgt_x, src_x, smooth_raw)
                        else:
                            smooth = np.zeros(width, dtype=np.float32)

                        # Temporal smoothing: exponentially blend with previous frame to reduce jitter
                        temporal_alpha = 0.35  # 0..1; lower = smoother
                        if prev_smooth is not None and len(prev_smooth) == len(smooth):
                            smooth = temporal_alpha * smooth + (1.0 - temporal_alpha) * prev_smooth
                        prev_smooth = smooth

                        last = (0, mid_y)
                        # Visual mapping: gain + gentle gamma to emphasize normal speech without hard clipping
                        visual_gain = 2.0      # was 1.6; stronger peaks for typical voice levels
                        visual_gamma = 0.75    # <1.0 boosts mid-level amplitudes (0.7–0.85 is a good range)
                        for x in range(width):
                            s = float(smooth[x] * visual_gain)
                            # apply symmetric gamma: sign(s) * |s|^gamma, then clip
                            mag = abs(s) ** visual_gamma
                            v = float(np.clip(np.sign(s) * mag, -1.0, 1.0))
                            y = int((1.0 - (v + 1.0) / 2.0) * (height - 1))
                            draw.line([last, (x, y)], fill=(0, 255, 0), width=3)
                            last = (x, y)

                    # draw circular frame around waveform
                    draw.ellipse((0, 0, width, height), outline=(0, 255, 0), width=1)

                    # encode JPEG
                    buf.seek(0)
                    buf.truncate()
                    img.save(buf, format='JPEG', quality=200, optimize=True)
                    frame = buf.getvalue()

                    # yield one multipart frame
                    yield (
                        b'--frame\r\n'
                        b'Content-Type: image/jpeg\r\n\r\n' +
                        frame +
                        b'\r\n'
                    )
                except Exception as e:
                    print(f"[ERROR] In /video loop: {e}")
                    break

    return Response(generate(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')




# Route to list all downloaded .mp4 videos
@app.route('/list_downloads', methods=['GET', 'POST'])
def list_downloads():
    try:
        files = os.listdir('downloads')
        videos = [f for f in files if f.lower().endswith('.mp4')]
        return jsonify(videos)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    


# Route to stream video files from downloads folder

def partial_response(path):
    file_size = os.path.getsize(path)
    range_header = request.headers.get('Range', None)
    if not range_header:
        return send_file(path, mimetype='video/mp4')

    byte1, byte2 = 0, None
    m = re.search(r'bytes=(\d+)-(\d*)', range_header)
    if m:
        byte1 = int(m.group(1))
        if m.group(2):
            byte2 = int(m.group(2))

    length = file_size - byte1 if byte2 is None else (byte2 - byte1) + 1
    with open(path, 'rb') as f:
        f.seek(byte1)
        data = f.read(length)

    resp = Response(data,
                    206,
                    mimetype=mimetypes.guess_type(path)[0] or 'application/octet-stream',
                    direct_passthrough=True)
    resp.headers.add('Content-Range', f'bytes {byte1}-{byte1+length-1}/{file_size}')
    resp.headers.add('Accept-Ranges', 'bytes')
    resp.headers.add('Content-Length', str(length))
    return resp

@app.route('/player/<path:video>')
def player(video):
    return render_template('player.html', video=video)

@app.route('/stream/<path:filename>')
def stream_file(filename):
    # look in downloads, then uploads
    path = os.path.join(DOWNLOAD_FOLDER, filename)
    if not os.path.isfile(path):
        path = os.path.join(UPLOAD_FOLDER, filename)
    if not os.path.isfile(path):
        return jsonify({'error': 'file not found'}), 404
    # simple stream
    return send_from_directory(os.path.dirname(path), os.path.basename(path))





def _sfx_mime_for_format(fmt: str) -> str:
    """Return an appropriate audio MIME type for the ElevenLabs output_format."""
    if fmt.startswith("mp3"):
        return "audio/mpeg"
    if fmt.startswith("opus"):
        # Most browsers expect Opus inside Ogg container; ElevenLabs returns raw Opus stream.
        # Use audio/ogg;codecs=opus for best compatibility, but fall back to audio/opus.
        return "audio/ogg"
    if fmt.startswith("pcm"):
        # raw PCM is typically WAV when wrapped; here it's raw — browsers won't play raw PCM.
        # Keep for completeness; clients should prefer mp3_* formats.
        return "audio/wav"
    if fmt.startswith("ulaw") or fmt.startswith("alaw"):
        return "audio/basic"
    return "application/octet-stream"

# --- ElevenLabs SFX generation route (REST) ---


# --- ElevenLabs SFX streaming route (REST) ---
@app.route("/sfx/stream", methods=["GET"])
def sfx_stream():
    """
    Stream ElevenLabs sound-generation audio directly to the client without saving to disk.
    Query params:
      text (required)
      duration_seconds (optional)
      prompt_influence (optional; default 0.3)
      output_format (optional; default mp3_44100_128)
    """
    text = (request.args.get("text") or "").strip()
    if not text:
        return jsonify({"error": "Missing 'text'"}), 400

    # Parse + clamp inputs per ElevenLabs docs
    # duration_seconds: 0.5..22 (defaults to 20.0 if not provided)
    try:
        duration = request.args.get("duration_seconds", type=float)
    except Exception:
        duration = None
    if duration is None:
        duration = 20.0
    else:
        # Clamp to [0.5, 22.0]
        duration = max(0.5, min(22.0, float(duration)))

    # prompt_influence: 0.0..1.0 (defaults 0.3)
    try:
        prompt_influence = request.args.get("prompt_influence", default=0.3, type=float)
    except Exception:
        prompt_influence = 0.3
    if prompt_influence is None:
        prompt_influence = 0.3
    else:
        prompt_influence = max(0.0, min(1.0, float(prompt_influence)))

    # output_format: validate against allowed set; fallback to mp3_44100_128
    output_format = (request.args.get("output_format") or "mp3_44100_128").strip()
    if output_format not in ALLOWED_SFX_OUTPUT_FORMATS:
        output_format = "mp3_44100_128"
    # NOTE: Per ElevenLabs spec, output_format is sent as a QUERY PARAM; the JSON body includes only text, duration_seconds, prompt_influence.

    if not ELEVENLABS_API_KEY:
        return jsonify({"error": "ELEVENLABS_API_KEY not set"}), 500

    url = "https://api.elevenlabs.io/v1/sound-generation"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
    }
    params = {"output_format": output_format}
    payload = {
        "text": text,
        "duration_seconds": duration,
        "prompt_influence": prompt_influence,
    }

    try:
        upstream = requests.post(url, headers=headers, params=params, json=payload, stream=True, timeout=180)
    except Exception as e:
        return jsonify({"error": f"Upstream error: {e}"}), 502

    if upstream.status_code != 200:
        # Try to read a short error body for debugging
        try:
            body = upstream.text[:500]
        except Exception:
            body = "<unreadable>"
        return jsonify({"error": f"ElevenLabs {upstream.status_code}: {body}"}), 502

    mime = _sfx_mime_for_format(output_format)

    def generate():
        try:
            for chunk in upstream.iter_content(chunk_size=8192):
                if chunk:
                    yield chunk
        finally:
            try:
                upstream.close()
            except Exception:
                pass

    resp = Response(generate(), mimetype=mime, direct_passthrough=True)
    # Prevent caching; we’re generating on each request
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    # Extra telemetry headers
    resp.headers["X-SFX-Format"] = output_format
    resp.headers["X-SFX-Text-Len"] = str(len(text))
    resp.headers["X-SFX-Duration"] = f"{duration:.2f}"
    resp.headers["X-SFX-Prompt-Influence"] = f"{prompt_influence:.2f}"
    return resp
@app.route("/sfx/generate", methods=["POST"]) 

def sfx_generate():
    data = request.get_json(force=True, silent=True) or {}

    # Required: text (aka prompt). Accept alias 'prompt' for robustness.
    text = (data.get("text") or data.get("prompt") or "").strip()
    if not text:
        return jsonify({"error": "Missing 'text' (describe the sound to generate)"}), 400

    # duration_seconds: default 20.0, clamp to [0.5, 22.0]
    duration = data.get("duration_seconds")
    try:
        duration = float(duration) if duration is not None else 20.0
    except Exception:
        duration = 20.0
    duration = max(0.5, min(22.0, duration))

    # prompt_influence: default 0.3, clamp to [0.0, 1.0]
    prompt_influence = data.get("prompt_influence", 0.3)
    try:
        prompt_influence = float(prompt_influence)
    except Exception:
        prompt_influence = 0.3
    prompt_influence = max(0.0, min(1.0, prompt_influence))

    # output_format is a QUERY PARAM for ElevenLabs; validate here
    output_format = (data.get("output_format") or "mp3_44100_128").strip()
    if output_format not in ALLOWED_SFX_OUTPUT_FORMATS:
        output_format = "mp3_44100_128"

    try:
        filename, out_path = generate_sound_effect_rest(
            text=text,
            duration_seconds=duration,
            prompt_influence=prompt_influence,
            output_format=output_format,
        )
    except Exception as e:
        return jsonify({"error": f"SFX generation failed: {e}"}), 500

    return jsonify({
        "filename": filename,
        "url": f"/stream/{filename}",
        "duration_seconds": duration,
        "prompt_influence": prompt_influence,
        "output_format": output_format
    }), 200






# --- Pi Bluetooth and Volume Control API ---

@app.route('/pi/bluetooth/scan', methods=['GET'])
def pi_bt_scan():
    print("[MAC] /pi/bluetooth/scan -> sending scan_bt")
    resp = send_and_wait({"event": "scan_bt"}, "bt_devices", timeout=20)
    print(f"[MAC] /pi/bluetooth/scan <- resp: {resp}")
    if resp is None:
        return jsonify({"error": "Timeout"}), 504
    return jsonify(resp.get("devices", []))

@app.route('/pi/bluetooth/pair', methods=['POST'])
def pi_bt_pair():
    data = request.get_json(force=True, silent=True) or {}
    mac = data.get("mac")
    if not mac:
        return jsonify({"error": "No mac"}), 400
    resp = send_and_wait({"event": "pair_bt", "mac": mac}, "bt_pair_result", timeout=15)
    if resp is None:
        return jsonify({"error": "Timeout"}), 504
    # Check if already paired
    if not resp.get("ok") and "AlreadyExists" in resp.get("msg", ""):
        return jsonify({"error": "Device already paired"}), 409
    return jsonify(resp)

@app.route('/pi/bluetooth/connect', methods=['POST'])
def pi_bt_connect():
    data = request.get_json(force=True, silent=True) or {}
    mac = data.get("mac")
    if not mac:
        return jsonify({"error": "No mac"}), 400
    resp = send_and_wait({"event": "connect_bt", "mac": mac}, "bt_connect_result", timeout=15)
    if resp is None:
        return jsonify({"error": "Timeout"}), 504
    return jsonify(resp)

@app.route('/pi/bluetooth/paired', methods=['GET'])
def pi_bt_paired():
    print("[MAC] /pi/bluetooth/paired -> sending paired_bt")
    resp = send_and_wait({"event": "paired_bt"}, "bt_paired", timeout=5)
    print(f"[MAC] /pi/bluetooth/paired <- resp: {resp}")

    if resp is None:
        return jsonify({"error": "Timeout"}), 504

    # Updated response handling to support both list and dict
    if isinstance(resp, list):
        devices = resp
    elif isinstance(resp, dict):
        devices = resp.get("devices", [])
    else:
        return jsonify({"error": "Malformed response"}), 500

    try:
        return Response(json.dumps(devices, ensure_ascii=False), mimetype='application/json')
    except Exception as e:
        print(f"[MAC] Error serializing paired devices: {e}")
        return jsonify({"error": "Encoding error"}), 500

@app.route('/pi/volume', methods=['GET', 'POST'])
def pi_volume():
    if request.method == 'GET':
        resp = send_and_wait({"event": "get_volume"}, "volume_status", timeout=4)
        if resp is None:
            # Could not get volume from Pi, return default
            return jsonify({"volume": 0}), 200
        # Use 'volume' field returned by Pi
        vol = resp.get("volume", resp.get("value", 0))
        return jsonify({"volume": vol}), 200
    else:
        data = request.get_json(force=True, silent=True) or {}
        # Accept either "value" or "volume" from the frontend
        val = data.get("value")
        if val is None:
            val = data.get("volume")
        if val is None:
            return jsonify({"error": "No value"}), 400

        cmd = {"event": "set_volume", "value": int(val)}
        resp = send_and_wait(cmd, "volume_status", timeout=4)
        if resp is None:
            return jsonify({"error": "Timeout"}), 504
        # Use 'volume' field returned by Pi
        vol = resp.get("volume", resp.get("value", 0))
        ok = resp.get("ok", False)
        return jsonify({"volume": vol, "ok": ok}), 200


# --- Pi Navigate Route ---
@app.route('/pi/navigate', methods=['POST'])
def pi_navigate():
    data = request.get_json(force=True) or {}
    print(f"[MAC] /pi/navigate raw request JSON: {data}")
    page = data.get('page')
    if not page:
        return jsonify({'error': 'No page provided'}), 400

    # Simple page-to-index mapping
    if page == 'home':
        index = 0
    elif page == "oscope":
        index = 1
    else:
        return jsonify({'error': 'Unknown page'}), 400

    # Tell Pi to update selection, then simulate button press
    try:
        ser.write((json.dumps({'event': 'selection_changed', 'value': index}) + '\n').encode())
        ser.flush()
        ser.write((json.dumps({'event': 'button_pressed', 'selection': index}) + '\n').encode())
        ser.flush()
        print(f"[MAC] /pi/navigate sent selection_changed and button_pressed for '{page}' (index {index})")
    except Exception as e:
        return jsonify({'error': f'Serial command failed: {e}'}), 500

    return jsonify({'status': 'ok'}), 200









# --- BPM streaming (Server-Sent Events) ---

# Helper to get latest BPM (HR) value from sensor_state
def get_latest_bpm():
    with sensor_lock:
        return sensor_state.get("hr")


# SSE endpoint to stream BPM/HR every second
@app.route('/bpm_stream')
def bpm_stream():
    def generate():
        while True:
            bpm = get_latest_bpm()
            # If bpm is None, send null or empty
            yield f"data: {bpm if bpm is not None else 'null'}\n\n"
            time.sleep(1)
    return Response(generate(), mimetype='text/event-stream')










# Helper: Robust JSON extraction from LLM text
def robust_json_command_from_text(text: str):
    """
    Extract a JSON object (command) from free-form LLM text.
    Strategy:
      1) Prefer fenced ```json ... ``` block.
      2) Fall back to any fenced ``` ... ``` block that parses as JSON.
      3) Fall back to scanning for the first balanced { ... } that parses and contains "event".
    Returns a dict or None.
    """
    # 1) Fenced ```json ... ```
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.IGNORECASE | re.DOTALL)
    if m:
        payload = m.group(1).strip()
        try:
            obj = json.loads(payload)
            if isinstance(obj, dict) and "event" in obj:
                return obj
        except Exception:
            pass

    # 2) Any fenced ``` ... ```
    m = re.search(r"```\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        payload = m.group(1).strip()
        try:
            obj = json.loads(payload)
            if isinstance(obj, dict) and "event" in obj:
                return obj
        except Exception:
            pass

    # 3) Balanced-brace scan containing "event"
    s = text
    starts = [i for i, ch in enumerate(s) if ch == "{"]
    for start in starts:
        depth = 0
        for j in range(start, len(s)):
            ch = s[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    frag = s[start:j+1]
                    if '"event"' in frag or "'event'" in frag:
                        try:
                            obj = json.loads(frag)
                            if isinstance(obj, dict) and "event" in obj:
                                return obj
                        except Exception:
                            # continue scanning
                            pass
                    break  # done with this start
    return None

# --- AI Query Route ---
@app.route('/ai/chat', methods=['POST'])
def ai_query():
    data = request.get_json(force=True) or {}
    msg = data.get('message')
    if not msg:
        return jsonify({'error': 'No message provided'}), 400

    # Include all available videos from downloads and uploads
    try:
        all_files = os.listdir('downloads') + os.listdir('uploads')
        all_videos = [f for f in all_files if f.lower().endswith('.mp4')]
    except Exception as e:
        all_videos = []
        print(f"[ERROR] Failed to list video files: {e}")

    # Send user message to LLM
    print(f"{all_videos}")
    print(f"{msg}")
    all_video_list_str = "\n".join(f"- {v}" for v in all_videos)
    payload = {
        'model': MODEL_NAME,
        'messages': [{
            'role': 'user',
            'content': f"{msg}\n\n# Available videos:\n{all_video_list_str}"
        }]
    }
    try:
        resp = requests.post(f"{LM_SERVER_URL}/v1/chat/completions", json=payload)
        resp.raise_for_status()
        content = resp.json()['choices'][0]['message']['content']
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    # --- Unwrap {"response": "..."} envelope if present ---
    try:
        wrapper = json.loads(content)
        if isinstance(wrapper, dict) and 'response' in wrapper:
            content = wrapper['response']
    except json.JSONDecodeError:
        pass

    # --- Remove escaped quotes and backslashes ---
    content = content.replace('\\"', '"').replace('\\\\', '\\')

    # Strip off internal <think> reasoning if present
    if '</think>' in content:
        content = content.split('</think>', 1)[1].strip()

    # Normalize curly quotes for JSON extraction
    content = content.replace('“', '"').replace('”', '"')

    # Attempt to extract a JSON command robustly
    cmd = robust_json_command_from_text(content)

    # If no valid JSON command, speak and return as normal conversation
    if not cmd:
        speak_text(content)
        return jsonify({'response': content})

    event = cmd.get('event')
    params = cmd.get('params', {})

    # Dispatch based on event
    if event == 'navigate':
        page = params.get('page')
        if page == 'oscope':
            print("[MAC] Sending oscilloscope launch command to Pi")
            try:
                ser.write((json.dumps({'event': 'button_pressed', 'selection': 1}) + '\n').encode())
                ser.flush()
            except Exception as e:
                print(f"[MAC] Failed to send oscilloscope command: {e}")
                return jsonify({'error': 'Serial command failed'}), 500
            speak_text("Launching oscilloscope.")
            return jsonify({'message': 'oscope_launch_sent'})
        # Fallback redirect for web-based navigation
        page_map = {
            'home': '/',
            'oscope': '/oscope',
            'uploads': '/files/uploads',
            'downloads': '/files/downloads'
        }
        url = page_map.get(page)
        if not url:
            return jsonify({'error': 'Unknown page'}), 400
        # Speak a simple confirmation
        if page in ("home", "uploads", "downloads"):
            speak_text(f"Opening {page}.")
        else:
            speak_text("Opening page.")
        return jsonify({'redirect': url})

    elif event == 'search':
        query = params.get('query')
        if not query:
            return jsonify({'error': 'No query'}), 400
        try:
            # Call the YouTube search helper directly instead of making HTTP request to self
            search_results = perform_youtube_search(query)
            print(f"[MAC] YouTube search for query '{query}' returned {len(search_results)} results")

            # Prepare list of <li> elements with links (escaped for frontend display)
            result_items = ''.join(f"&lt;li&gt;{r['title']}&lt;/li&gt;" for r in search_results)
            result_list_html = f"&lt;ul&gt;{result_items}&lt;/ul&gt;"

            speak_text(f"Searching for {query}.")
            return jsonify({
                'results': search_results,
                'html': result_list_html
            })
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    elif event == 'download':
        video_id = params.get('video_id')
        title = params.get('title')
        if title:
            title = secure_filename(title)
        if not video_id:
            return jsonify({'error': 'No video_id'}), 400
        def download_and_redirect():
            url = f'https://www.youtube.com/watch?v={video_id}'
            download_video(url)
        speak_text("Starting download.")
        thread = threading.Thread(target=download_and_redirect, daemon=True)
        thread.start()
        return jsonify({'message': 'download_started'})

    elif event == 'play_video':
        filename = params.get('filename')
        folder = params.get('folder', 'downloads')
        if not filename:
            return jsonify({'error': 'No filename'}), 400
        if ser:
            try:
                safe = quote(filename)
                player_url = f"{ADVERTISED_HOST}/player/{safe}"
                cmd = {"event": "play_video", "filename": filename, "url": player_url}
                ser.write((json.dumps(cmd) + '\n').encode()); 
                ser.flush()
                speak_text(f"Playing {filename}.")
                return jsonify({'message': 'Playing video'}), 200
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        else:
            return jsonify({'error': 'Serial not available'}), 500

    elif event == 'set_volume':
        val = params.get('value')
        if val is None:
            return jsonify({'error': 'No value'}), 400
        resp = send_and_wait({'event': 'set_volume', 'value': int(val)}, 'volume_status')
        if resp is None:
            return jsonify({'error': 'Timeout'}), 504
        try:
            vol = int(resp.get("volume", resp.get("value", 0)))
        except Exception:
            vol = resp.get("volume", resp.get("value", 0))
        speak_text(f"Volume set to {vol} percent.")
        return jsonify(resp)

    elif event == 'get_volume':
        resp = send_and_wait({'event': 'get_volume'}, 'volume_status')
        if resp is None:
            return jsonify({'error': 'Timeout'}), 504
        val = resp.get('value', 0)
        speak_text(f"Volume is {int(val)} percent.")
        return jsonify({'volume': val})

    elif event == 'scan_bt':
        resp = send_and_wait({'event': 'scan_bt'}, 'bt_devices', timeout=15)
        if resp is None:
            return jsonify({'error': 'Timeout'}), 504
        speak_text("Scanning for Bluetooth devices.")
        return jsonify({'devices': resp.get('devices', [])})

    elif event == 'pair_bt':
        mac = params.get('mac')
        if not mac:
            return jsonify({'error': 'No mac'}), 400
        resp = send_and_wait({'event': 'pair_bt', 'mac': mac}, 'bt_pair_result', timeout=15)
        if resp is None:
            return jsonify({'error': 'Timeout'}), 504
        if resp.get("ok", False):
            speak_text("Pairing successful.")
        else:
            msg = resp.get("msg") or "Pairing failed."
            speak_text(msg)
        return jsonify(resp)

    elif event == 'connect_bt':
        mac = params.get('mac')
        if not mac:
            return jsonify({'error': 'No mac'}), 400
        resp = send_and_wait({'event': 'connect_bt', 'mac': mac}, 'bt_connect_result', timeout=15)
        if resp is None:
            return jsonify({'error': 'Timeout'}), 504
        if resp.get("ok", False):
            speak_text("Bluetooth device connected.")
        else:
            msg = resp.get("msg") or "Connection failed."
            speak_text(msg)
        return jsonify(resp)

    elif event == 'sfx_generate':
        # ElevenLabs text-to-sound-effects via SDK; immediately play the audio locally
        text = params.get('text') or params.get('prompt')
        if not text:
            return jsonify({'error': "No 'text' provided for sfx_generate"}), 400

        # Parse & clamp per ElevenLabs spec
        duration = params.get('duration_seconds')
        try:
            duration = float(duration) if duration is not None else 20.0
        except Exception:
            duration = 20.0
        duration = max(0.5, min(22.0, duration))

        prompt_influence = params.get('prompt_influence', 0.3)
        try:
            prompt_influence = float(prompt_influence)
        except Exception:
            prompt_influence = 0.3
        prompt_influence = max(0.0, min(1.0, prompt_influence))

        def _bg_generate_and_play():
            global wake_event
            try:
                wake_event = {"type": "chat_status", "text": "Generating…", "ts": time.time()}
                audio = elevenlabs.text_to_sound_effects.convert(
                    text=text,
                    duration_seconds=duration,
                    prompt_influence=prompt_influence,
                )
                wake_event = {"type": "chat_status", "text": "Starting playback…", "ts": time.time()}
                play(audio)
                wake_event = {"type": "chat_status", "text": "Playback finished", "ts": time.time()}
            except Exception as e:
                print(f"[SFX] Generation/playback error: {e}")
                wake_event = {"type": "chat_status", "text": f"SFX error: {e}", "ts": time.time()}

        threading.Thread(target=_bg_generate_and_play, daemon=True).start()
        # Speak confirmation via Hume (speech path)
        speak_text("Generating sound effect.")
        return jsonify({"response": "Generating sound… starting playback shortly.", "status": "sfx_started"}), 200

    # Fallback: echo original LLM content
    return jsonify({'response': content})







# --- IP watcher thread for dynamic ADVERTISED_HOST updates ---
def ip_watcher():
    global ADVERTISED_HOST
    last = None
    while True:
        cur_ip = _get_local_ip()
        cur_host = f"http://{cur_ip}:5000"
        if cur_host != last:
            ADVERTISED_HOST = cur_host
            last = cur_host
            print(f"[NET] IP changed; advertising {ADVERTISED_HOST}")
            try:
                if ser:
                    ser.write((json.dumps({"event":"host","host": ADVERTISED_HOST})+"\n").encode())
                    ser.flush()
            except Exception as e:
                print(f"[NET] Failed to send updated host to Pi: {e}")
        time.sleep(5)

threading.Thread(target=ip_watcher, daemon=True).start()

if __name__ == '__main__':
    print("[MAC] Starting Flask-SocketIO server on http://0.0.0.0:5000")
    app.run(host='0.0.0.0', port=5000, debug=False)