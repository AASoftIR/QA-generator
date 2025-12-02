from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import json
import uuid

db = SQLAlchemy()

class Exam(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4())[:8]) # Short ID
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    questions = db.Column(db.Text, nullable=True) # Stored as JSON string, nullable for async
    status = db.Column(db.String(20), default='pending') # pending, ready, failed
    user_email = db.Column(db.String(120), nullable=True)
    
    def set_questions(self, questions_list):
        self.questions = json.dumps(questions_list)
        self.status = 'ready'
        
    def get_questions(self):
        if not self.questions:
            return []
        return json.loads(self.questions)
