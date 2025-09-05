#!/usr/bin/env python3

import sys
import os
sys.path.append('.')

from services.database import database_service
from services.user_profile import user_profile_service

def test_database():
    print("🧪 Testing MochiAI Database Setup")
    print("=" * 50)
    
    # Test database connection
    try:
        stats = database_service.get_database_stats()
        print("✅ Database connection: SUCCESS")
        print(f"   Database size: {stats['database_size_mb']:.2f} MB")
        print(f"   Tables created: {len([k for k in stats.keys() if k.endswith('_count')])}")
    except Exception as e:
        print(f"❌ Database connection: FAILED - {e}")
        return False
    
    # Test user creation
    try:
        user_id = user_profile_service.generate_user_id("test_user")
        user_data = database_service.create_or_update_user(user_id, "test_user")
        print("✅ User creation: SUCCESS")
        print(f"   User ID: {user_id}")
    except Exception as e:
        print(f"❌ User creation: FAILED - {e}")
        return False
    
    # Test conversation session
    try:
        session_id = database_service.start_conversation_session(user_id, "test")
        message_id = database_service.add_message_to_session(
            session_id, user_id, "user", "Hello, this is a test message!"
        )
        database_service.end_conversation_session(
            session_id, 
            mood_end="happy",
            summary="Test conversation completed successfully"
        )
        print("✅ Conversation tracking: SUCCESS")
        print(f"   Session ID: {session_id}")
        print(f"   Message ID: {message_id}")
    except Exception as e:
        print(f"❌ Conversation tracking: FAILED - {e}")
        return False
    
    # Test personality insights
    try:
        database_service.record_personality_insight(
            user_id, "communication_style", "friendly", 0.8, "Uses casual language"
        )
        insights = database_service.get_user_insights(user_id)
        print("✅ Personality insights: SUCCESS")
        print(f"   Insights recorded: {len(insights)}")
    except Exception as e:
        print(f"❌ Personality insights: FAILED - {e}")
        return False
    
    print("\n🎉 All database tests passed!")
    print(f"\n📊 Final Database Stats:")
    final_stats = database_service.get_database_stats()
    for key, value in final_stats.items():
        print(f"   {key}: {value}")
    
    return True

if __name__ == "__main__":
    success = test_database()
    sys.exit(0 if success else 1)