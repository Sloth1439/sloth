import sqlite3
import json
import os
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import asdict
from contextlib import contextmanager
from config import Config

class DatabaseService:
    """
    SQLITE DATABASE SERVICE FOR MOCHIAI
    
    FEATURES:
    1. User Profile Management: Stores personality data in relational format
    2. Conversation Tracking: Efficient conversation history storage
    3. Session Management: Active conversation sessions
    4. Analytics: User engagement patterns and insights
    5. Migration Support: Schema versioning for updates
    
    PERFORMANCE OPTIMIZATIONS:
    - Connection pooling with threading support
    - Prepared statements for common queries
    - Indexed columns for fast lookups
    - Batch operations for bulk inserts
    - Automatic cleanup of old data
    """
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or Config.DATABASE_PATH
        self.thread_local = threading.local()
        self.schema_version = 1
        
        # Ensure directory exists
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        # Initialize database
        self._initialize_database()
        
        print(f"✓ SQLite database initialized at: {self.db_path}")
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get thread-local database connection with optimizations."""
        if not hasattr(self.thread_local, 'connection'):
            conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                timeout=30.0
            )
            
            # Enable WAL mode for better concurrency
            conn.execute("PRAGMA journal_mode=WAL")
            
            # Optimize performance
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA cache_size=10000")
            conn.execute("PRAGMA temp_store=MEMORY")
            
            # Enable foreign keys
            conn.execute("PRAGMA foreign_keys=ON")
            
            # Set row factory for dict-like access
            conn.row_factory = sqlite3.Row
            
            self.thread_local.connection = conn
        
        return self.thread_local.connection
    
    @contextmanager
    def get_cursor(self):
        """Context manager for database operations with automatic commit/rollback."""
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            yield cursor
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            cursor.close()
    
    def _initialize_database(self):
        """Initialize database schema."""
        with self.get_cursor() as cursor:
            # Create schema version table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Check current schema version
            cursor.execute("SELECT MAX(version) FROM schema_version")
            current_version = cursor.fetchone()[0] or 0
            
            if current_version < self.schema_version:
                self._create_tables(cursor)
                cursor.execute(
                    "INSERT INTO schema_version (version) VALUES (?)",
                    (self.schema_version,)
                )
                print(f"✓ Database schema updated to version {self.schema_version}")
    
    def _create_tables(self, cursor: sqlite3.Cursor):
        """Create all database tables."""
        
        # Users table - stores basic user information
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                username TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_active DATETIME DEFAULT CURRENT_TIMESTAMP,
                total_conversations INTEGER DEFAULT 0,
                total_messages INTEGER DEFAULT 0,
                settings JSON DEFAULT '{}',
                UNIQUE(username)
            )
        """)
        
        # User profiles table - personality and preferences
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id TEXT PRIMARY KEY,
                emotional_baseline TEXT DEFAULT 'neutral',
                communication_style TEXT DEFAULT 'casual',
                response_length_preference TEXT DEFAULT 'conversational',
                preferred_ai_persona TEXT DEFAULT 'supportive',
                topics_of_interest JSON DEFAULT '[]',
                stress_indicators JSON DEFAULT '[]',
                comfort_preferences JSON DEFAULT '[]',
                active_hours JSON DEFAULT '{}',
                sleep_patterns JSON DEFAULT '{}',
                productivity_style TEXT DEFAULT 'flexible',
                short_term_goals JSON DEFAULT '[]',
                long_term_goals JSON DEFAULT '[]',
                user_values JSON DEFAULT '[]',
                conversation_starters JSON DEFAULT '[]',
                confidence_score REAL DEFAULT 0.0,
                last_updated DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            )
        """)
        
        # Conversation sessions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversation_sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                session_type TEXT DEFAULT 'general',
                start_time DATETIME DEFAULT CURRENT_TIMESTAMP,
                end_time DATETIME,
                mood_start TEXT,
                mood_end TEXT,
                message_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active',
                summary TEXT,
                key_topics JSON DEFAULT '[]',
                action_items JSON DEFAULT '[]',
                emotional_insights JSON DEFAULT '[]',
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            )
        """)
        
        # Messages table - individual conversation messages
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                word_count INTEGER,
                sentiment_score REAL,
                topics JSON DEFAULT '[]',
                processed BOOLEAN DEFAULT FALSE,
                FOREIGN KEY (session_id) REFERENCES conversation_sessions (session_id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            )
        """)
        
        # Personality insights table - tracks personality learning over time
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS personality_insights (
                insight_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                insight_type TEXT NOT NULL,
                insight_value TEXT NOT NULL,
                confidence_score REAL NOT NULL,
                evidence TEXT,
                discovered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_confirmed DATETIME DEFAULT CURRENT_TIMESTAMP,
                confirmation_count INTEGER DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            )
        """)
        
        # User analytics table - usage patterns and engagement
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_analytics (
                analytics_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                date DATE NOT NULL,
                session_count INTEGER DEFAULT 0,
                message_count INTEGER DEFAULT 0,
                total_duration_minutes INTEGER DEFAULT 0,
                primary_session_type TEXT,
                mood_trends JSON DEFAULT '[]',
                topics_discussed JSON DEFAULT '[]',
                engagement_score REAL,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
                UNIQUE(user_id, date)
            )
        """)
        
        # Create indexes for performance
        self._create_indexes(cursor)
    
    def _create_indexes(self, cursor: sqlite3.Cursor):
        """Create database indexes for optimal performance."""
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_users_last_active ON users(last_active)",
            "CREATE INDEX IF NOT EXISTS idx_sessions_user_start ON conversation_sessions(user_id, start_time)",
            "CREATE INDEX IF NOT EXISTS idx_sessions_type ON conversation_sessions(session_type)",
            "CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_messages_user ON messages(user_id, timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_insights_user ON personality_insights(user_id, insight_type)",
            "CREATE INDEX IF NOT EXISTS idx_analytics_user_date ON user_analytics(user_id, date)"
        ]
        
        for index_sql in indexes:
            cursor.execute(index_sql)
    
    # =============================================================================
    # USER MANAGEMENT METHODS
    # =============================================================================
    
    def create_or_update_user(self, user_id: str, username: str = None) -> Dict[str, Any]:
        """Create new user or update existing user information."""
        with self.get_cursor() as cursor:
            # Check if user exists
            cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            existing_user = cursor.fetchone()
            
            if existing_user:
                # Update last active time
                cursor.execute("""
                    UPDATE users 
                    SET last_active = CURRENT_TIMESTAMP,
                        username = COALESCE(?, username)
                    WHERE user_id = ?
                """, (username, user_id))
                
                return dict(existing_user)
            else:
                # Create new user
                cursor.execute("""
                    INSERT INTO users (user_id, username)
                    VALUES (?, ?)
                """, (user_id, username))
                
                # Create default profile
                cursor.execute("""
                    INSERT INTO user_profiles (user_id)
                    VALUES (?)
                """, (user_id,))
                
                # Return new user data
                cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
                return dict(cursor.fetchone())
    
    def get_user_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get complete user profile including personality data."""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT u.*, p.*
                FROM users u
                LEFT JOIN user_profiles p ON u.user_id = p.user_id
                WHERE u.user_id = ?
            """, (user_id,))
            
            row = cursor.fetchone()
            if not row:
                return None
            
            profile = dict(row)
            
            # Parse JSON fields
            json_fields = [
                'topics_of_interest', 'stress_indicators', 'comfort_preferences',
                'active_hours', 'sleep_patterns', 'short_term_goals', 
                'long_term_goals', 'user_values', 'conversation_starters'
            ]
            
            for field in json_fields:
                if profile.get(field):
                    try:
                        profile[field] = json.loads(profile[field])
                    except json.JSONDecodeError:
                        profile[field] = []
            
            return profile
    
    def update_user_profile(self, user_id: str, profile_data: Dict[str, Any]):
        """Update user personality profile."""
        with self.get_cursor() as cursor:
            # Prepare JSON fields
            json_fields = [
                'topics_of_interest', 'stress_indicators', 'comfort_preferences',
                'active_hours', 'sleep_patterns', 'short_term_goals',
                'long_term_goals', 'user_values', 'conversation_starters'
            ]
            
            # Convert lists/dicts to JSON strings
            for field in json_fields:
                if field in profile_data and isinstance(profile_data[field], (list, dict)):
                    profile_data[field] = json.dumps(profile_data[field])
            
            # Build update query dynamically
            update_fields = []
            values = []
            
            allowed_fields = [
                'emotional_baseline', 'communication_style', 'response_length_preference',
                'preferred_ai_persona', 'productivity_style', 'confidence_score'
            ] + json_fields
            
            for field, value in profile_data.items():
                if field in allowed_fields:
                    update_fields.append(f"{field} = ?")
                    values.append(value)
            
            if update_fields:
                update_fields.append("last_updated = CURRENT_TIMESTAMP")
                values.append(user_id)
                
                query = f"""
                    UPDATE user_profiles 
                    SET {', '.join(update_fields)}
                    WHERE user_id = ?
                """
                
                cursor.execute(query, values)
    
    # =============================================================================
    # CONVERSATION SESSION METHODS
    # =============================================================================
    
    def start_conversation_session(self, user_id: str, session_type: str = "general") -> str:
        """Start a new conversation session."""
        session_id = f"{user_id}_{int(datetime.now().timestamp())}"
        
        with self.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO conversation_sessions 
                (session_id, user_id, session_type)
                VALUES (?, ?, ?)
            """, (session_id, user_id, session_type))
            
            # Update user's last active time
            cursor.execute("""
                UPDATE users 
                SET last_active = CURRENT_TIMESTAMP,
                    total_conversations = total_conversations + 1
                WHERE user_id = ?
            """, (user_id,))
        
        return session_id
    
    def add_message_to_session(self, session_id: str, user_id: str, role: str, content: str) -> int:
        """Add a message to a conversation session."""
        word_count = len(content.split())
        
        with self.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO messages (session_id, user_id, role, content, word_count)
                VALUES (?, ?, ?, ?, ?)
            """, (session_id, user_id, role, content, word_count))
            
            message_id = cursor.lastrowid
            
            # Update session message count
            cursor.execute("""
                UPDATE conversation_sessions 
                SET message_count = message_count + 1
                WHERE session_id = ?
            """, (session_id,))
            
            # Update user total messages
            cursor.execute("""
                UPDATE users 
                SET total_messages = total_messages + 1,
                    last_active = CURRENT_TIMESTAMP
                WHERE user_id = ?
            """, (user_id,))
            
            return message_id
    
    def end_conversation_session(self, session_id: str, mood_end: str = None, 
                                summary: str = None, key_topics: List[str] = None,
                                action_items: List[str] = None) -> Dict[str, Any]:
        """End a conversation session with summary data."""
        with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE conversation_sessions 
                SET end_time = CURRENT_TIMESTAMP,
                    mood_end = ?,
                    summary = ?,
                    key_topics = ?,
                    action_items = ?,
                    status = 'completed'
                WHERE session_id = ?
            """, (
                mood_end,
                summary,
                json.dumps(key_topics or []),
                json.dumps(action_items or []),
                session_id
            ))
            
            # Return session summary
            cursor.execute("""
                SELECT * FROM conversation_sessions 
                WHERE session_id = ?
            """, (session_id,))
            
            session = cursor.fetchone()
            if session:
                session_dict = dict(session)
                # Parse JSON fields
                for field in ['key_topics', 'action_items', 'emotional_insights']:
                    if session_dict.get(field):
                        try:
                            session_dict[field] = json.loads(session_dict[field])
                        except json.JSONDecodeError:
                            session_dict[field] = []
                
                return session_dict
            
            return {}
    
    def get_recent_conversations(self, user_id: str, days: int = 7, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent conversation sessions for a user."""
        cutoff_date = datetime.now() - timedelta(days=days)
        
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT * FROM conversation_sessions 
                WHERE user_id = ? AND start_time >= ?
                ORDER BY start_time DESC
                LIMIT ?
            """, (user_id, cutoff_date.isoformat(), limit))
            
            conversations = []
            for row in cursor.fetchall():
                conv = dict(row)
                # Parse JSON fields
                for field in ['key_topics', 'action_items', 'emotional_insights']:
                    if conv.get(field):
                        try:
                            conv[field] = json.loads(conv[field])
                        except json.JSONDecodeError:
                            conv[field] = []
                conversations.append(conv)
            
            return conversations
    
    def get_session_messages(self, session_id: str) -> List[Dict[str, Any]]:
        """Get all messages for a conversation session."""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT * FROM messages 
                WHERE session_id = ?
                ORDER BY timestamp ASC
            """, (session_id,))
            
            return [dict(row) for row in cursor.fetchall()]
    
    # =============================================================================
    # PERSONALITY ANALYTICS METHODS
    # =============================================================================
    
    def record_personality_insight(self, user_id: str, insight_type: str, 
                                 insight_value: str, confidence: float, evidence: str = None):
        """Record a personality insight discovery."""
        with self.get_cursor() as cursor:
            # Check if insight already exists
            cursor.execute("""
                SELECT insight_id, confirmation_count 
                FROM personality_insights 
                WHERE user_id = ? AND insight_type = ? AND insight_value = ?
            """, (user_id, insight_type, insight_value))
            
            existing = cursor.fetchone()
            
            if existing:
                # Update existing insight
                cursor.execute("""
                    UPDATE personality_insights 
                    SET confirmation_count = confirmation_count + 1,
                        last_confirmed = CURRENT_TIMESTAMP,
                        confidence_score = MAX(confidence_score, ?)
                    WHERE insight_id = ?
                """, (confidence, existing['insight_id']))
            else:
                # Create new insight
                cursor.execute("""
                    INSERT INTO personality_insights 
                    (user_id, insight_type, insight_value, confidence_score, evidence)
                    VALUES (?, ?, ?, ?, ?)
                """, (user_id, insight_type, insight_value, confidence, evidence))
    
    def get_user_insights(self, user_id: str, min_confidence: float = 0.3) -> List[Dict[str, Any]]:
        """Get personality insights for a user above confidence threshold."""
        with self.get_cursor() as cursor:
            cursor.execute("""
                SELECT * FROM personality_insights 
                WHERE user_id = ? AND confidence_score >= ?
                ORDER BY confirmation_count DESC, confidence_score DESC
            """, (user_id, min_confidence))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def update_daily_analytics(self, user_id: str, date: str = None):
        """Update daily analytics for a user."""
        if not date:
            date = datetime.now().date().isoformat()
        
        with self.get_cursor() as cursor:
            # Calculate daily stats
            cursor.execute("""
                SELECT 
                    COUNT(DISTINCT session_id) as session_count,
                    COUNT(*) as message_count,
                    AVG(CASE WHEN role = 'user' THEN word_count END) as avg_user_words
                FROM messages 
                WHERE user_id = ? AND DATE(timestamp) = ?
            """, (user_id, date))
            
            stats = cursor.fetchone()
            
            if stats and stats['session_count'] > 0:
                # Get primary session type for the day
                cursor.execute("""
                    SELECT session_type, COUNT(*) as count
                    FROM conversation_sessions 
                    WHERE user_id = ? AND DATE(start_time) = ?
                    GROUP BY session_type
                    ORDER BY count DESC
                    LIMIT 1
                """, (user_id, date))
                
                primary_type_row = cursor.fetchone()
                primary_session_type = primary_type_row['session_type'] if primary_type_row else 'general'
                
                # Upsert analytics record
                cursor.execute("""
                    INSERT OR REPLACE INTO user_analytics 
                    (user_id, date, session_count, message_count, primary_session_type, engagement_score)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    user_id, date, stats['session_count'], stats['message_count'],
                    primary_session_type, min(stats['session_count'] * 0.2, 1.0)
                ))
    
    # =============================================================================
    # DATA CLEANUP AND MAINTENANCE
    # =============================================================================
    
    def cleanup_old_data(self, retention_days: int = None):
        """Clean up old data based on retention policy."""
        if retention_days is None:
            retention_days = Config.USER_DATA_RETENTION_DAYS
        
        cutoff_date = datetime.now() - timedelta(days=retention_days)
        
        with self.get_cursor() as cursor:
            # Clean up old messages
            cursor.execute("""
                DELETE FROM messages 
                WHERE timestamp < ?
            """, (cutoff_date.isoformat(),))
            
            # Clean up completed sessions older than retention period
            cursor.execute("""
                DELETE FROM conversation_sessions 
                WHERE status = 'completed' AND end_time < ?
            """, (cutoff_date.isoformat(),))
            
            # Clean up old analytics (keep longer - 1 year)
            analytics_cutoff = datetime.now() - timedelta(days=365)
            cursor.execute("""
                DELETE FROM user_analytics 
                WHERE date < ?
            """, (analytics_cutoff.date().isoformat(),))
            
            print(f"✓ Cleaned up data older than {retention_days} days")
    
    def get_database_stats(self) -> Dict[str, Any]:
        """Get database statistics for monitoring."""
        with self.get_cursor() as cursor:
            stats = {}
            
            # Count records in each table
            tables = ['users', 'user_profiles', 'conversation_sessions', 'messages', 
                     'personality_insights', 'user_analytics']
            
            for table in tables:
                cursor.execute(f"SELECT COUNT(*) as count FROM {table}")
                stats[f"{table}_count"] = cursor.fetchone()['count']
            
            # Database size
            cursor.execute("PRAGMA page_count")
            page_count = cursor.fetchone()[0]
            cursor.execute("PRAGMA page_size")
            page_size = cursor.fetchone()[0]
            stats['database_size_mb'] = (page_count * page_size) / (1024 * 1024)
            
            # Active users (last 7 days)
            week_ago = (datetime.now() - timedelta(days=7)).isoformat()
            cursor.execute("""
                SELECT COUNT(*) as active_users 
                FROM users 
                WHERE last_active >= ?
            """, (week_ago,))
            stats['active_users_7d'] = cursor.fetchone()['active_users']
            
            return stats
    
    def vacuum_database(self):
        """Optimize database by reclaiming unused space."""
        conn = self._get_connection()
        conn.execute("VACUUM")
        conn.execute("ANALYZE")
        print("✓ Database optimized with VACUUM and ANALYZE")
    
    def close_connections(self):
        """Close all database connections."""
        if hasattr(self.thread_local, 'connection'):
            self.thread_local.connection.close()
            delattr(self.thread_local, 'connection')

# Global database service instance
database_service = DatabaseService() if Config.DATABASE_ENABLED else None