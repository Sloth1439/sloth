import hashlib
import time
from typing import Optional, Dict, Any
from collections import OrderedDict
from config import Config

class CacheService:
    """
    THREE TIER CACHE SYSTEM FOR PERFORMANCE OPTIMIZATION

    CACHE ARCHITECTURE:
    1. Transcription Cache: audio_hash -> transcribed_text
        - Avoids expensive Whisper processing for repeated audio
        - Uses MD5 hash of audio bytes as key (deterministic)

    2. Response Cache: message_hash -> ai_response_text
        - Avoids Claude API calls for identical messages
        - Uses MD5 hash of input text as key

    3. TTS Cache: text_hash -> audio_bytes
        - Avoids expensive speech synthesis for repeated text
        - Uses MD5 hash of input text as key 

    CACHE MANAGEMENT STRATEGY:
    - LRU (Least Recently Used) eviction when at capacity
    - TTL (Time to Live) expiration for data freshness
    - Background cleanup prevents memory leaks
    - OrderedDict provides 0(1) LRU implementation
    """
    
    def __init__(self):
        # Transcription cache: audio hash -> text
        self.transcription_cache = OrderedDict()
        
        # Response cache: message -> response text
        self.response_cache = OrderedDict()
        
        # TTS cache: text -> audio bytes
        self.tts_cache = OrderedDict()
        
        # Track cache creation times for TTL
        self.cache_times = {
            'transcription': {},
            'response': {},
            'tts': {}
        }
    
    def _generate_audio_hash(self, audio_data: bytes) -> str:
        """Generate a hash for audio data."""
        return hashlib.md5(audio_data).hexdigest()
    
    def _generate_text_hash(self, text: str) -> str:
        """Generate a hash for text data."""
        return hashlib.md5(text.encode('utf-8')).hexdigest()
    
    def _is_expired(self, cache_type: str, key: str) -> bool:
        """Check if a cache entry is expired."""
        if key not in self.cache_times[cache_type]:
            return True
        
        created_time = self.cache_times[cache_type][key]
        ttl_seconds = Config.CACHE_TTL_MINUTES * 60
        return time.time() - created_time > ttl_seconds
    
    def _cleanup_expired(self):
        """
        CACHE CLEANUP ALGORITHM
        
        PURPOSE: Prevent memory leaks in long-running applications
        
        CLEANUP PROCESS:
        1. Calculate TTL cutoff timestamp (current_time - ttl_seconds)
        2. Iterate through each cache type's timestamp tracking
        3. Identify entries older than TTL cutoff
        4. Remove expired entries from both data and timestamp dicts
        5. Remove empty cache entries to prevent memory waste

        PERFORMANCE CONSIDERATIONS:
        - Only runs during periodic background cleanup (every 5 minutes)
        - Uses list() to avoid modification during iteration
        - Batch removes entries to minimize dict reorganization overhead

        MEMORY LEAK PREVENTION:
        - Expired entries removed from both data and metadata dicts
        - Empty cache entries are cleaned up to free memory
        - Prevents unbounded memory growth in long-running applications
        """
        current_time = time.time()
        ttl_seconds = Config.CACHE_TTL_MINUTES * 60
        
        # TRANSCRIPTION CACHE CLEANUP
        expired_keys = []
        for key, created_time in self.cache_times['transcription'].items():
            if current_time - created_time > ttl_seconds:
                expired_keys.append(key)
        
        # Batch removal prevents dict modification during iteration
        for key in expired_keys:
            self.transcription_cache.pop(key, None)
            self.cache_times['transcription'].pop(key, None)
        
        # Repeat for response cache
        expired_keys = []
        for key, created_time in self.cache_times['response'].items():
            if current_time - created_time > ttl_seconds:
                expired_keys.append(key)
        
        for key in expired_keys:
            self.response_cache.pop(key, None)
            self.cache_times['response'].pop(key, None)
        
        # Repeat for TTS cache
        expired_keys = []
        for key, created_time in self.cache_times['tts'].items():
            if current_time - created_time > ttl_seconds:
                expired_keys.append(key)
        
        for key in expired_keys:
            self.tts_cache.pop(key, None)
            self.cache_times['tts'].pop(key, None)
    
    def cache_transcription(self, audio_data: bytes, transcription: str):
        """
        TRANSCRIPTION CACHING WITH LRU EVICTION

        EVICTION STRATEGY:
        1. Check if cache is at capacity limit
        2. If full, remove oldest entry (first in OrderedDict)
        3. Add new entry (becomes newest/last in OrderedDict)
        4. Update timestamp metadata for TTL tracking

        LRU IMPLEMENTATION:
        - OrderedDict maintains insertion order
        - First item = oldest (least recently used)
        - Last item = newest (most recently used)
        - get_transcription() moves accessed items to end
        
        """
        audio_hash = self._generate_audio_hash(audio_data)
        
        # LRU EVICTION: Remove oldest if at capacity
        if len(self.transcription_cache) >= Config.TRANSCRIPTION_CACHE_SIZE:
            oldest_key = next(iter(self.transcription_cache))
            self.transcription_cache.pop(oldest_key)
            self.cache_times['transcription'].pop(oldest_key, None)
        
        # Add new entry (becomes most recently used)
        self.transcription_cache[audio_hash] = transcription
        self.cache_times['transcription'][audio_hash] = time.time()
    
    def get_transcription(self, audio_data: bytes) -> Optional[str]:
        """Get cached transcription."""
        audio_hash = self._generate_audio_hash(audio_data)
        
        if audio_hash in self.transcription_cache:
            if not self._is_expired('transcription', audio_hash):
                # Move to end (most recently used)
                transcription = self.transcription_cache.pop(audio_hash)
                self.transcription_cache[audio_hash] = transcription
                return transcription
            else:
                # Remove expired
                self.transcription_cache.pop(audio_hash, None)
                self.cache_times['transcription'].pop(audio_hash, None)
        
        return None
    
    def cache_response(self, message: str, response: str):
        """Cache a chat response."""
        message_hash = self._generate_text_hash(message)
        
        # Remove oldest if at capacity
        if len(self.response_cache) >= Config.RESPONSE_CACHE_SIZE:
            oldest_key = next(iter(self.response_cache))
            self.response_cache.pop(oldest_key)
            self.cache_times['response'].pop(oldest_key, None)
        
        self.response_cache[message_hash] = response
        self.cache_times['response'][message_hash] = time.time()
    
    def get_response(self, message: str) -> Optional[str]:
        """Get cached response."""
        message_hash = self._generate_text_hash(message)
        
        if message_hash in self.response_cache:
            if not self._is_expired('response', message_hash):
                # Move to end (most recently used)
                response = self.response_cache.pop(message_hash)
                self.response_cache[message_hash] = response
                return response
            else:
                # Remove expired
                self.response_cache.pop(message_hash, None)
                self.cache_times['response'].pop(message_hash, None)
        
        return None
    
    def cache_tts_audio(self, text: str, audio_data: bytes):
        """Cache TTS audio data."""
        text_hash = self._generate_text_hash(text)
        
        # Remove oldest if at capacity
        if len(self.tts_cache) >= Config.TTS_CACHE_SIZE:
            oldest_key = next(iter(self.tts_cache))
            self.tts_cache.pop(oldest_key)
            self.cache_times['tts'].pop(oldest_key, None)
        
        self.tts_cache[text_hash] = audio_data
        self.cache_times['tts'][text_hash] = time.time()
    
    def get_tts_audio(self, text: str) -> Optional[bytes]:
        """Get cached TTS audio."""
        text_hash = self._generate_text_hash(text)
        
        if text_hash in self.tts_cache:
            if not self._is_expired('tts', text_hash):
                # Move to end (most recently used)
                audio_data = self.tts_cache.pop(text_hash)
                self.tts_cache[text_hash] = audio_data
                return audio_data
            else:
                # Remove expired
                self.tts_cache.pop(text_hash, None)
                self.cache_times['tts'].pop(text_hash, None)
        
        return None
    
    def cleanup(self):
        """Perform cleanup of expired cache entries."""
        self._cleanup_expired()
        print("Cache cleanup completed")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            'transcription_cache_size': len(self.transcription_cache),
            'response_cache_size': len(self.response_cache),
            'tts_cache_size': len(self.tts_cache),
            'cache_limits': {
                'transcription': Config.TRANSCRIPTION_CACHE_SIZE,
                'response': Config.RESPONSE_CACHE_SIZE,
                'tts': Config.TTS_CACHE_SIZE
            },
            'ttl_minutes': Config.CACHE_TTL_MINUTES
        }

# Global cache service instance
cache_service = CacheService()