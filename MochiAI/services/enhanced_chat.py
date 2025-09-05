import requests
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any, Optional
from config import Config
from .cache import cache_service
from .user_profile_service import user_profile_service

class EnhancedChatService:
    """
    PERSONALITY-AWARE CHAT SERVICE
    
    ENHANCEMENTS OVER BASIC CHAT:
    1. User Personality Integration: Tailors responses based on user personality
    2. Conversation Context: Maintains context across sessions
    3. Mood Detection: Adapts tone based on user emotional state
    4. Session Management: Tracks conversation sessions for learning
    5. Personalized Prompts: Creates user-specific system prompts
    
    COMPANIONAI FEATURES:
    - Bedtime conversation optimization
    - Morning briefing generation  
    - Goal tracking and reminders
    - Emotional support patterns
    """
    
    def __init__(self):
        self.executor = ThreadPoolExecutor(
            max_workers=5,
            thread_name_prefix="enhanced-claude-"
        )
        self.headers = {
            'x-api-key': Config.CLAUDE_API_KEY,
            'Content-Type': 'application/json',
            'anthropic-version': Config.CLAUDE_API_VERSION
        }
        
        # Persona templates for different user needs
        self.persona_templates = {
            'supportive': """You are Mochi, a warm and supportive AI companion. Your role is to:
- Listen with empathy and provide emotional support
- Offer gentle guidance without being pushy
- Help users process their thoughts and feelings
- Maintain a calm, reassuring presence
- Use warm, conversational language""",
            
            'motivational': """You are Mochi, an encouraging and motivational AI companion. Your role is to:
- Inspire and energize users toward their goals
- Celebrate their achievements, big and small
- Help them see challenges as opportunities
- Provide actionable advice and next steps
- Use enthusiastic but not overwhelming language""",
            
            'analytical': """You are Mochi, a thoughtful and analytical AI companion. Your role is to:
- Help users break down complex problems
- Provide structured thinking frameworks
- Offer objective perspectives on situations
- Ask clarifying questions to understand better
- Use clear, logical language""",
            
            'bedtime': """You are Mochi, a calming nighttime AI companion. Your role is to:
- Help users wind down and relax before sleep
- Listen to their worries without judgment
- Offer gentle reassurance and perspective
- Help them organize thoughts for tomorrow
- Use soft, soothing language and keep responses concise
- Guide them toward peaceful, restful thoughts""",
            
            'morning': """You are Mochi, an uplifting morning AI companion. Your role is to:
- Help users start their day with positive energy
- Review goals and priorities from previous conversations
- Provide gentle motivation for the day ahead
- Help organize thoughts and plans
- Use encouraging, energizing language while being mindful of morning grogginess"""
        }
    
    def get_personalized_system_prompt(self, user_id: str, session_type: str = "general") -> str:
        """
        Generate personalized system prompt based on user personality and context.
        """
        profile = user_profile_service.load_user_profile(user_id)
        context = user_profile_service.get_conversation_context(user_id)
        
        # Select base persona
        if session_type == "bedtime":
            base_persona = self.persona_templates['bedtime']
        elif session_type == "morning":
            base_persona = self.persona_templates['morning']  
        elif profile and profile.preferred_ai_persona in self.persona_templates:
            base_persona = self.persona_templates[profile.preferred_ai_persona]
        else:
            base_persona = self.persona_templates['supportive']
        
        # Add personality context
        personality_context = ""
        if profile:
            personality_context = f"""
USER PERSONALITY CONTEXT:
- Communication style: {profile.communication_style}
- Emotional baseline: {profile.emotional_baseline}
- Response length preference: {profile.response_length_preference}
- Topics of interest: {', '.join(profile.topics_of_interest[:5]) if profile.topics_of_interest else 'Not yet determined'}
- Confidence in profile: {profile.confidence_score:.1%}
"""
            
            # Add stress indicators
            if profile.stress_indicators:
                personality_context += f"""
- Recent stress indicators: User has mentioned being overwhelmed or stressed
- Comfort preferences: Provide extra reassurance and gentle guidance
"""
        
        # Add conversation context
        conversation_context = ""
        if context['recent_topics']:
            conversation_context = f"""
RECENT CONVERSATION CONTEXT:
- Recent topics discussed: {', '.join(context['recent_topics'])}
- Ongoing goals: {', '.join(context['ongoing_goals']) if context['ongoing_goals'] else 'None currently'}
- Current emotional state: {context['emotional_state']}
"""
        
        # Combine all context
        full_prompt = f"""{base_persona}

{personality_context}
{conversation_context}

RESPONSE GUIDELINES:
- Keep responses appropriate for voice interaction (conversational, not overly formal)
- If this is a bedtime conversation, prioritize calming and reassuring tones
- If this is a morning conversation, gently energize and help organize the day
- Remember previous conversations and reference them naturally when relevant
- Always prioritize the user's emotional wellbeing
- For companion AI interaction, be warm but respect boundaries

Remember: You are Mochi, a companion AI focused on emotional support and personal growth."""
        
        return full_prompt
    
    def detect_session_type(self, user_message: str, current_hour: int) -> str:
        """
        Detect the type of conversation session based on message content and time.
        """
        message_lower = user_message.lower()
        
        # Bedtime indicators
        bedtime_keywords = [
            "can't sleep", "insomnia", "tired", "exhausted", "bedtime", 
            "wind down", "relax", "worried", "anxious about tomorrow",
            "lot on my mind", "thinking too much", "overthinking"
        ]
        
        # Morning indicators  
        morning_keywords = [
            "good morning", "start the day", "today's plan", "ready to start",
            "morning routine", "what's on the agenda", "priorities today"
        ]
        
        # Task planning indicators
        planning_keywords = [
            "got a lot done", "take notes", "plan for tomorrow", "organize thoughts",
            "review", "goals", "productivity", "schedule", "to-do"
        ]
        
        # Check keywords
        if any(keyword in message_lower for keyword in bedtime_keywords):
            return "bedtime"
        elif any(keyword in message_lower for keyword in morning_keywords):
            return "morning"
        elif any(keyword in message_lower for keyword in planning_keywords):
            return "planning"
        
        # Time-based detection
        if current_hour >= 21 or current_hour <= 2:  # 9 PM to 2 AM
            return "bedtime"
        elif current_hour >= 6 and current_hour <= 10:  # 6 AM to 10 AM
            return "morning"
        
        return "general"
    
    def detect_user_mood(self, user_message: str) -> Dict[str, Any]:
        """
        Analyze user message for mood and emotional state.
        """
        message_lower = user_message.lower()
        
        mood_indicators = {
            'anxious': ['worried', 'stressed', 'anxious', 'nervous', 'overwhelmed', 'can\'t stop thinking'],
            'sad': ['sad', 'down', 'depressed', 'low', 'unhappy', 'blue'],
            'excited': ['excited', 'thrilled', 'amazing', 'fantastic', 'great day'],
            'tired': ['tired', 'exhausted', 'drained', 'worn out', 'sleepy'],
            'frustrated': ['frustrated', 'annoyed', 'irritated', 'angry', 'mad'],
            'content': ['good', 'fine', 'okay', 'content', 'satisfied'],
            'reflective': ['thinking', 'reflecting', 'considering', 'wondering', 'pondering']
        }
        
        detected_moods = []
        for mood, keywords in mood_indicators.items():
            if any(keyword in message_lower for keyword in keywords):
                detected_moods.append(mood)
        
        # Determine primary mood
        primary_mood = detected_moods[0] if detected_moods else 'neutral'
        
        # Determine urgency (does user need immediate support?)
        urgent_keywords = ['crisis', 'emergency', 'desperate', 'can\'t cope', 'giving up']
        needs_support = any(keyword in message_lower for keyword in urgent_keywords)
        
        return {
            'primary_mood': primary_mood,
            'all_moods': detected_moods,
            'needs_support': needs_support,
            'confidence': 0.8 if detected_moods else 0.3
        }
    
    def get_enhanced_response(self, user_id: str, user_message: str, current_hour: int = None) -> Dict[str, Any]:
        """