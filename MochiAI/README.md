#MochiAI

# Voice Chat AI

A real-time voice-to-voice AI assistant powered by Whisper (speech-to-text), Claude API (chat), and Coqui TTS (text-to-speech). Features hands-free voice activation, optimized processing pipeline, and comprehensive caching for production use.

## Features

- **Real-time Voice Chat**: Talk naturally with Claude AI through speech
- **Hands-free Mode**: Voice activation detection (VAD) for continuous conversations
- **Optimized Pipeline**: Single-request processing for minimal latency
- **Smart Caching**: Three-tier cache system (transcription, responses, TTS)
- **Production Ready**: Rate limiting, error handling, security headers
- **Cross-platform**: Works in modern browsers with microphone support

## Quick Start

### Prerequisites

- Python 3.8+ 
- Modern web browser with microphone support
- Claude API key from Anthropic

### Installation

1. **Clone the repository**
   ```bash
   git clone <https://github.com/CharlotteKetzenberg/MochiAI.git>
   cd MochiAI
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Set up environment variables**
   ```bash
   cp .env.example .env
   ```
   
   Edit `.env` and add your Claude API key:
   ```
   CLAUDE_API_KEY=sk-ant-your-actual-api-key-here
   ```

4. **Run the application**
   ```bash
   python app.py
   ```

5. **Open your browser**
   - Application automatically opens at `http://localhost:5000`
   - Allow microphone permissions when prompted
   - Click "Start Voice Chat" to begin

## Environment Configuration

Create a `.env` file in the project root:

```bash
# Required
CLAUDE_API_KEY=sk-ant-your-api-key-here

# Optional - Server Settings
HOST=0.0.0.0
PORT=5000
DEBUG=False

# Optional - Performance Tuning
RATE_LIMIT_PER_MINUTE=10
RATE_LIMIT_PER_HOUR=60
MAX_AUDIO_SIZE_MB=10
TRANSCRIPTION_CACHE_SIZE=200
RESPONSE_CACHE_SIZE=500
TTS_CACHE_SIZE=300
CACHE_TTL_MINUTES=30

# Optional - Model Settings
WHISPER_MODEL=small
TTS_MODEL=tts_models/en/ljspeech/fast_pitch
MAX_CONCURRENT_TRANSCRIPTIONS=3
```

## System Requirements

### Hardware
- **CPU**: Multi-core recommended (Whisper and TTS are CPU-intensive)
- **RAM**: 4GB minimum, 8GB recommended
- **Storage**: 2GB for models and cache

### Software Dependencies
- **Python Libraries**: See `requirements.txt`
- **Optional**: FFmpeg for audio format conversion (improves transcription accuracy)
- **Browser**: Chrome 66+, Firefox 55+, Safari 14+, Edge 79+

### Installing FFmpeg (Recommended)

**Ubuntu/Debian:**
```bash
sudo apt update && sudo apt install ffmpeg
```

**macOS:**
```bash
brew install ffmpeg
```

**Windows:**
Download from [https://ffmpeg.org/download.html](https://ffmpeg.org/download.html)

## Usage Guide

### Basic Voice Chat

1. **Enable Audio**: Click "Start Voice Chat" and allow microphone access
2. **Manual Mode**: Hold the microphone button to speak, release to send
3. **View Conversation**: All messages appear in the chat window
4. **Audio Response**: AI responses play automatically (or click to play manually)

### Hands-free Mode

1. **Enable**: Toggle "Hands-Free Mode" after starting voice chat
2. **Adjust Sensitivity**: Use the sensitivity slider to tune voice detection
3. **Monitor Volume**: Watch the volume indicator to see detection levels
4. **Speak Naturally**: Just start talking - recording starts/stops automatically

### Voice Activation Tuning

- **Low Sensitivity (20-40)**: Requires louder/clearer speech, fewer false triggers
- **Medium Sensitivity (40-60)**: Balanced for normal speaking environments  
- **High Sensitivity (60-100)**: Picks up quiet speech, may trigger on background noise

## Architecture Overview

### Processing Pipeline

```
Standard Mode (3 requests):
User Speech → Transcription → Chat API → TTS → Audio Playback

Optimized Mode (1 request):
User Speech → Combined Processing → Audio Playback
```

### Core Components

- **Flask Backend**: HTTP API with CORS, rate limiting, validation
- **Transcription Service**: Whisper model with audio preprocessing
- **Chat Service**: Claude API integration with conversation management
- **TTS Service**: Coqui TTS for speech synthesis
- **Cache Service**: Multi-tier caching with LRU eviction and TTL
- **Voice Pipeline**: Optimized async processing with thread pools

### Threading Model

- **Transcription Pool**: CPU-intensive Whisper processing
- **Chat Pool**: Network I/O to Claude API
- **TTS Pool**: CPU-intensive speech synthesis
- **Background Tasks**: Cache cleanup, model pre-warming

## API Endpoints

### Health Check
```http
GET /health
```
Returns server status and configuration summary.

### Audio Transcription
```http
POST /transcribe
Content-Type: multipart/form-data

file: <audio_file>
```

### Chat Completion
```http
POST /chat
Content-Type: application/json

{
  "messages": [
    {"role": "user", "content": "Hello"}
  ]
}
```

### Text-to-Speech
```http
POST /synthesize
Content-Type: application/json

{
  "text": "Hello world"
}
```

### Optimized Voice Pipeline
```http
POST /voice-complete
Content-Type: multipart/form-data

file: <audio_file>
```

## Performance Optimization

### Caching Strategy

The application implements three-tier caching:

1. **Transcription Cache**: Avoids reprocessing identical audio
2. **Response Cache**: Prevents duplicate Claude API calls  
3. **TTS Cache**: Eliminates redundant speech synthesis

Cache benefits:
- Faster response times for repeated queries
- Reduced API costs
- Lower CPU usage
- Improved user experience

### Model Pre-warming

Models are pre-loaded on startup to eliminate cold start delays:
- Whisper model loads during initialization
- TTS model initializes with test synthesis
- Thread pools are pre-allocated

### Concurrent Processing

- Multiple transcription requests processed simultaneously
- Chat API calls don't block transcription processing
- TTS synthesis runs independently of other operations

## Production Deployment

### Security Considerations

- Rate limiting prevents abuse (configurable limits)
- CORS configured for specific origins only
- Security headers included (XSS protection, content sniffing prevention)
- File upload size limits enforced
- Input validation on all endpoints

### Monitoring and Logging

- Health check endpoint for monitoring
- Performance metrics logged
- Error details captured server-side
- Cache statistics available

### Scaling Recommendations

For high traffic:
- Increase thread pool sizes in `config.py`
- Scale cache sizes based on memory availability
- Consider Redis for distributed caching
- Use reverse proxy (nginx) for static file serving
- Deploy with gunicorn for production WSGI

## Troubleshooting

### Common Issues

**"Microphone access denied"**
- Check browser permissions
- Try HTTPS if using remote access
- Restart browser and try again

**"No speech detected"**
- Speak closer to microphone
- Check microphone is working in other apps
- Adjust voice activation sensitivity
- Ensure audio isn't too quiet

**"Transcription timeout"** 
- Try shorter recordings (under 30 seconds)
- Check CPU usage - transcription is intensive
- Consider using smaller Whisper model

**"Chat service unavailable"**
- Verify Claude API key is correct
- Check internet connection
- Review rate limiting settings

**"Audio playback failed"**
- Enable audio autoplay in browser settings
- Try manual play button
- Check browser audio permissions

### Debug Mode

Enable debug logging:
```bash
export DEBUG=True
python app.py
```

This provides detailed console output for troubleshooting.

### Performance Issues

If experiencing slow responses:
1. Check CPU usage during processing
2. Reduce concurrent processing limits
3. Clear caches and restart
4. Consider using faster/smaller models
5. Monitor network latency to Claude API

## Development

### Project Structure
```
voice-chat-ai/
├── app.py                 # Main Flask application
├── config.py             # Configuration management
├── requirements.txt      # Python dependencies
├── index.html           # Frontend interface
├── .env                 # Environment variables
├── static/
│   ├── css/
│   │   └── styles.css   # Frontend styling
│   └── js/
│       └── app.js       # Frontend JavaScript
├── services/
│   ├── transcription.py # Whisper integration
│   ├── chat.py          # Claude API client
│   ├── tts.py           # TTS service
│   ├── cache.py         # Caching layer
│   └── pipeline.py      # Optimized processing
└── middleware/
    ├── validation.py    # Request validation
    └── rate_limit.py    # Rate limiting
```

### Adding New Features

1. **New API Endpoints**: Add to `app.py` with proper validation decorators
2. **Frontend Features**: Extend `app.js` with new UI components
3. **Service Integration**: Create new services in `services/` directory
4. **Configuration**: Add new settings to `config.py` and `.env.example`

### Testing

Basic testing endpoints:
```bash
# Health check
curl http://localhost:5000/health

# Upload test audio
curl -X POST -F "file=@test.wav" http://localhost:5000/transcribe
```

---

Built with Whisper, Claude API, and Coqui TTS for real-time voice AI interactions.
