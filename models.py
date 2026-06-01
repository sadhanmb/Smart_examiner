# models.py
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import JSONB
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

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
    start_time = db.Column(db.DateTime, nullable=True)
    end_time = db.Column(db.DateTime, nullable=True)
    syllabus = db.Column(db.Text, nullable=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('upcoming_exams.id'), nullable=True)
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

# ---------- NEW: Review model ----------
class Review(db.Model):
    __tablename__ = "reviews"
    id = db.Column(db.Integer, primary_key=True)
    reviewer = db.Column(db.String(200), nullable=False)        # username or instructor id/name
    title = db.Column(db.String(300))
    comment = db.Column(db.Text)
    rating = db.Column(db.Float, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    # links: either a test-level review (test_id) or a submission-level review (submission_id)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'), nullable=True)
    submission_id = db.Column(db.Integer, db.ForeignKey('submissions.id'), nullable=True)

# ---------- Study Materials ----------
class StudyMaterialFolder(db.Model):
    __tablename__ = "study_material_folders"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    subject = db.Column(db.String(100), nullable=True)
    parent_folder_id = db.Column(db.Integer, db.ForeignKey('study_material_folders.id'), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class StudyMaterial(db.Model):
    __tablename__ = "study_materials"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text, nullable=True)
    file_path = db.Column(db.String(500), nullable=False)
    file_type = db.Column(db.String(50), nullable=False)
    file_size = db.Column(db.Integer, nullable=True)  # in bytes
    folder_id = db.Column(db.Integer, db.ForeignKey('study_material_folders.id'), nullable=True)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

# ---------- Upcoming Exams ----------
class UpcomingExam(db.Model):
    __tablename__ = "upcoming_exams"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text, nullable=True)
    exam_date = db.Column(db.DateTime, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=True)
    syllabus = db.Column(db.Text, nullable=True)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ExamMaterial(db.Model):
    __tablename__ = "exam_materials"
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('upcoming_exams.id'))
    material_id = db.Column(db.Integer, db.ForeignKey('study_materials.id'))
