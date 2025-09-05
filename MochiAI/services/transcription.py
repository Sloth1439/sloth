import whisper
import tempfile
import os
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any
from config import Config
from .cache import cache_service

class TranscriptionService:
    """Service for handling audio transcription using Whisper with audio preprocessing."""
    
    def __init__(self):
        self.model = None
        self.executor = ThreadPoolExecutor(
            max_workers=Config.MAX_CONCURRENT_TRANSCRIPTIONS,
            thread_name_prefix="whisper-"
        )
        self._load_model()
    
    def _load_model(self):
        """Load the Whisper model."""
        try:
            # Use a more accurate model for better transcription
            model_name = getattr(Config, 'WHISPER_MODEL', 'small')  # Default to 'small' for better accuracy
            print(f"Loading Whisper model: {model_name}")
            self.model = whisper.load_model(model_name)
            print("✓ Whisper model loaded successfully!")
        except Exception as e:
            print(f"ERROR: Failed to load Whisper model: {e}")
            # Fallback to base model
            try:
                print("Trying fallback to base model...")
                self.model = whisper.load_model("base")
                print("✓ Fallback Whisper model loaded!")
            except Exception as e2:
                print(f"ERROR: All Whisper models failed: {e2}")
                raise e
    
    def _convert_to_wav(self, input_path: str) -> str:
        """
        AUDIO FORMAT CONVERSION FOR WHISPER COMPATIBILITY

        WHY THIS IS NEEDED: 
        - Browser MediaRecorder typically outputs WebM with Opus codec
        - Whisper model works best with WAV format, 16kHz sample rate, mono channel
        - Format mismatches can cause transcription accuracy issues or failure

        CONVERSION PROCESS:
        1. Try ffmpeg first (most reliable, handles all formats) 
        2. Fallback to pydub (Python library, limited format support)
        3. Final fallback: use original file (may cause accuracy issues)

        OPTIMAL WHISPER SETTINGS:
        - 16kHz sample rate: Whisper's training data standard
        - Mono channel: Speech regognition doesn't benefit from stereo
        - 16-bit PCM: Sufficient quality without excessive file size
        """
        wav_path = input_path.replace('.webm', '.wav')
        
        try:
            # Try using ffmpeg first (most reliable)
            subprocess.run([
                'ffmpeg', '-i', input_path, # Input file (WebM/Opus from browser)
                '-ar', '16000',  # Resample to 16kHz (Whisper's preferred)
                '-ac', '1',      # Convert to mono (single channel)
                '-c:a', 'pcm_s16le',  # 16-bit PCM encoding (high quality, compatible)
                '-y',            # Overwrite output file if exists
                wav_path
            ], check=True, capture_output=True)
            print(f"Audio converted using ffmpeg: {wav_path}")
            return wav_path
            
        except (subprocess.CalledProcessError, FileNotFoundError):
            # Fallback: try with basic Python audio libraries
            print("ffmpeg not available, using Python conversion...")
            try:
                # This is a simple fallback - you might need to install additional libraries
                import pydub
                audio = pydub.AudioSegment.from_file(input_path)
                audio = audio.set_frame_rate(16000).set_channels(1)
                audio.export(wav_path, format="wav")
                print(f"Audio converted using pydub: {wav_path}")
                return wav_path
            except ImportError:
                print("pydub not available, using original file")
                return input_path
            except Exception as e:
                print(f"Audio conversion failed: {e}, using original file")
                return input_path
    
    def _preprocess_audio_data(self, audio_data: bytes) -> bytes:
        """
        AUDIO DATA VALIDATION AND PREPROCESSING

        QUALITY CHECKS:
        - Minimum size validation prevents processing empty/corrupt files
        - Size check helps avoid wasting CPU on invalid data
        - Early failure here prevents downstream processing errors

        PREPROCESSING PIPELINE:
        1. Validate audio data is substantial enough to contain speech
        2. Log audio characteristics for debugging
        3. Return validated data for transcription
        4. Future: Could add noise reduction, volume normalization
        
        
        """
        # SIZE VALIDATION: Ensure audio contains meaningful data
        if len(audio_data) < 2000:  # Less than 2KB is probably too short
            raise Exception("Audio data too small - please record for longer")
        
        # DEBUGGING INFO: Log characteristics for troubleshooting
        print(f"Processing audio data: {len(audio_data)} bytes")

        # FUTURE ENHANCEMENTS: Could add audio preprocessing here:
        # - Volume normalization for consistent levels
        # - Noise reduction for better transcription accuracy
        # - Format validation beyond just size checks
        
        return audio_data
    
    def _transcribe_sync(self, file_path: str) -> Dict[str, Any]:
        """Synchronous transcription function for thread pool."""
        try:
            if not self.model:
                raise Exception("Whisper model not loaded")
            
            # Convert to WAV for better compatibility
            wav_path = self._convert_to_wav(file_path)
            
            try:
                # Use Whisper with optimized parameters for short audio
                result = self.model.transcribe(
                    wav_path,
                    language="en",  # Specify English for better accuracy
                    task="transcribe",  # Explicitly set task
                    verbose=False,  # Reduce noise in logs
                    word_timestamps=False,  # Faster processing
                    temperature=0.0,  # More deterministic results
                    best_of=1,  # Faster processing
                    beam_size=1,  # Faster processing
                    patience=1.0,
                    length_penalty=1.0,
                    suppress_tokens="-1",  # Default suppression
                    initial_prompt=None,  # Let Whisper decide
                    condition_on_previous_text=False,  # Better for short clips
                    fp16=False,  # Avoid FP16 warnings
                    compression_ratio_threshold=2.4,
                    logprob_threshold=-1.0,
                    no_speech_threshold=0.6  # Adjust for shorter clips
                )
                
                text = result["text"].strip()
                
                # Additional validation for very short or nonsensical results
                if len(text) < 1:
                    raise Exception("No speech detected in audio")
                
                # Check for common transcription errors
                if text.lower() in ['thank you', 'you', '.', '...', 'the', 'a']:
                    print(f"Warning: Short transcription result may be inaccurate: '{text}'")
                
                return {
                    'text': text,
                    'language': result.get("language", "en"),
                    'confidence': 1.0  # Whisper doesn't provide confidence scores
                }
                
            finally:
                # Clean up converted file if it's different from original
                if wav_path != file_path:
                    try:
                        os.unlink(wav_path)
                    except:
                        pass
                        
        except Exception as e:
            raise Exception(f"Transcription failed: {str(e)}")
    
    def transcribe_audio_sync(self, audio_data: bytes) -> str:
        """
        Transcribe audio data to text with preprocessing.
        """
        try:
            # Preprocess audio data
            audio_data = self._preprocess_audio_data(audio_data)
        except Exception as e:
            print(f"Audio preprocessing failed: {e}")
            raise e
        
        # Check cache first
        cached_result = cache_service.get_transcription(audio_data)
        if cached_result:
            print(f"Cache hit for transcription: '{cached_result[:30]}...'")
            return cached_result
        
        # Determine file extension based on data
        file_extension = '.webm'  # Default
        if audio_data.startswith(b'RIFF'):
            file_extension = '.wav'
        elif audio_data.startswith(b'OggS'):
            file_extension = '.ogg'
        
        # Create temporary file with appropriate extension
        with tempfile.NamedTemporaryFile(delete=False, suffix=file_extension) as temp_file:
            temp_file.write(audio_data)
            temp_file_path = temp_file.name
        
        try:
            # Process with thread pool and longer timeout for conversion
            future = self.executor.submit(self._transcribe_sync, temp_file_path)
            result = future.result(timeout=60)  # Increased timeout for conversion
            
            transcription = result['text']
            if not transcription:
                raise Exception('No speech detected')
            
            # Cache successful result
            cache_service.cache_transcription(audio_data, transcription)
            
            print(f"Transcription successful: '{transcription}' ({len(transcription)} chars)")
            return transcription
            
        finally:
            # Cleanup temp file
            try:
                os.unlink(temp_file_path)
            except:
                pass
    
    def get_model_info(self) -> dict:
        """Get information about the loaded model."""
        return {
            'model_name': getattr(Config, 'WHISPER_MODEL', 'base'),
            'model_loaded': self.model is not None,
            'max_concurrent': getattr(Config, 'MAX_CONCURRENT_TRANSCRIPTIONS', 2)
        }
    
    def shutdown(self):
        """Shutdown the transcription service."""
        if self.executor:
            self.executor.shutdown(wait=False)

# Global transcription service instance
transcription_service = TranscriptionService()