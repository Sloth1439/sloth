from functools import wraps
from flask import request, jsonify
from config import Config

def validate_audio_upload(f):
    """Validate audio file upload."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Check if file is present
        if 'file' not in request.files:
            return jsonify({'error': 'No audio file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Check file size
        file.seek(0, 2)  # Seek to end
        size = file.tell()
        file.seek(0)  # Reset to beginning
        
        max_size = Config.MAX_AUDIO_SIZE_MB * 1024 * 1024
        if size > max_size:
            return jsonify({
                'error': f'File too large. Max size: {Config.MAX_AUDIO_SIZE_MB}MB'
            }), 413
        
        # Check content type
        content_type = file.content_type
        if content_type not in Config.ALLOWED_AUDIO_TYPES:
            return jsonify({
                'error': f'Invalid audio type. Allowed: {", ".join(Config.ALLOWED_AUDIO_TYPES)}'
            }), 415
        
        return f(*args, **kwargs)
    
    return decorated_function

def validate_json_request(f):
    """Validate JSON request."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not request.is_json:
            return jsonify({'error': 'Request must be JSON'}), 400
        
        try:
            data = request.get_json()
            if data is None:
                return jsonify({'error': 'Invalid JSON'}), 400
        except Exception:
            return jsonify({'error': 'Invalid JSON format'}), 400
        
        return f(*args, **kwargs)
    
    return decorated_function

def validate_chat_request(f):
    """Validate chat completion request."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        data = request.json
        
        if 'messages' not in data:
            return jsonify({'error': 'Messages array required'}), 400
        
        messages = data['messages']
        if not isinstance(messages, list) or len(messages) == 0:
            return jsonify({'error': 'Messages must be non-empty array'}), 400
        
        # Validate message format
        for msg in messages:
            if not isinstance(msg, dict):
                return jsonify({'error': 'Each message must be an object'}), 400
            
            if 'role' not in msg or 'content' not in msg:
                return jsonify({'error': 'Each message must have role and content'}), 400
            
            if msg['role'] not in ['user', 'assistant', 'system']:
                return jsonify({'error': 'Invalid message role'}), 400
            
            content = msg['content']
            if not isinstance(content, str):
                return jsonify({'error': 'Message content must be string'}), 400
            
            if len(content) > Config.MAX_MESSAGE_LENGTH:
                return jsonify({
                    'error': f'Message too long. Max: {Config.MAX_MESSAGE_LENGTH} characters'
                }), 413
        
        # Limit total messages
        if len(messages) > Config.MAX_CHAT_HISTORY:
            return jsonify({
                'error': f'Too many messages. Max: {Config.MAX_CHAT_HISTORY}'
            }), 413
        
        return f(*args, **kwargs)
    
    return decorated_function

def validate_tts_request(f):
    """Validate text-to-speech request."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        data = request.json
        
        if 'text' not in data:
            return jsonify({'error': 'Text field required'}), 400
        
        text = data['text']
        if not isinstance(text, str):
            return jsonify({'error': 'Text must be a string'}), 400
        
        if not text.strip():
            return jsonify({'error': 'Text cannot be empty'}), 400
        
        if len(text) > 1000:  # Limit TTS text length for performance
            return jsonify({'error': 'Text too long for TTS (max 1000 characters)'}), 413
        
        return f(*args, **kwargs)
    
    return decorated_function