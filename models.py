from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import json
import uuid

db = SQLAlchemy()

from werkzeug.security import generate_password_hash, check_password_hash

class Exam(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4())[:8]) # Short ID
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    questions = db.Column(db.Text, nullable=True) # Stored as JSON string, nullable for async
    status = db.Column(db.String(20), default='pending') # pending, ready, failed
    user_email = db.Column(db.String(120), nullable=True)
    language = db.Column(db.String(20), default='english')
    difficulty = db.Column(db.String(20), default='medium')
    creator_ip = db.Column(db.String(50), nullable=True)
    name = db.Column(db.String(100), nullable=True) # e.g. exam-Math-Basics
    
    # Relationship with results
    results = db.relationship('ExamResult', backref='exam', lazy=True, cascade="all, delete-orphan")
    
    def set_questions(self, questions_list):
        self.questions = json.dumps(questions_list)
        self.status = 'ready'
        
    def get_questions(self):
        if not self.questions:
            return []
        return json.loads(self.questions)

class ExamResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.String(36), db.ForeignKey('exam.id'), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    total_questions = db.Column(db.Integer, nullable=False)
    completed_at = db.Column(db.DateTime, default=datetime.utcnow)
    ip_address = db.Column(db.String(50), nullable=True)
    time_taken = db.Column(db.Integer, nullable=True) # in seconds

class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class BannedIP(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ip_address = db.Column(db.String(50), unique=True, nullable=False)
    reason = db.Column(db.String(200), nullable=True)
    banned_at = db.Column(db.DateTime, default=datetime.utcnow)
