import tempfile
import os
from TTS.api import TTS
from config import Config
from .cache import cache_service

class TTSService:
    """Simple working TTS service."""
    
    def __init__(self):
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """Load a working TTS model."""
        try:
            # Use the most reliable model
            print("Loading TTS model: tts_models/en/ljspeech/fast_pitch")
            self.model = TTS("tts_models/en/ljspeech/fast_pitch")
            print("✓ TTS model loaded successfully")
        except Exception as e:
            print(f"TTS model loading failed: {e}")
            # Try simpler fallback
            try:
                self.model = TTS("tts_models/en/ljspeech/tacotron2-DDC")
                print("✓ Fallback TTS model loaded")
            except Exception as e2:
                print(f"All TTS models failed: {e2}")
                raise e
    
    def synthesize_speech_sync(self, text: str) -> bytes:
        """Convert text to speech - simplified version."""
        if not text or not text.strip():
            raise Exception("No text provided")
        
        text = text.strip()[:500]  # Limit text length
        
        # Check cache
        cached_audio = cache_service.get_tts_audio(text)
        if cached_audio:
            print(f"TTS cache hit for: '{text[:30]}...'")
            return cached_audio
        
        try:
            if not self.model:
                self._load_model()
            
            # Create temporary file
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
                temp_path = temp_file.name
            
            try:
                # Generate speech - simple call without extra parameters
                self.model.tts_to_file(text=text, file_path=temp_path)
                
                # Read audio file
                with open(temp_path, 'rb') as f:
                    audio_data = f.read()
                
                if not audio_data:
                    raise Exception('No audio generated')
                
                # Cache result
                cache_service.cache_tts_audio(text, audio_data)
                
                print(f"TTS success: '{text[:30]}...' -> {len(audio_data)} bytes")
                return audio_data
                
            finally:
                # Clean up temp file
                try:
                    os.unlink(temp_path)
                except:
                    pass
                    
        except Exception as e:
            print(f"TTS synthesis failed: {e}")
            raise Exception(f"Speech synthesis failed: {str(e)}")
    
    def get_service_info(self):
        return {
            'model': 'fast_pitch',
            'model_loaded': self.model is not None
        }
    
    def shutdown(self):
        pass

# Global service instance
tts_service = TTSService()