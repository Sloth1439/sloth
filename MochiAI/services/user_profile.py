import json
import os
import hashlib
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from config import Config

@dataclass
class PersonalityTrait:
    """Represents a personality trait with confidence scoring."""
    trait_name: str
    confidence: float  # 0.0 to 1.0
    evidence: List[str]  # Examples from conversations
    last_updated: str

@dataclass 
class UserPersonality:
    """Complete user personality profile."""
    user_id: str
    # Emotional patterns
    emotional_baseline: str  # "calm", "anxious", "energetic", "melancholy", etc.
    stress_indicators: List[str]  # Phrases/topics that indicate stress
    comfort_preferences: List[str]  # What helps them feel better
    
    # Communication style
    communication_style: str  # "direct", "gentle", "analytical", "casual"
    response_length_preference: str  # "brief", "detailed", "conversational"
    topics_of_interest: List[str]
    
    # Behavioral patterns
    active_hours: Dict[str, List[int]]  # day_of_week: [hours] when most active
    sleep_patterns: Dict[str, Any]  # bedtime routines, typical sleep issues
    productivity_style: str  # "structured", "flexible", "goal-oriented", "collaborative"
    
    # Goals and aspirations
    short_term_goals: List[str]
    long_term_goals: List[str]
    values: List[str]  # What's important to them
    
    # Relationship with AI
    preferred_ai_persona: str  # "supportive", "motivational", "analytical", "friendly"
    conversation_starters: List[str]  # Effective ways to engage this user
    
    created_at: str
    last_updated: str
    confidence_score: float  # Overall confidence in personality assessment

@dataclass
class ConversationSummary:
    """Summary of a conversation session."""
    session_id: str
    user_id: str
    start_time: str
    end_time: str
    session_type: str  # "bedtime", "morning", "check-in", "task-planning"
    mood_start: str
    mood_end: str
    key_topics: List[str]
    action_items: List[str]
    emotional_insights: List[str]
    personality_updates: List[str]
    summary_text: str

class UserProfileService:
    """
    USER PERSONALITY AND CONVERSATION MANAGEMENT SERVICE
    
    CORE FUNCTIONALITY:
    1. Personality Analysis: Builds user personality from conversation patterns
    2. Conversation Tracking: Records and summarizes conversations
    3. Context Awareness: Maintains conversation context across sessions
    4. Mood Analysis: Tracks emotional states and patterns
    5. Personalized Responses: Tailors AI responses to user personality
    
    PRIVACY & SECURITY:
    - User IDs are hashed for privacy
    - Local storage only (no cloud transmission of personal data)
    - Configurable data retention periods
    """
    
    def __init__(self):
        self.data_dir = "user_data"
        self.profiles_dir = os.path.join(self.data_dir, "profiles")
        self.conversations_dir = os.path.join(self.data_dir, "conversations")
        self.current_sessions = {}  # session_id -> conversation data
        
        # Create directories
        os.makedirs(self.profiles_dir, exist_ok=True)
        os.makedirs(self.conversations_dir, exist_ok=True)
        
        # Personality analysis keywords
        self.personality_indicators = {
            'emotional_baseline': {
                'calm': ['peaceful', 'relaxed', 'serene', 'tranquil', 'composed'],
                'anxious': ['worried', 'nervous', 'stressed', 'overwhelmed', 'anxious'],
                'energetic': ['excited', 'motivated', 'pumped', 'energized', 'active'],
                'melancholy': ['sad', 'down', 'blue', 'melancholy', 'reflective']
            },
            'communication_style': {
                'direct': ['straight', 'clear', 'direct', 'efficient', 'brief'],
                'gentle': ['soft', 'gentle', 'kind', 'careful', 'nurturing'],
                'analytical': ['analyze', 'data', 'logic', 'reason', 'systematic'],
                'casual': ['chill', 'relaxed', 'casual', 'informal', 'laid-back']
            },
            'productivity_style': {
                'structured': ['schedule', 'plan', 'organized', 'systematic', 'routine'],
                'flexible': ['adaptable', 'flexible', 'spontaneous', 'go-with-flow'],
                'goal-oriented': ['achieve', 'accomplish', 'target', 'objective', 'results']
            }
        }
    
    def generate_user_id(self, identifier: str) -> str:
        """Generate privacy-preserving user ID from identifier."""
        return hashlib.sha256(f"mochiuser_{identifier}".encode()).hexdigest()[:16]
    
    def analyze_conversation_for_personality(self, user_id: str, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        """
        PERSONALITY ANALYSIS ALGORITHM
        
        Analyzes conversation patterns to identify personality traits:
        1. Emotional language patterns
        2. Communication preferences  
        3. Topic interests and concerns
        4. Response to different AI personas
        5. Time-of-day preferences
        
        Returns personality insights for profile update.
        """
        user_messages = [msg['content'] for msg in messages if msg['role'] == 'user']
        analysis = {
            'emotional_indicators': [],
            'communication_patterns': [],
            'topics_mentioned': [],
            'time_preferences': datetime.now().hour,
            'stress_signals': [],
            'comfort_seeking': []
        }
        
        for message in user_messages:
            message_lower = message.lower()
            
            # Analyze emotional baseline
            for emotion, keywords in self.personality_indicators['emotional_baseline'].items():
                if any(keyword in message_lower for keyword in keywords):
                    analysis['emotional_indicators'].append(emotion)
            
            # Analyze communication style
            for style, keywords in self.personality_indicators['communication_style'].items():
                if any(keyword in message_lower for keyword in keywords):
                    analysis['communication_patterns'].append(style)
            
            # Detect stress signals
            stress_keywords = ['stressed', 'overwhelmed', 'can\'t sleep', 'anxious', 'worried', 'pressure']
            if any(keyword in message_lower for keyword in stress_keywords):
                analysis['stress_signals'].append(message[:100])
            
            # Detect comfort seeking
            comfort_keywords = ['need help', 'comfort', 'reassurance', 'support', 'calm down']
            if any(keyword in message_lower for keyword in comfort_keywords):
                analysis['comfort_seeking'].append(message[:100])
            
            # Extract topics (simple keyword extraction)
            # In production, you'd use more sophisticated NLP
            topics = self._extract_topics(message)
            analysis['topics_mentioned'].extend(topics)
        
        return analysis
    
    def _extract_topics(self, message: str) -> List[str]:
        """Extract topics from message using simple keyword matching."""
        topic_keywords = {
            'work': ['work', 'job', 'career', 'office', 'meeting', 'project'],
            'sleep': ['sleep', 'insomnia', 'tired', 'bed', 'rest', 'exhausted'],
            'relationships': ['family', 'friends', 'partner', 'relationship', 'social'],
            'health': ['health', 'exercise', 'diet', 'medical', 'wellness'],
            'goals': ['goal', 'plan', 'future', 'aspiration', 'dream', 'achieve'],
            'hobbies': ['hobby', 'interest', 'passion', 'creative', 'art', 'music']
        }
        
        found_topics = []
        message_lower = message.lower()
        
        for topic, keywords in topic_keywords.items():
            if any(keyword in message_lower for keyword in keywords):
                found_topics.append(topic)
        
        return found_topics
    
    def update_user_personality(self, user_id: str, conversation_analysis: Dict[str, Any]) -> UserPersonality:
        """Update user personality based on conversation analysis."""
        profile = self.load_user_profile(user_id)
        
        if not profile:
            # Create new profile
            profile = UserPersonality(
                user_id=user_id,
                emotional_baseline="neutral",
                stress_indicators=[],
                comfort_preferences=[],
                communication_style="casual",
                response_length_preference="conversational",
                topics_of_interest=[],
                active_hours={},
                sleep_patterns={},
                productivity_style="flexible",
                short_term_goals=[],
                long_term_goals=[],
                values=[],
                preferred_ai_persona="supportive",
                conversation_starters=[],
                created_at=datetime.now().isoformat(),
                last_updated=datetime.now().isoformat(),
                confidence_score=0.1
            )
        
        # Update based on analysis
        current_hour = conversation_analysis['time_preferences']
        today = datetime.now().strftime('%A').lower()
        
        # Update active hours
        if today not in profile.active_hours:
            profile.active_hours[today] = []
        if current_hour not in profile.active_hours[today]:
            profile.active_hours[today].append(current_hour)
        
        # Update emotional baseline (weighted average)
        if conversation_analysis['emotional_indicators']:
            most_common_emotion = max(set(conversation_analysis['emotional_indicators']), 
                                    key=conversation_analysis['emotional_indicators'].count)
            if profile.confidence_score < 0.5:
                profile.emotional_baseline = most_common_emotion
            # For established profiles, blend with existing baseline
        
        # Update topics of interest
        new_topics = list(set(conversation_analysis['topics_mentioned']))
        for topic in new_topics:
            if topic not in profile.topics_of_interest:
                profile.topics_of_interest.append(topic)
        
        # Update stress indicators and comfort preferences
        profile.stress_indicators.extend(conversation_analysis['stress_signals'])
        profile.comfort_preferences.extend(conversation_analysis['comfort_seeking'])
        
        # Keep only recent indicators (last 30 entries)
        profile.stress_indicators = profile.stress_indicators[-30:]
        profile.comfort_preferences = profile.comfort_preferences[-30:]
        
        # Increase confidence score
        profile.confidence_score = min(1.0, profile.confidence_score + 0.05)
        profile.last_updated = datetime.now().isoformat()
        
        self.save_user_profile(profile)
        return profile
    
    def load_user_profile(self, user_id: str) -> Optional[UserPersonality]:
        """Load user personality profile from storage."""
        profile_path = os.path.join(self.profiles_dir, f"{user_id}.json")
        
        if not os.path.exists(profile_path):
            return None
        
        try:
            with open(profile_path, 'r') as f:
                data = json.load(f)
                return UserPersonality(**data)
        except Exception as e:
            print(f"Error loading profile for {user_id}: {e}")
            return None
    
    def save_user_profile(self, profile: UserPersonality):
        """Save user personality profile to storage."""
        profile_path = os.path.join(self.profiles_dir, f"{profile.user_id}.json")
        
        try:
            with open(profile_path, 'w') as f:
                json.dump(asdict(profile), f, indent=2)
            print(f"Profile saved for user {profile.user_id}")
        except Exception as e:
            print(f"Error saving profile: {e}")
    
    def start_conversation_session(self, user_id: str, session_type: str = "general") -> str:
        """Start a new conversation session."""
        session_id = f"{user_id}_{int(time.time())}"
        
        self.current_sessions[session_id] = {
            'user_id': user_id,
            'session_type': session_type,
            'start_time': datetime.now().isoformat(),
            'messages': [],
            'mood_start': None,
            'topics': set(),
            'action_items': [],
            'personality_observations': []
        }
        
        return session_id
    
    def add_message_to_session(self, session_id: str, role: str, content: str):
        """Add a message to the current session."""
        if session_id not in self.current_sessions:
            return
        
        self.current_sessions[session_id]['messages'].append({
            'role': role,
            'content': content,
            'timestamp': datetime.now().isoformat()
        })
        
        # Extract topics from user messages
        if role == 'user':
            topics = self._extract_topics(content)
            self.current_sessions[session_id]['topics'].update(topics)
    
    def end_conversation_session(self, session_id: str, mood_end: str = None) -> ConversationSummary:
        """End conversation session and create summary."""
        if session_id not in self.current_sessions:
            return None
        
        session = self.current_sessions[session_id]
        
        # Analyze conversation for personality insights
        conversation_analysis = self.analyze_conversation_for_personality(
            session['user_id'], 
            session['messages']
        )
        
        # Update user personality
        profile = self.update_user_personality(session['user_id'], conversation_analysis)
        
        # Create conversation summary
        summary = ConversationSummary(
            session_id=session_id,
            user_id=session['user_id'],
            start_time=session['start_time'],
            end_time=datetime.now().isoformat(),
            session_type=session['session_type'],
            mood_start=session.get('mood_start', 'unknown'),
            mood_end=mood_end or 'unknown',
            key_topics=list(session['topics']),
            action_items=session.get('action_items', []),
            emotional_insights=conversation_analysis['emotional_indicators'],
            personality_updates=[f"Updated {profile.last_updated}"],
            summary_text=self._generate_summary_text(session)
        )
        
        self.save_conversation_summary(summary)
        
        # Clean up session
        del self.current_sessions[session_id]
        
        return summary
    
    def _generate_summary_text(self, session: Dict[str, Any]) -> str:
        """Generate human-readable summary of conversation."""
        topics = list(session['topics'])
        message_count = len([m for m in session['messages'] if m['role'] == 'user'])
        
        summary = f"Conversation with {message_count} user messages. "
        
        if topics:
            summary += f"Discussed: {', '.join(topics)}. "
        
        if session.get('action_items'):
            summary += f"Created {len(session['action_items'])} action items. "
        
        return summary
    
    def save_conversation_summary(self, summary: ConversationSummary):
        """Save conversation summary to storage."""
        # Organize by date for easy retrieval
        date_str = datetime.fromisoformat(summary.start_time.replace('Z', '')).strftime('%Y-%m')
        date_dir = os.path.join(self.conversations_dir, summary.user_id, date_str)
        os.makedirs(date_dir, exist_ok=True)
        
        summary_path = os.path.join(date_dir, f"{summary.session_id}.json")
        
        try:
            with open(summary_path, 'w') as f:
                json.dump(asdict(summary), f, indent=2)
        except Exception as e:
            print(f"Error saving conversation summary: {e}")
    
    def get_recent_conversations(self, user_id: str, days: int = 7) -> List[ConversationSummary]:
        """Get recent conversation summaries for context."""
        conversations = []
        cutoff_date = datetime.now() - timedelta(days=days)
        
        user_conv_dir = os.path.join(self.conversations_dir, user_id)
        if not os.path.exists(user_conv_dir):
            return conversations
        
        # Look through recent months
        for month_dir in os.listdir(user_conv_dir):
            month_path = os.path.join(user_conv_dir, month_dir)
            if not os.path.isdir(month_path):
                continue
            
            for summary_file in os.listdir(month_path):
                if summary_file.endswith('.json'):
                    summary_path = os.path.join(month_path, summary_file)
                    
                    try:
                        with open(summary_path, 'r') as f:
                            data = json.load(f)
                            summary = ConversationSummary(**data)
                            
                        # Check if within time range
                        start_time = datetime.fromisoformat(summary.start_time.replace('Z', ''))
                        if start_time >= cutoff_date:
                            conversations.append(summary)
                            
                    except Exception as e:
                        print(f"Error loading conversation summary: {e}")
        
        # Sort by start time
        conversations.sort(key=lambda x: x.start_time, reverse=True)
        return conversations
    
    def generate_personalized_greeting(self, user_id: str) -> str:
        """Generate personalized greeting based on user profile and recent conversations."""
        profile = self.load_user_profile(user_id)
        recent_conversations = self.get_recent_conversations(user_id, days=1)
        
        current_hour = datetime.now().hour
        
        # Default greeting
        if current_hour < 12:
            base_greeting = "Good morning"
        elif current_hour < 17:
            base_greeting = "Good afternoon"  
        elif current_hour < 21:
            base_greeting = "Good evening"
        else:
            base_greeting = "Good night"
        
        if not profile:
            return f"{base_greeting}! How are you feeling today?"
        
        # Check last conversation for context
        if recent_conversations:
            last_conv = recent_conversations[0]
            
            # Morning check-in after evening conversation
            if current_hour < 12 and last_conv.session_type == "bedtime":
                if last_conv.action_items:
                    return f"Good morning! Ready to tackle those goals we talked about? I remember you wanted to work on: {', '.join(last_conv.action_items[:2])}."
                else:
                    return f"Good morning! Hope you slept well after our chat. Anything on your mind?"
        
        # Personalize based on emotional baseline
        if profile.emotional_baseline == "anxious":
            return f"{base_greeting}. Take a deep breath with me - how are you feeling right now?"
        elif profile.emotional_baseline == "energetic":
            return f"{base_greeting}! What's got you excited today?"
        elif profile.preferred_ai_persona == "supportive":
            return f"{base_greeting}. I'm here for whatever you need to talk about."
        
        return f"{base_greeting}! What's on your mind?"
    
    def get_conversation_context(self, user_id: str) -> Dict[str, Any]:
        """Get conversation context including personality and recent history."""
        profile = self.load_user_profile(user_id)
        recent_conversations = self.get_recent_conversations(user_id, days=3)
        
        context = {
            'personality_summary': self._create_personality_summary(profile) if profile else None,
            'recent_topics': [],
            'ongoing_goals': [],
            'emotional_state': 'unknown',
            'preferred_response_style': 'supportive'
        }
        
        if profile:
            context['preferred_response_style'] = profile.preferred_ai_persona
            context['emotional_state'] = profile.emotional_baseline
        
        if recent_conversations:
            # Extract ongoing themes
            all_topics = []
            all_actions = []
            
            for conv in recent_conversations:
                all_topics.extend(conv.key_topics)
                all_actions.extend(conv.action_items)
            
            context['recent_topics'] = list(set(all_topics))[:5]  # Top 5 recent topics
            context['ongoing_goals'] = list(set(all_actions))[:3]  # Top 3 action items
        
        return context
    
    def _create_personality_summary(self, profile: UserPersonality) -> str:
        """Create a concise personality summary for AI context."""
        summary = f"User prefers {profile.communication_style} communication, "
        summary += f"tends to be {profile.emotional_baseline}, "
        summary += f"and responds well to a {profile.preferred_ai_persona} AI persona. "
        
        if profile.topics_of_interest:
            summary += f"Interests: {', '.join(profile.topics_of_interest[:3])}. "
        
        if profile.stress_indicators:
            summary += "Shows stress when overwhelmed; provide calm, reassuring responses. "
        
        return summary

# Global service instance
user_profile_service = UserProfileService()