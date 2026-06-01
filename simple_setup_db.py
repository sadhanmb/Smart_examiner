"""
Simple Database Setup Script
This creates all tables without importing the evaluator module.

Before running, set DATABASE_URL:
Windows (CMD): set DATABASE_URL=postgresql://smartuser:smartpass@localhost:5432/smartexaminer_v2
Windows (PowerShell): $env:DATABASE_URL="postgresql://smartuser:smartpass@localhost:5432/smartexaminer_v2"
"""

import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

# Create a minimal Flask app
app = Flask(__name__)
app.secret_key = "setup-key"

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    print("ERROR: DATABASE_URL environment variable not set!")
    print("Please set it first:")
    print('  CMD: set DATABASE_URL=postgresql://smartuser:smartpass@localhost:5432/smartexaminer_v2')
    print('  PowerShell: $env:DATABASE_URL="postgresql://smartuser:smartpass@localhost:5432/smartexaminer_v2"')
    exit(1)

app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
migrate = Migrate(app, db)

# Import models
from datetime import datetime
from sqlalchemy.dialects.postgresql import JSONB
from werkzeug.security import generate_password_hash, check_password_hash

class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    usn = db.Column(db.String(64), unique=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    security_question = db.Column(db.String(256))
    security_answer_hash = db.Column(db.String(256))
    is_instructor = db.Column(db.Boolean, default=False)
    gender = db.Column(db.String(20))
    phone = db.Column(db.String(20))
    dob = db.Column(db.Date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def set_security_answer(self, ans):
        self.security_answer_hash = generate_password_hash(ans)

    def check_security_answer(self, ans):
        if not self.security_answer_hash:
            return False
        return check_password_hash(self.security_answer_hash, ans)

class Test(db.Model):
    __tablename__ = "tests"
    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=False)
    title = db.Column(db.String(300))
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    duration_minutes = db.Column(db.Integer, default=0)
    meta = db.Column(JSONB, default={})

class Question(db.Model):
    __tablename__ = "questions"
    id = db.Column(db.Integer, primary_key=True)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'))
    qid = db.Column(db.Integer)
    text = db.Column(db.Text)
    model_answer = db.Column(db.Text)

class Submission(db.Model):
    __tablename__ = "submissions"
    id = db.Column(db.Integer, primary_key=True)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'))
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    started_at = db.Column(db.DateTime)
    submitted_at = db.Column(db.DateTime, nullable=True)
    total_marks = db.Column(db.Float, default=0.0)
    percent = db.Column(db.Float, default=0.0)
    extra = db.Column(JSONB, default={})

class Answer(db.Model):
    __tablename__ = "answers"
    id = db.Column(db.Integer, primary_key=True)
    submission_id = db.Column(db.Integer, db.ForeignKey('submissions.id'))
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'))
    text = db.Column(db.Text)
    score_json = db.Column(JSONB, default={})

class Review(db.Model):
    __tablename__ = "reviews"
    id = db.Column(db.Integer, primary_key=True)
    reviewer = db.Column(db.String(200), nullable=False)
    title = db.Column(db.String(300))
    comment = db.Column(db.Text)
    rating = db.Column(db.Float, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'), nullable=True)
    submission_id = db.Column(db.Integer, db.ForeignKey('submissions.id'), nullable=True)

def init_db():
    with app.app_context():
        print("Creating all database tables...")
        db.create_all()
        print("SUCCESS! Tables created in database: smartexaminer_v2")
        print("\nYou can now run: python app.py")

if __name__ == "__main__":
    init_db()
