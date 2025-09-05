import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Tuple, List
from config import Config

class OptimizedVoicePipeline:
    """Optimized pipeline for faster voice-to-response processing.
    
    THREADING ARCHITECTURE:
    - Uses separeate ThreadPoolExecutors for each service to prevent blocking
    - Transcription pool: CPU-intensive Whisper processing
    - Chat pool: Network I/O to Claude API (can timeout)
    - TTS pool: CPU-intensive speech synthesis

    WHY SEPARATE POOLS:
    - If chat API is slow/hanging, transcription can still process other requests
    - TTS synthesis won't block new transcriptions from starting
    - Each pool can be tuned for its specific workload characteristics
    - Prevents threading starvation when one service is under heavy load
    """
    
    def __init__(self):
        # Separate pools prevent cross-service blocking and allow independent scaling 
        self.transcription_pool = ThreadPoolExecutor(
            max_workers=Config.MAX_CONCURRENT_TRANSCRIPTION, 
            thread_name_prefix="transcribe-" # Helps with debigging thread issues
        )
        self.chat_pool = ThreadPoolExecutor(
            max_workers=Config.MAX_CONCURRENT_CHAT, 
            thread_name_prefix="chat-" # Network I/O can handle more concurrent requests
        )
        self.tts_pool = ThreadPoolExecutor(
            max_workers=Config.MAX_CONCURRENT_TTS, 
            thread_name_prefix="tts-" # CPU-bound, fewer workers needed
        )
        
        # Pre-warming prevents cold start delays on first requests
        if Config.PRELOAD_MODELS:
            threading.Thread(target=self._preload_models, daemon=True).start()
    
    def _preload_models(self):
        """Pre-warm all models to avoid cold start delays."""
        from .transcription import transcription_service
        from .chat import chat_service  
        from .tts import tts_service
        
        def warm_transcription():
            try:
                # Small dummy audio to warm up
                dummy_audio = b'\x00' * 2048
                transcription_service.transcribe_audio_sync(dummy_audio)
            except:
                pass  # Expected to fail, just warming up
        
        def warm_chat():
            try:
                chat_service.get_response_sync([{"role": "user", "content": "hello"}])
            except:
                pass
        
        def warm_tts():
            try:
                tts_service.synthesize_speech_sync("Hello world")
            except:
                pass
        
        print("Pre-warming models...")
        # Pre-warm in parallel
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [
                executor.submit(warm_transcription),
                executor.submit(warm_chat), 
                executor.submit(warm_tts)
            ]
            
            for future in futures:
                try:
                    future.result(timeout=30)  # 30 second timeout for warming
                except:
                    pass
        
        print("✓ Models pre-warmed successfully!")
    
    async def process_voice_optimized(self, audio_data: bytes) -> Tuple[str, bytes]:
        """
        Process voice with optimized parallel execution.
        Returns: (transcribed_text, audio_response)
        """
        from .transcription import transcription_service
        from .chat import chat_service
        from .tts import tts_service
        
        loop = asyncio.get_event_loop()
        
        # Step 1: Transcribe audio (must be first)
        transcribed_text = await loop.run_in_executor(
            self.transcription_pool, 
            transcription_service.transcribe_audio_sync, 
            audio_data
        )
        
        print(f"Transcribed: '{transcribed_text[:50]}...'")
        
        # Step 2: Get chat response
        chat_response = await loop.run_in_executor(
            self.chat_pool,
            chat_service.get_response_sync,
            [{"role": "user", "content": transcribed_text}]
        )
        
        print(f"Chat response: '{chat_response[:50]}...'")
        
        # Step 3: Convert to speech
        audio_response = await loop.run_in_executor(
            self.tts_pool,
            tts_service.synthesize_speech_sync,
            chat_response
        )
        
        print(f"TTS complete: {len(audio_response)} bytes")
        
        return transcribed_text, audio_response
    
    def shutdown(self):
        """Shutdown all thread pools."""
        self.transcription_pool.shutdown(wait=False)
        self.chat_pool.shutdown(wait=False)
        self.tts_pool.shutdown(wait=False)

# Global pipeline instance
voice_pipeline = OptimizedVoicePipeline()