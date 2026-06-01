# create_instructor.py
import sys
from models import db, User
from app import app

def create(username, password):
    with app.app_context():
        if User.query.filter_by(usn=username, is_instructor=True).first():
            print("Instructor already exists")
            return
        u = User(usn=username, name=username, is_instructor=True)
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        print("Instructor created:", username)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python create_instructor.py <username> <password>")
    else:
        create(sys.argv[1], sys.argv[2])
