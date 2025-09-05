import os
import threading
import time
import webbrowser
import subprocess
import sys
from datetime import datetime
from flask import Flask, request, jsonify, make_response, send_from_directory, send_file, Response
from flask_cors import CORS
from middleware.validation import validate_audio_upload, validate_json_request, validate_chat_request, validate_tts_request

import warnings
import logging

import asyncio
from services.pipeline import voice_pipeline
from services.database import database_service

# Import our modular components
from config import Config
from services.transcription import transcription_service
from services.chat import chat_service
from services.tts import tts_service
from services.cache import cache_service
from services.user_profile import user_profile_service  # New import
from middleware.validation import validate_audio_upload, validate_json_request, validate_chat_request
from middleware.rate_limit import require_rate_limit, rate_limiter

# Suppress specific warnings for cleaner output
warnings.filterwarnings("ignore", message="FP16 is not supported on CPU")
warnings.filterwarnings("ignore", message="Type mismatch in.*Config")
warnings.filterwarnings("ignore", category=UserWarning, module="coqpit")

# Reduce Flask development server warnings
logging.getLogger('werkzeug').setLevel(logging.ERROR)

# Initialize Flask app
app = Flask(__name__, static_folder='static')

# =============================================================================
# APPLICATION SETUP
# =============================================================================

def setup_cors():
    """Configure CORS settings."""
    CORS(app, 
         origins=Config.ALLOWED_ORIGINS,
         methods=['GET', 'POST', 'OPTIONS', 'PUT', 'DELETE'],
         allow_headers=['Content-Type', 'X-User-ID'],
         supports_credentials=True)

def setup_security_headers():
    """Configure security headers."""
    @app.after_request
    def after_request(response):
        origin = request.headers.get('Origin')
        if origin in Config.ALLOWED_ORIGINS:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Credentials'] = 'true'
        
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-User-ID'
        response.headers['Access-Control-Allow-Methods'] = 'GET,POST,OPTIONS,PUT,DELETE'
        
        # Security headers
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        
        return response

def setup_background_tasks():
    """Start background cleanup tasks."""
    def cleanup_task():
        """Background cleanup of caches and resources."""
        while True:
            try:
                time.sleep(Config.CLEANUP_INTERVAL_SECONDS)
                
                # Cleanup caches
                cache_service.cleanup()
                
                # Cleanup old user data if configured
                if Config.ENABLE_USER_DATA_CLEANUP:
                    user_profile_service.cleanup_old_data()
                
                stats = cache_service.get_stats()
                print(f"Cleanup completed. Cache sizes: "
                      f"Transcriptions={stats['transcription_cache_size']}, "
                      f"Responses={stats['response_cache_size']}, "
                      f"TTS={stats['tts_cache_size']}")
                
            except Exception as e:
                print(f"Cleanup task error: {e}")
    
    cleanup_thread = threading.Thread(target=cleanup_task, daemon=True)
    cleanup_thread.start()

# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def get_user_id_from_request() -> str:
    """Extract user ID from request headers or create anonymous ID."""
    user_id = request.headers.get('X-User-ID')
    
    if not user_id:
        # For anonymous users, create a session-based ID
        # In production, you'd want proper authentication
        client_ip = request.environ.get('HTTP_X_FORWARDED_FOR', request.remote_addr)
        user_id = user_profile_service.generate_user_id(f"anonymous_{client_ip}")
    
    return user_id

def validate_user_request(f):
    """Decorator to add user ID validation to routes."""
    from functools import wraps
    
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user_id = get_user_id_from_request()
        if not user_id:
            return jsonify({'error': 'User identification required'}), 400
        return f(*args, **kwargs)
    
    return decorated_function

# =============================================================================
# ENHANCED ROUTES WITH PERSONALITY INTEGRATION
# =============================================================================

@app.route('/static/<path:filename>')
def serve_static(filename):
    """Serve static files."""
    possible_paths = [
        os.path.join('static', filename),
        os.path.join('../static', filename),
        filename
    ]
    
    for path in possible_paths:
        if os.path.exists(path):
            directory = os.path.dirname(path)
            file_name = os.path.basename(path)
            return send_from_directory(directory if directory else '.', file_name)
    
    return jsonify({'error': f'File not found: {filename}'}), 404

@app.route('/')
def serve_index():
    """Serve main HTML file."""
    possible_paths = ['index.html', '../index.html']
    
    for path in possible_paths:
        if os.path.exists(path):
            return send_file(path)
    
    return jsonify({'error': 'index.html not found'}), 404

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint with personality service status."""
    config_summary = Config.get_summary()
    transcription_info = transcription_service.get_model_info()
    chat_info = chat_service.get_service_info()
    tts_info = tts_service.get_service_info()
    cache_stats = cache_service.get_stats()
    rate_limit_stats = rate_limiter.get_stats()
    
    # Add personality service info
    personality_stats = {
        'enabled': Config.ENABLE_PERSONALITY_ANALYSIS,
        'data_retention_days': Config.USER_DATA_RETENTION_DAYS,
        'total_profiles': len(os.listdir(user_profile_service.profiles_dir)) if os.path.exists(user_profile_service.profiles_dir) else 0
    }
    
    return jsonify({
        'status': 'Server is running',
        'config': config_summary,
        'services': {
            'transcription': transcription_info,
            'chat': chat_info,
            'tts': tts_info,
            'personality': personality_stats
        },
        'performance': cache_stats,
        'rate_limiting': rate_limit_stats
    })

# =============================================================================
# USER MANAGEMENT ROUTES
# =============================================================================

@app.route('/user/register', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_json_request
def register_user():
    """Register a new user or update existing user info."""
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        data = request.json
        username = data.get('username', '').strip()
        
        if not username or len(username) < 2:
            return jsonify({'error': 'Username must be at least 2 characters'}), 400
        
        if len(username) > 50:
            return jsonify({'error': 'Username must be less than 50 characters'}), 400
        
        # Generate user ID
        user_id = user_profile_service.generate_user_id(username)
        
        # Check if profile exists
        existing_profile = user_profile_service.load_user_profile(user_id)
        
        response_data = {
            'user_id': user_id,
            'username': username,
            'is_new_user': existing_profile is None,
            'greeting': user_profile_service.generate_personalized_greeting(user_id)
        }
        
        if existing_profile:
            response_data['profile_confidence'] = existing_profile.confidence_score
            response_data['last_conversation'] = existing_profile.last_updated
        
        return jsonify(response_data)
        
    except Exception as e:
        print(f"User registration error: {str(e)}")
        return jsonify({'error': 'User registration failed'}), 500

@app.route('/user/profile', methods=['GET'])
@require_rate_limit
@validate_user_request
def get_user_profile():
    """Get user personality profile summary."""
    try:
        user_id = get_user_id_from_request()
        profile = user_profile_service.load_user_profile(user_id)
        
        if not profile:
            return jsonify({'error': 'User profile not found'}), 404
        
        # Return safe subset of profile data
        profile_summary = {
            'emotional_baseline': profile.emotional_baseline,
            'communication_style': profile.communication_style,
            'topics_of_interest': profile.topics_of_interest[:10],  # Limit to 10
            'preferred_ai_persona': profile.preferred_ai_persona,
            'confidence_score': profile.confidence_score,
            'conversation_count': len(user_profile_service.get_recent_conversations(user_id, days=30)),
            'last_updated': profile.last_updated
        }
        
        return jsonify(profile_summary)
        
    except Exception as e:
        print(f"Profile retrieval error: {str(e)}")
        return jsonify({'error': 'Failed to retrieve profile'}), 500

@app.route('/user/conversations', methods=['GET'])
@require_rate_limit
@validate_user_request  
def get_user_conversations():
    """Get user's recent conversations."""
    try:
        user_id = get_user_id_from_request()
        days = int(request.args.get('days', 7))
        days = min(days, 30)  # Limit to 30 days max
        
        conversations = user_profile_service.get_recent_conversations(user_id, days=days)
        
        # Return summarized conversation data
        conversation_summaries = []
        for conv in conversations:
            conversation_summaries.append({
                'session_id': conv.session_id,
                'date': conv.start_time[:10],  # Just the date part
                'session_type': conv.session_type,
                'mood_start': conv.mood_start,
                'mood_end': conv.mood_end,
                'key_topics': conv.key_topics[:5],  # Limit topics
                'summary': conv.summary_text[:200] + '...' if len(conv.summary_text) > 200 else conv.summary_text
            })
        
        return jsonify({
            'conversations': conversation_summaries,
            'total_count': len(conversations)
        })
        
    except Exception as e:
        print(f"Conversation retrieval error: {str(e)}")
        return jsonify({'error': 'Failed to retrieve conversations'}), 500

# =============================================================================
# ENHANCED CHAT ROUTES WITH PERSONALITY
# =============================================================================

@app.route('/chat/start-session', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_json_request
@validate_user_request
def start_chat_session():
    """Start a new conversation session with personality context."""
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        user_id = get_user_id_from_request()
        data = request.json
        
        # Detect session type from first message or explicit parameter
        session_type = data.get('session_type', 'general')
        first_message = data.get('first_message', '')
        
        if first_message and session_type == 'general':
            current_hour = datetime.now().hour
            session_type = user_profile_service.detect_session_type(first_message, current_hour)
        
        # Start session
        session_id = user_profile_service.start_conversation_session(user_id, session_type)
        
        # Generate personalized greeting
        greeting = user_profile_service.generate_personalized_greeting(user_id)
        
        # Get conversation context for AI
        context = user_profile_service.get_conversation_context(user_id)
        
        return jsonify({
            'session_id': session_id,
            'session_type': session_type,
            'greeting': greeting,
            'context': {
                'recent_topics': context['recent_topics'],
                'emotional_state': context['emotional_state'],
                'ongoing_goals': context['ongoing_goals']
            }
        })
        
    except Exception as e:
        print(f"Session start error: {str(e)}")
        return jsonify({'error': 'Failed to start session'}), 500

@app.route('/chat/enhanced', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_json_request
@validate_chat_request
@validate_user_request
def enhanced_chat_completion():
    """
    Enhanced chat endpoint with personality-aware responses.
    
    This replaces the basic /chat endpoint with personality integration:
    - Analyzes user mood and emotional state
    - Applies personalized system prompts
    - Tracks conversation for personality learning
    - Provides contextually appropriate responses
    """
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        user_id = get_user_id_from_request()
        data = request.json
        messages = data.get('messages', [])
        session_id = data.get('session_id')
        
        # Get user message for analysis
        user_message = None
        for msg in messages:
            if msg.get('role') == 'user':
                user_message = msg.get('content', '')
                break
        
        if not user_message:
            return jsonify({'error': 'No user message found'}), 400
        
        # Detect mood and session type
        current_hour = datetime.now().hour
        mood_analysis = user_profile_service.detect_user_mood(user_message)
        session_type = data.get('session_type', 
                               user_profile_service.detect_session_type(user_message, current_hour))
        
        # Add message to session if session_id provided
        if session_id:
            user_profile_service.add_message_to_session(session_id, 'user', user_message)
        
        # Generate personalized system prompt
        system_prompt = user_profile_service.get_personalized_system_prompt(user_id, session_type)
        
        # Modify messages to include personalized system prompt
        enhanced_messages = [{'role': 'system', 'content': system_prompt}]
        
        # Add user messages (skip any existing system messages)
        for msg in messages:
            if msg.get('role') != 'system':
                enhanced_messages.append(msg)
        
        # Get AI response using enhanced chat service
        response_text = chat_service.get_response_sync(enhanced_messages)
        
        # Add AI response to session
        if session_id:
            user_profile_service.add_message_to_session(session_id, 'assistant', response_text)
        
        # Analyze conversation for personality insights (async)
        if Config.ENABLE_PERSONALITY_ANALYSIS:
            try:
                conversation_analysis = user_profile_service.analyze_conversation_for_personality(
                    user_id, 
                    [{'role': 'user', 'content': user_message}]
                )
                user_profile_service.update_user_personality(user_id, conversation_analysis)
            except Exception as analysis_error:
                print(f"Personality analysis error (non-critical): {analysis_error}")
        
        return jsonify({
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": response_text
                }
            }],
            "session_context": {
                "session_type": session_type,
                "detected_mood": mood_analysis['primary_mood'],
                "needs_support": mood_analysis['needs_support']
            }
        })
        
    except Exception as e:
        print(f"Enhanced chat completion error: {str(e)}")
        error_message = str(e)
        
        # Provide user-friendly error messages
        if "timeout" in error_message.lower():
            return jsonify({'error': 'Request timeout - please try again'}), 408
        elif "temporarily unavailable" in error_message.lower():
            return jsonify({'error': 'Chat service temporarily unavailable'}), 503
        else:
            return jsonify({'error': 'Chat service error'}), 500

@app.route('/chat/end-session', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_json_request
@validate_user_request
def end_chat_session():
    """End conversation session and generate summary."""
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        user_id = get_user_id_from_request()
        data = request.json
        session_id = data.get('session_id')
        mood_end = data.get('mood_end')
        
        if not session_id:
            return jsonify({'error': 'Session ID required'}), 400
        
        # End session and get summary
        summary = user_profile_service.end_conversation_session(session_id, mood_end)
        
        if not summary:
            return jsonify({'error': 'Session not found'}), 404
        
        return jsonify({
            'session_summary': {
                'session_type': summary.session_type,
                'duration_minutes': (datetime.fromisoformat(summary.end_time.replace('Z', '')) - 
                                   datetime.fromisoformat(summary.start_time.replace('Z', ''))).seconds // 60,
                'key_topics': summary.key_topics,
                'action_items': summary.action_items,
                'mood_change': f"{summary.mood_start} → {summary.mood_end}",
                'summary_text': summary.summary_text
            }
        })
        
    except Exception as e:
        print(f"Session end error: {str(e)}")
        return jsonify({'error': 'Failed to end session'}), 500

# =============================================================================
# ENHANCED AUDIO PROCESSING ROUTES
# =============================================================================

@app.route('/transcribe', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_audio_upload
def transcribe_audio():
    """Enhanced transcription with user context."""
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        audio_file = request.files['file']
        audio_data = audio_file.read()
        
        if len(audio_data) < 1000:
            return jsonify({'error': 'Audio file too small'}), 400
        
        # Get user context for better transcription
        user_id = get_user_id_from_request()
        context = user_profile_service.get_conversation_context(user_id)
        
        # Transcribe using service
        transcription = transcription_service.transcribe_audio_sync(audio_data)
        
        return jsonify({
            'text': transcription,
            'language': 'auto-detected',
            'confidence': 1.0,
            'context': {
                'user_topics': context['recent_topics'][:3] if context['recent_topics'] else []
            }
        })
        
    except Exception as e:
        print(f"Transcription error: {str(e)}")
        error_message = str(e)
        
        if "No speech detected" in error_message:
            return jsonify({'error': 'No speech detected in audio'}), 400
        elif "timeout" in error_message.lower():
            return jsonify({'error': 'Transcription timeout - please try shorter audio'}), 408
        else:
            return jsonify({'error': 'Transcription service temporarily unavailable'}), 500

@app.route('/voice-complete-enhanced', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_audio_upload
@validate_user_request
def complete_voice_pipeline_enhanced():
    """
    Enhanced voice-to-voice pipeline with personality integration.
    
    This is the premium endpoint that provides:
    - Personality-aware transcription context
    - Mood detection from voice patterns (future enhancement)
    - Personalized AI responses
    - Session tracking and learning
    """
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        user_id = get_user_id_from_request()
        audio_file = request.files['file']
        audio_data = audio_file.read()
        
        if len(audio_data) < 1000:
            return jsonify({'error': 'Audio file too small'}), 400
        
        # Get session info from headers
        session_id = request.headers.get('X-Session-ID')
        session_type = request.headers.get('X-Session-Type', 'general')
        
        # Enhanced pipeline processing with personality context
        def run_enhanced_pipeline():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(
                    voice_pipeline.process_voice_with_personality(
                        audio_data, user_id, session_id, session_type
                    )
                )
            finally:
                loop.close()
        
        # Execute enhanced pipeline
        transcribed_text, ai_response_text, audio_response = run_enhanced_pipeline()
        
        # Add to session if provided
        if session_id:
            user_profile_service.add_message_to_session(session_id, 'user', transcribed_text)
            user_profile_service.add_message_to_session(session_id, 'assistant', ai_response_text)
        
        return Response(
            audio_response,
            mimetype='audio/wav',
            headers={
                'Content-Disposition': 'inline; filename=response.wav',
                'Content-Length': str(len(audio_response)),
                'X-Transcribed-Text': transcribed_text[:100],
                'X-AI-Response': ai_response_text[:100],
                'X-Session-Type': session_type
            }
        )
        
    except Exception as e:
        print(f"Enhanced voice pipeline error: {str(e)}")
        error_message = str(e)
        
        if "timeout" in error_message.lower():
            return jsonify({'error': 'Processing timeout - please try shorter audio'}), 408
        else:
            return jsonify({'error': 'Enhanced voice processing failed'}), 500

# =============================================================================
# EXISTING ROUTES (MAINTAINED FOR COMPATIBILITY)
# =============================================================================

@app.route('/chat', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_json_request
@validate_chat_request
def chat_completion():
    """Original chat endpoint (maintained for compatibility)."""
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        data = request.json
        messages = data.get('messages', [])
        
        response_text = chat_service.get_response_sync(messages)
        
        return jsonify({
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": response_text
                }
            }]
        })
        
    except Exception as e:
        print(f"Chat completion error: {str(e)}")
        error_message = str(e)
        
        if "timeout" in error_message.lower():
            return jsonify({'error': 'Request timeout - please try again'}), 408
        elif "temporarily unavailable" in error_message.lower():
            return jsonify({'error': 'Chat service temporarily unavailable'}), 503
        else:
            return jsonify({'error': 'Chat service error'}), 500

@app.route('/synthesize', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_json_request
@validate_tts_request
def synthesize_speech():
    """Convert text to speech."""
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        data = request.json
        text = data.get('text', '')
        
        if not text or not text.strip():
            return jsonify({'error': 'No text provided'}), 400
        
        if len(text) > 1000:
            return jsonify({'error': 'Text too long (max 1000 characters)'}), 400
        
        audio_data = tts_service.synthesize_speech_sync(text)
        
        return Response(
            audio_data,
            mimetype='audio/wav',
            headers={
                'Content-Disposition': 'inline; filename=speech.wav',
                'Content-Length': str(len(audio_data))
            }
        )
        
    except Exception as e:
        print(f"TTS synthesis error: {str(e)}")
        error_message = str(e)
        
        if "timeout" in error_message.lower():
            return jsonify({'error': 'Speech synthesis timeout - please try shorter text'}), 408
        elif "No text provided" in error_message:
            return jsonify({'error': 'No text provided for synthesis'}), 400
        else:
            return jsonify({'error': 'Speech synthesis service temporarily unavailable'}), 500

@app.route('/voice-complete', methods=['POST', 'OPTIONS'])
@require_rate_limit
@validate_audio_upload
def complete_voice_pipeline():
    """Original voice pipeline (maintained for compatibility)."""
    if request.method == 'OPTIONS':
        return make_response('', 200)
    
    try:
        audio_file = request.files['file']
        audio_data = audio_file.read()
        
        if len(audio_data) < 1000:
            return jsonify({'error': 'Audio file too small'}), 400
        
        def run_pipeline():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(
                    voice_pipeline.process_voice_optimized(audio_data)
                )
            finally:
                loop.close()
        
        transcribed_text, audio_response = run_pipeline()
        
        return Response(
            audio_response,
            mimetype='audio/wav',
            headers={
                'Content-Disposition': 'inline; filename=response.wav',
                'Content-Length': str(len(audio_response)),
                'X-Transcribed-Text': transcribed_text[:100]
            }
        )
        
    except Exception as e:
        print(f"Voice pipeline error: {str(e)}")
        error_message = str(e)
        
        if "timeout" in error_message.lower():
            return jsonify({'error': 'Processing timeout - please try shorter audio'}), 408
        else:
            return jsonify({'error': 'Voice processing failed'}), 500

# =============================================================================
# UTILITY FUNCTIONS (CONTINUED)
# =============================================================================

def validate_environment():
    """Validate application environment and configuration."""
    is_valid, message = Config.validate()
    if not is_valid:
        print(f"Configuration Error: {message}")
        return False
    
    required_files = ['index.html', '../index.html']
    found_index = False
    for file_path in required_files:
        if os.path.exists(file_path):
            found_index = True
            break
    
    if not found_index:
        print("ERROR: index.html not found in current directory or parent directory")
        return False
    
    return True

def open_browser():
    """Open browser to application URL."""
    url = f"http://localhost:{Config.PORT}"
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", "-a", "Safari", url], check=True)
        else:
            webbrowser.open(url)
        return True
    except Exception as e:
        print(f"Could not auto-open browser: {e}")
        return False

def delayed_browser_open():
    """Open browser after a short delay."""
    time.sleep(2)
    open_browser()

# =============================================================================
# APPLICATION STARTUP
# =============================================================================

def initialize_app():
    """Initialize the application."""
    print("Starting MochiAI Companion server...")
    
    if not validate_environment():
        return False
    
    setup_cors()
    setup_security_headers()
    setup_background_tasks()
    
    print("✓ Configuration validated")
    print("✓ Services initialized")
    print(f"✓ Security configured for origins: {Config.ALLOWED_ORIGINS}")
    print(f"✓ Rate limiting: {Config.RATE_LIMIT_PER_MINUTE}/min, {Config.RATE_LIMIT_PER_HOUR}/hour")
    print(f"✓ Background cleanup running every {Config.CLEANUP_INTERVAL_SECONDS}s")
    print(f"✓ TTS service initialized with model: {Config.TTS_MODEL}")
    print(f"✓ Personality analysis: {'Enabled' if Config.ENABLE_PERSONALITY_ANALYSIS else 'Disabled'}")
    print(f"✓ User data retention: {Config.USER_DATA_RETENTION_DAYS} days")
    
    return True

if __name__ == '__main__':
    if not initialize_app():
        sys.exit(1)
    
    print(f"MochiAI server will run on http://localhost:{Config.PORT}")
    print("🤖 Personality-aware companion AI ready!")
    
    browser_thread = threading.Thread(target=delayed_browser_open, daemon=True)
    browser_thread.start()
    
    try:
        app.run(
            debug=Config.DEBUG,
            host=Config.HOST,
            port=Config.PORT,
            threaded=True
        )
    except KeyboardInterrupt:
        print("\nShutting down MochiAI server...")
    finally:
        print("Cleaning up resources...")
        transcription_service.shutdown()
        chat_service.shutdown()
        tts_service.shutdown()
        voice_pipeline.shutdown()
        print("MochiAI server shutdown complete.")