"""
Database Setup Script
Before running this script, set the DATABASE_URL environment variable:

Windows (PowerShell):
$env:DATABASE_URL="postgresql://smartuser:smartpass@localhost:5432/smartexaminer_v2"

Windows (CMD):
set DATABASE_URL=postgresql://smartuser:smartpass@localhost:5432/smartexaminer_v2

Linux/Mac:
export DATABASE_URL="postgresql://smartuser:smartpass@localhost:5432/smartexaminer_v2"
"""

from app import app, db

def init_db():
    with app.app_context():
        print("Creating all database tables...")
        db.create_all()
        print("Tables created successfully!")

if __name__ == "__main__":
    init_db()
