"""
Database migration script to add Study Materials and Upcoming Exams tables
Run this script to update the database schema
"""
from app import app, db
from models import StudyMaterialFolder, StudyMaterial, UpcomingExam, ExamMaterial
from sqlalchemy import text
import os

def migrate():
    with app.app_context():
        print("Starting migration...")
        
        # Create new tables first
        print("Creating new tables...")
        db.create_all()
        print("[OK] All tables created")
        
        # Add columns to tests table (after upcoming_exams exists)
        print("Adding columns to tests table...")
        try:
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE tests ADD COLUMN IF NOT EXISTS syllabus TEXT"))
                conn.execute(text("ALTER TABLE tests ADD COLUMN IF NOT EXISTS exam_id INTEGER REFERENCES upcoming_exams(id)"))
                conn.commit()
            print("[OK] Tests table updated")
        except Exception as e:
            print(f"Note: {e}")
        
        # Create uploads directory if it doesn't exist
        uploads_dir = os.path.join(os.path.dirname(__file__), 'uploads', 'study_materials')
        os.makedirs(uploads_dir, exist_ok=True)
        print(f"[OK] Created uploads directory: {uploads_dir}")
        
        print("\n[SUCCESS] Migration completed successfully!")

if __name__ == "__main__":
    migrate()
