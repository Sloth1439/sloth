import os
from typing import List
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Centralized configuration for MochiAI Companion application."""
    
    # =============================================================================
    # SECURITY CONFIGURATION
    # =============================================================================
    CLAUDE_API_KEY = os.getenv('CLAUDE_API_KEY')
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-key-change-in-production')
    
    # =============================================================================
    # SERVER CONFIGURATION
    # =============================================================================
    HOST = os.getenv('HOST', '0.0.0.0')
    PORT = int(os.getenv('PORT', 5000))
    DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'
    
    # CORS Configuration
    ALLOWED_ORIGINS = [
        "http://localhost:5000",
        "http://127.0.0.1:5000",
        "http://localhost:3000",  # React development server
        "http://127.0.0.1:3000"   # React development server
    ]

    # =============================================================================
    # PERSONALITY & USER MANAGEMENT CONFIGURATION
    # =============================================================================
    
    # Enable/disable personality analysis features
    ENABLE_PERSONALITY_ANALYSIS = os.getenv('ENABLE_PERSONALITY_ANALYSIS', 'True').lower() == 'true'
    
    # User data retention (GDPR compliance)
    USER_DATA_RETENTION_DAYS = int(os.getenv('USER_DATA_RETENTION_DAYS', 90))
    
    # Enable automatic cleanup of old user data
    ENABLE_USER_DATA_CLEANUP = os.getenv('ENABLE_USER_DATA_CLEANUP', 'True').lower() == 'true'
    
    # User privacy settings
    ANONYMIZE_USER_IDS = os.getenv('ANONYMIZE_USER_IDS', 'True').lower() == 'true'
    
    # Personality analysis sensitivity
    PERSONALITY_CONFIDENCE_THRESHOLD = float(os.getenv('PERSONALITY_CONFIDENCE_THRESHOLD', 0.3))
    PERSONALITY_UPDATE_FREQUENCY = int(os.getenv('PERSONALITY_UPDATE_FREQUENCY', 5))  # Updates per session
    
    # Session management
    SESSION_TIMEOUT_MINUTES = int(os.getenv('SESSION_TIMEOUT_MINUTES', 60))
    MAX_CONCURRENT_SESSIONS = int(os.getenv('MAX_CONCURRENT_SESSIONS', 10))
    
    # Conversation tracking
    MAX_CONVERSATION_LENGTH = int(os.getenv('MAX_CONVERSATION_LENGTH', 50))  # messages per session
    SAVE_CONVERSATION_SUMMARIES = os.getenv('SAVE_CONVERSATION_SUMMARIES', 'True').lower() == 'true'
    
    # =============================================================================
    # AI COMPANION PERSONA CONFIGURATION
    # =============================================================================
    
    # Default AI personas available
    AVAILABLE_AI_PERSONAS = [
        'supportive',    # Warm, empathetic, good listener
        'motivational',  # Encouraging, goal-oriented
        'analytical',    # Logical, structured thinking
        'casual',        # Friendly, informal, relaxed
        'nurturing'      # Gentle, caring, protective
    ]
    
    # Bedtime conversation optimizations
    BEDTIME_RESPONSE_MAX_LENGTH = int(os.getenv('BEDTIME_RESPONSE_MAX_LENGTH', 150))  # words
    BEDTIME_CALMING_KEYWORDS = [
        'peaceful', 'calm', 'rest', 'gentle', 'soothing', 
        'tomorrow', 'breathe', 'relax', 'safe', 'quiet'
    ]
    
    # Morning conversation optimizations  
    MORNING_ENERGY_LEVEL = os.getenv('MORNING_ENERGY_LEVEL', 'moderate')  # low, moderate, high
    MORNING_SUMMARY_ENABLED = os.getenv('MORNING_SUMMARY_ENABLED', 'True').lower() == 'true'
    
    # =============================================================================
    # INTEGRATIONS CONFIGURATION
    # =============================================================================
    
    # Apple Reminders integration
    APPLE_REMINDERS_ENABLED = os.getenv('APPLE_REMINDERS_ENABLED', 'False').lower() == 'true'
    APPLE_REMINDERS_API_KEY = os.getenv('APPLE_REMINDERS_API_KEY')
    
    # Calendar integration
    CALENDAR_INTEGRATION_ENABLED = os.getenv('CALENDAR_INTEGRATION_ENABLED', 'False').lower() == 'true'
    GOOGLE_CALENDAR_API_KEY = os.getenv('GOOGLE_CALENDAR_API_KEY')
    
    # Email/notification integration
    EMAIL_INTEGRATION_ENABLED = os.getenv('EMAIL_INTEGRATION_ENABLED', 'False').lower() == 'true'
    SMTP_SERVER = os.getenv('SMTP_SERVER')
    SMTP_PORT = int(os.getenv('SMTP_PORT', 587))
    SMTP_USERNAME = os.getenv('SMTP_USERNAME')
    SMTP_PASSWORD = os.getenv('SMTP_PASSWORD')
    
    # =============================================================================
    # PERFORMANCE OPTIMIZATIONS
    # =============================================================================
    
    # TTS Speed Optimizations
    TTS_MODEL = os.getenv('TTS_MODEL', 'tts_models/en/ljspeech/fast_pitch')  # Fast model
    TTS_SAMPLE_RATE = int(os.getenv('TTS_SAMPLE_RATE', 16000))  # Lower = faster
    TTS_CHUNK_SIZE = int(os.getenv('TTS_CHUNK_SIZE', 50))  # Process in smaller chunks
    TTS_TIMEOUT = int(os.getenv('TTS_TIMEOUT', 30))  # Seconds
    
    # Concurrency Increases
    MAX_CONCURRENT_TRANSCRIPTION = int(os.getenv('MAX_CONCURRENT_TRANSCRIPTION', 3))
    MAX_CONCURRENT_CHAT = int(os.getenv('MAX_CONCURRENT_CHAT', 4))
    MAX_CONCURRENT_TTS = int(os.getenv('MAX_CONCURRENT_TTS', 3))
    
    # Enhanced Cache Sizes for Personality Features
    TRANSCRIPTION_CACHE_SIZE = int(os.getenv('TRANSCRIPTION_CACHE_SIZE', 200))
    RESPONSE_CACHE_SIZE = int(os.getenv('RESPONSE_CACHE_SIZE', 500))
    TTS_CACHE_SIZE = int(os.getenv('TTS_CACHE_SIZE', 300))
    PERSONALITY_CACHE_SIZE = int(os.getenv('PERSONALITY_CACHE_SIZE', 100))  # New cache
    
    # Model Pre-loading
    PRELOAD_MODELS = os.getenv('PRELOAD_MODELS', 'True').lower() == 'true'
    MODEL_WARM_UP = os.getenv('MODEL_WARM_UP', 'True').lower() == 'true'
    
    # Timeouts
    TRANSCRIPTION_TIMEOUT = int(os.getenv('TRANSCRIPTION_TIMEOUT', 15))
    CHAT_TIMEOUT = int(os.getenv('CHAT_TIMEOUT', 20))
    PERSONALITY_ANALYSIS_TIMEOUT = int(os.getenv('PERSONALITY_ANALYSIS_TIMEOUT', 5))
    
    # =============================================================================
    # RATE LIMITING & SECURITY
    # =============================================================================
    
    # Rate Limiting
    RATE_LIMIT_PER_MINUTE = int(os.getenv('RATE_LIMIT_PER_MINUTE', 15))  # Increased for personality features
    RATE_LIMIT_PER_HOUR = int(os.getenv('RATE_LIMIT_PER_HOUR', 100))     # Increased for personality features
    
    # File Upload Limits
    MAX_AUDIO_SIZE_MB = int(os.getenv('MAX_AUDIO_SIZE_MB', 10))
    MAX_MESSAGE_LENGTH = int(os.getenv('MAX_MESSAGE_LENGTH', 1000))
    ALLOWED_AUDIO_TYPES = [
        'audio/wav', 
        'audio/webm', 
        'audio/mp4', 
        'audio/mpeg',
        'audio/webm; codecs=opus',
        'audio/ogg'
    ]
    
    # =============================================================================
    # CACHE & PERFORMANCE SETTINGS
    # =============================================================================
    
    # Cache TTL
    CACHE_TTL_MINUTES = int(os.getenv('CACHE_TTL_MINUTES', 30))
    PERSONALITY_CACHE_TTL_HOURS = int(os.getenv('PERSONALITY_CACHE_TTL_HOURS', 24))
    
    # Chat History
    MAX_CHAT_HISTORY = int(os.getenv('MAX_CHAT_HISTORY', 20))
    
    # Background Tasks
    CLEANUP_INTERVAL_SECONDS = int(os.getenv('CLEANUP_INTERVAL_SECONDS', 300))  # 5 minutes
    PERSONALITY_ANALYSIS_INTERVAL = int(os.getenv('PERSONALITY_ANALYSIS_INTERVAL', 3600))  # 1 hour
    
    # Concurrent Processing
    MAX_CONCURRENT_TRANSCRIPTIONS = int(os.getenv('MAX_CONCURRENT_TRANSCRIPTIONS', 3))
    MAX_CONCURRENT_PERSONALITY_ANALYSIS = int(os.getenv('MAX_CONCURRENT_PERSONALITY_ANALYSIS', 2))
    
    # =============================================================================
    # CLAUDE API SETTINGS
    # =============================================================================
    
    CLAUDE_MODEL = os.getenv('CLAUDE_MODEL', 'claude-sonnet-4-20250514')
    CLAUDE_MAX_TOKENS = int(os.getenv('CLAUDE_MAX_TOKENS', 150))
    CLAUDE_API_URL = 'https://api.anthropic.com/v1/messages'
    CLAUDE_API_VERSION = '2023-06-01'
    
    # Enhanced Claude settings for personality
    CLAUDE_TEMPERATURE = float(os.getenv('CLAUDE_TEMPERATURE', 0.7))
    CLAUDE_MAX_TOKENS_BEDTIME = int(os.getenv('CLAUDE_MAX_TOKENS_BEDTIME', 100))  # Shorter for bedtime
    CLAUDE_MAX_TOKENS_MORNING = int(os.getenv('CLAUDE_MAX_TOKENS_MORNING', 200))  # Longer for morning planning
    
    # =============================================================================
    # WHISPER SETTINGS
    # =============================================================================
    
    WHISPER_MODEL = os.getenv('WHISPER_MODEL', 'small')  # Better accuracy than base
    WHISPER_LANGUAGE = os.getenv('WHISPER_LANGUAGE', 'en')
    
    # Audio processing
    AUDIO_SAMPLE_RATE = int(os.getenv('AUDIO_SAMPLE_RATE', 16000))  # Whisper's preferred
    AUDIO_MIN_DURATION = float(os.getenv('AUDIO_MIN_DURATION', 0.8))   # Minimum recording
    AUDIO_MAX_DURATION = int(os.getenv('AUDIO_MAX_DURATION', 30))      # Maximum recording
    
    # =============================================================================
    # TTS SETTINGS
    # =============================================================================
    
    TTS_CACHE_SIZE = int(os.getenv('TTS_CACHE_SIZE', 300))  # Increased for personality responses
    MAX_CONCURRENT_TTS = int(os.getenv('MAX_CONCURRENT_TTS', 3))
    
    # Personality-aware TTS settings
    TTS_VOICE_SPEED_BEDTIME = float(os.getenv('TTS_VOICE_SPEED_BEDTIME', 0.9))  # Slower for bedtime
    TTS_VOICE_SPEED_MORNING = float(os.getenv('TTS_VOICE_SPEED_MORNING', 1.1))  # Faster for morning
    TTS_VOICE_SPEED_NORMAL = float(os.getenv('TTS_VOICE_SPEED_NORMAL', 1.0))
    
    # =============================================================================
    # DATA STORAGE CONFIGURATION
    # =============================================================================
    
    # Data directories
    USER_DATA_DIR = os.getenv('USER_DATA_DIR', 'user_data')
    USER_PROFILES_DIR = os.path.join(USER_DATA_DIR, 'profiles')
    CONVERSATIONS_DIR = os.path.join(USER_DATA_DIR, 'conversations')
    CACHE_DIR = os.path.join(USER_DATA_DIR, 'cache')
    
    # Database settings (for future SQLite integration)
    DATABASE_ENABLED = os.getenv('DATABASE_ENABLED', 'False').lower() == 'true'
    DATABASE_PATH = os.getenv('DATABASE_PATH', os.path.join(USER_DATA_DIR, 'mochiai.db'))
    
    # Backup settings
    ENABLE_DATA_BACKUPS = os.getenv('ENABLE_DATA_BACKUPS', 'True').lower() == 'true'
    BACKUP_INTERVAL_HOURS = int(os.getenv('BACKUP_INTERVAL_HOURS', 24))
    BACKUP_RETENTION_DAYS = int(os.getenv('BACKUP_RETENTION_DAYS', 7))
    
    # =============================================================================
    # LOGGING & MONITORING
    # =============================================================================
    
    # Logging levels
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    LOG_TO_FILE = os.getenv('LOG_TO_FILE', 'True').lower() == 'true'
    LOG_FILE_PATH = os.getenv('LOG_FILE_PATH', 'mochiai.log')
    
    # Monitoring settings
    ENABLE_PERFORMANCE_MONITORING = os.getenv('ENABLE_PERFORMANCE_MONITORING', 'True').lower() == 'true'
    ENABLE_USER_ANALYTICS = os.getenv('ENABLE_USER_ANALYTICS', 'False').lower() == 'true'  # Privacy-conscious default
    
    # =============================================================================
    # HARDWARE INTEGRATION (Future Features)
    # =============================================================================
    
    # Wake detection (for morning initialization)
    WAKE_DETECTION_ENABLED = os.getenv('WAKE_DETECTION_ENABLED', 'False').lower() == 'true'
    WAKE_DETECTION_SENSOR = os.getenv('WAKE_DETECTION_SENSOR', 'motion')  # motion, light, sound
    
    # Sleep tracking integration
    SLEEP_TRACKING_ENABLED = os.getenv('SLEEP_TRACKING_ENABLED', 'False').lower() == 'true'
    
    # =============================================================================
    # VALIDATION METHODS
    # =============================================================================
    
    @classmethod
    def validate(cls) -> tuple[bool, str]:
        """Validate configuration settings."""
        # API Key validation
        if not cls.CLAUDE_API_KEY:
            return False, "CLAUDE_API_KEY environment variable is required"
        
        if cls.CLAUDE_API_KEY == "sk-ant-your-key-here":
            return False, "Please set a valid Claude API key"
        
        # Basic validation
        if cls.MAX_AUDIO_SIZE_MB <= 0:
            return False, "MAX_AUDIO_SIZE_MB must be positive"
        
        if cls.RATE_LIMIT_PER_MINUTE <= 0:
            return False, "RATE_LIMIT_PER_MINUTE must be positive"
        
        # Personality settings validation
        if cls.USER_DATA_RETENTION_DAYS < 1:
            return False, "USER_DATA_RETENTION_DAYS must be at least 1"
        
        if cls.PERSONALITY_CONFIDENCE_THRESHOLD < 0 or cls.PERSONALITY_CONFIDENCE_THRESHOLD > 1:
            return False, "PERSONALITY_CONFIDENCE_THRESHOLD must be between 0 and 1"
        
        # Integration validation
        if cls.APPLE_REMINDERS_ENABLED and not cls.APPLE_REMINDERS_API_KEY:
            return False, "APPLE_REMINDERS_API_KEY required when Apple Reminders is enabled"
        
        if cls.EMAIL_INTEGRATION_ENABLED and not cls.SMTP_SERVER:
            return False, "SMTP_SERVER required when email integration is enabled"
        
        # File system validation
        try:
            os.makedirs(cls.USER_DATA_DIR, exist_ok=True)
            os.makedirs(cls.USER_PROFILES_DIR, exist_ok=True)
            os.makedirs(cls.CONVERSATIONS_DIR, exist_ok=True)
            os.makedirs(cls.CACHE_DIR, exist_ok=True)
        except Exception as e:
            return False, f"Cannot create data directories: {e}"
        
        return True, "Configuration valid"
    
    @classmethod
    def get_summary(cls) -> dict:
        """Get configuration summary for health checks."""
        return {
            'api_configured': bool(cls.CLAUDE_API_KEY and 
                                 cls.CLAUDE_API_KEY != "sk-ant-your-key-here"),
            'personality_enabled': cls.ENABLE_PERSONALITY_ANALYSIS,
            'models': {
                'whisper': cls.WHISPER_MODEL,
                'tts': cls.TTS_MODEL,
                'claude': cls.CLAUDE_MODEL
            },
            'rate_limits': {
                'per_minute': cls.RATE_LIMIT_PER_MINUTE,
                'per_hour': cls.RATE_LIMIT_PER_HOUR
            },
            'cache_config': {
                'transcription_cache_size': cls.TRANSCRIPTION_CACHE_SIZE,
                'response_cache_size': cls.RESPONSE_CACHE_SIZE,
                'tts_cache_size': cls.TTS_CACHE_SIZE,
                'personality_cache_size': cls.PERSONALITY_CACHE_SIZE,
                'ttl_minutes': cls.CACHE_TTL_MINUTES
            },
            'personality_config': {
                'data_retention_days': cls.USER_DATA_RETENTION_DAYS,
                'available_personas': cls.AVAILABLE_AI_PERSONAS,
                'confidence_threshold': cls.PERSONALITY_CONFIDENCE_THRESHOLD
            },
            'integrations': {
                'apple_reminders': cls.APPLE_REMINDERS_ENABLED,
                'calendar': cls.CALENDAR_INTEGRATION_ENABLED,
                'email': cls.EMAIL_INTEGRATION_ENABLED
            }
        }
    
    @classmethod
    def get_persona_config(cls, persona: str) -> dict:
        """Get configuration for a specific AI persona."""
        persona_configs = {
            'supportive': {
                'max_tokens': cls.CLAUDE_MAX_TOKENS,
                'temperature': 0.7,
                'response_style': 'warm',
                'avg_response_length': 'medium'
            },
            'motivational': {
                'max_tokens': cls.CLAUDE_MAX_TOKENS + 50,
                'temperature': 0.8,
                'response_style': 'energetic',
                'avg_response_length': 'medium-long'
            },
            'analytical': {
                'max_tokens': cls.CLAUDE_MAX_TOKENS + 100,
                'temperature': 0.3,
                'response_style': 'structured',
                'avg_response_length': 'long'
            },
            'bedtime': {
                'max_tokens': cls.CLAUDE_MAX_TOKENS_BEDTIME,
                'temperature': 0.4,
                'response_style': 'calming',
                'avg_response_length': 'short',
                'tts_speed': cls.TTS_VOICE_SPEED_BEDTIME
            },
            'morning': {
                'max_tokens': cls.CLAUDE_MAX_TOKENS_MORNING,
                'temperature': 0.6,
                'response_style': 'energizing',
                'avg_response_length': 'medium-long',
                'tts_speed': cls.TTS_VOICE_SPEED_MORNING
            }
        }
        
        return persona_configs.get(persona, persona_configs['supportive'])
    
    @classmethod
    def get_user_data_paths(cls, user_id: str) -> dict:
        """Get file paths for user data storage."""
        return {
            'profile_path': os.path.join(cls.USER_PROFILES_DIR, f"{user_id}.json"),
            'conversations_dir': os.path.join(cls.CONVERSATIONS_DIR, user_id),
            'cache_dir': os.path.join(cls.CACHE_DIR, user_id)
        }