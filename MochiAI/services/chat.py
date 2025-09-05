import requests
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any, Optional
from config import Config
from .cache import cache_service

class ChatService:
    """Service for handling AI chat responses using Claude API."""
    
    def __init__(self):
        self.executor = ThreadPoolExecutor(
            max_workers=5,
            thread_name_prefix="claude-api-"
        )
        self.headers = {
            'x-api-key': Config.CLAUDE_API_KEY,
            'Content-Type': 'application/json',
            'anthropic-version': Config.CLAUDE_API_VERSION
        }
    
    def _make_api_request(self, payload: Dict[str, Any]) -> requests.Response:
        """Make API request to Claude in thread pool."""
        return requests.post(
            Config.CLAUDE_API_URL,
            headers=self.headers,
            json=payload,
            timeout=30
        )
    
    def get_response_sync(self, messages: List[Dict[str, str]]) -> str:
        """
        Get AI response from Claude API (synchronous version).
        
        Args:
            messages: List of message dictionaries with 'role' and 'content'
            
        Returns:
            AI response text
            
        Raises:
            Exception: If API request fails
        """
        # Extract user message for caching
        user_message = None
        for msg in messages:
            if msg.get('role') == 'user':
                user_message = msg.get('content', '')
                break
        
        # Prepare Claude API payload
        claude_messages = []
        system_message = None
        
        for msg in messages:
            if msg.get('role') == 'system':
                system_message = msg.get('content')
            elif msg.get('role') in ['user', 'assistant']:
                claude_messages.append({
                    'role': msg.get('role'),
                    'content': msg.get('content', '')
                })
        
        payload = {
            "model": Config.CLAUDE_MODEL,
            "max_tokens": Config.CLAUDE_MAX_TOKENS,
            "messages": claude_messages
        }
        
        if system_message:
            payload["system"] = system_message
        
        try:
            # Use thread pool for API request
            future = self.executor.submit(self._make_api_request, payload)
            response = future.result(timeout=35)
            
            if response.status_code == 200:
                claude_response = response.json()
                response_text = claude_response['content'][0]['text']
                return response_text
            else:
                error_msg = f"Claude API error {response.status_code}"
                if response.text:
                    try:
                        error_data = response.json()
                        if 'error' in error_data:
                            error_msg += f": {error_data['error'].get('message', 'Unknown error')}"
                    except:
                        pass
                
                print(f"{error_msg}: {response.text}")
                raise Exception("Chat service temporarily unavailable")
                
        except requests.exceptions.Timeout:
            raise Exception("Request timeout - please try again")
        except requests.exceptions.ConnectionError:
            raise Exception("Connection error - check network connection")
        except Exception as e:
            if "Chat service" in str(e):
                raise e
            raise Exception(f"Chat service error: {str(e)}")
    
    def create_voice_optimized_messages(self, user_message: str) -> List[Dict[str, str]]:
        """
        Create message list optimized for voice chat.
        
        Args:
            user_message: The user's message
            
        Returns:
            List of messages with system prompt for voice chat
        """
        return [
            {
                'role': 'system',
                'content': 'You are Claude, a helpful AI assistant. Keep responses concise for voice chat - aim for 1-3 sentences unless more detail is requested.'
            },
            {
                'role': 'user',
                'content': user_message
            }
        ]
    
    def get_service_info(self) -> Dict[str, Any]:
        """Get information about the chat service."""
        return {
            'model': Config.CLAUDE_MODEL,
            'max_tokens': Config.CLAUDE_MAX_TOKENS,
            'api_configured': bool(Config.CLAUDE_API_KEY),
            'api_url': Config.CLAUDE_API_URL
        }
    
    def shutdown(self):
        """Shutdown the chat service."""
        if self.executor:
            self.executor.shutdown(wait=False)

# Global chat service instance
chat_service = ChatService()