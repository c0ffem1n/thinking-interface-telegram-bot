import sqlite3
from datetime import datetime

class DatabaseHandler:
    def __init__(self, db_path='analytics.db'):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    task_id TEXT,
                    reason TEXT,
                    timestamp DATETIME
                )
            ''')
            conn.commit()

    def save_feedback(self, user_id, task_id, reason):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO feedback (user_id, task_id, reason, timestamp)
                VALUES (?, ?, ?, ?)
            ''', (user_id, task_id, reason, datetime.now().isoformat()))
            conn.commit()

    def get_analytics(self, user_id):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT reason, COUNT(*) as count 
                FROM feedback 
                WHERE user_id = ? 
                GROUP BY reason
            ''', (user_id,))
            return cursor.fetchall()


