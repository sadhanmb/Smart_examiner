# app.py
import os
import uuid
import csv
import re
from datetime import datetime, timedelta
from io import BytesIO, StringIO
from collections import Counter
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from flask import (
    Flask, render_template, request, redirect, url_for, session, flash,
    Response, send_file, jsonify
)

# evaluator - keep your existing evaluator.py in project root
from evaluator import evaluate_answer

# DB models and init (you must have models.py with these names)
# models.py should define: db, User, Test, Question, Submission, Answer, Review
from models import (
    db, User, Test, Question, Submission, Answer, Review,
    StudyMaterialFolder, StudyMaterial, UpcomingExam, ExamMaterial
)
from werkzeug.utils import secure_filename

# Flask-Migrate (optional, used if you use flask-migrate commands)
from flask_migrate import Migrate

# pandas is used for XLSX export (openpyxl must be installed)
import pandas as pd

# ---------------- App & DB config ----------------
app = Flask(__name__, static_folder="static")
app.secret_key = os.environ.get("SMARTEXAMINER_SECRET", "dev-secret-key-change-me")

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    # For development you may set a SQLite fallback, but you said you want Postgres.
    # Raise an error to force correct setup.
    raise RuntimeError("DATABASE_URL environment variable not set. Set it to your PostgreSQL DATABASE_URL before running.")

app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
migrate = Migrate(app, db)

# ---------------- Helpers ----------------
def new_uuid():
    return str(uuid.uuid4())[:8]


def is_instructor_logged_in():
    return session.get("instructor_logged_in", False)


def is_student_logged_in():
    return session.get("student_logged_in", False)


# ---------------- One-time convenience (create instructor) ----------------
@app.route("/_create_instructor/<username>/<password>")
def _create_instructor(username, password):
    with app.app_context():
        existing = User.query.filter_by(usn=username, is_instructor=True).first()
        if existing:
            return f"Instructor {username} already exists", 400
        u = User(usn=username, name=username, is_instructor=True)
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        return f"Instructor {username} created."


# ---------------- Landing ----------------
@app.route("/")
def index():
    if is_instructor_logged_in():
        return redirect(url_for("instructor_dashboard"))
    if is_student_logged_in():
        return redirect(url_for("student_tests"))
    return redirect(url_for("student_login"))


# ---------------- Instructor auth ----------------
@app.route("/instructor/login", methods=["GET", "POST"])
def instructor_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        u = User.query.filter_by(usn=username, is_instructor=True).first()
        if u and u.check_password(password):
            session.pop("student_logged_in", None)
            session.pop("student_id", None)
            session.pop("student_name", None)
            session["instructor_logged_in"] = True
            session["instructor_username"] = username
            session["instructor_id"] = u.id
            flash("Instructor login successful.", "success")
            return redirect(url_for("instructor_dashboard"))
        else:
            flash("Invalid username or password.", "danger")
    return render_template("teacher_login.html")


# ---------------- Student registration ----------------
@app.route("/student/register", methods=["GET", "POST"])
def student_register():
    if request.method == "POST":
        usn = request.form.get("usn", "").strip()
        name = request.form.get("name", "").strip() or usn
        pw = request.form.get("password", "")
        confirm_pw = request.form.get("confirm_password", "")
        sq = request.form.get("security_question", "").strip()
        sa = request.form.get("security_answer", "").strip()
        
        if not usn or not pw:
            flash("Please provide USN and password.", "warning")
            return redirect(url_for("student_register"))
        
        if pw != confirm_pw:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("student_register"))

        if User.query.filter_by(usn=usn).first():
            flash("USN already registered", "danger")
            return redirect(url_for("student_register"))
        
        gender = request.form.get("gender")
        phone = request.form.get("phone")
        
        # Phone validation
        if phone and (not phone.isdigit() or len(phone) != 10):
            flash("Enter a valid phone number (exactly 10 digits).", "danger")
            return redirect(url_for("student_register"))

        dob_str = request.form.get("dob")
        dob = datetime.strptime(dob_str, '%Y-%m-%d').date() if dob_str else None
        
        # DOB validation
        if dob:
            today = datetime.today().date()
            age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
            if age < 8:
                flash("You must be at least 8 years old to register.", "danger")
                return redirect(url_for("student_register"))

        u = User(usn=usn, name=name, gender=gender, phone=phone, dob=dob)
        u.set_password(pw)
        if sa:
            u.security_question = sq
            u.set_security_answer(sa)
        db.session.add(u)
        db.session.commit()
        flash("Registration successful — please login.", "success")
        return redirect(url_for("student_login"))
    return render_template("student_register.html")


# ---------------- Student auth ----------------
@app.route("/student/login", methods=["GET", "POST"])
def student_login():
    next_url = request.args.get("next") or request.form.get("next") or None
    if request.method == "POST":
        student_id = request.form.get("student_id", "").strip()
        password = request.form.get("password", "")
        if not student_id:
            flash("Please enter your student ID (USN).", "warning")
            return redirect(url_for('student_login'))
        u = User.query.filter_by(usn=student_id, is_instructor=False).first()
        if not u:
            flash("USN not found. Please register.", "warning")
            return redirect(url_for('student_register'))
        if not u.check_password(password):
            flash("Invalid password.", "danger")
            return redirect(url_for('student_login'))
        session.pop("instructor_logged_in", None)
        session.pop("instructor_username", None)
        session["student_logged_in"] = True
        session["student_id"] = u.id
        session["student_usn"] = u.usn
        session["student_name"] = u.name
        flash(f"Logged in as {u.name} ({u.usn}).", "success")
        if next_url:
            return redirect(next_url)
        return redirect(url_for("student_tests"))
    return render_template("student_login.html", next_param=next_url)


# ---------------- Forgot password ----------------
@app.route("/student/forgot", methods=["GET", "POST"])
def student_forgot():
    if request.method == "POST":
        usn = request.form.get("usn", "").strip()
        u = User.query.filter_by(usn=usn).first()
        if not u:
            flash("USN not found", "danger")
            return redirect(url_for('student_forgot'))
        if not u.security_question:
            flash("No security question set for this account. Contact instructor.", "warning")
            return redirect(url_for('student_login'))
        return render_template("student_forgot_question.html", usn=usn, question=u.security_question)
    return render_template("student_forgot.html")


@app.route("/student/forgot/answer", methods=["POST"])
def student_forgot_answer():
    usn = request.form.get("usn", "").strip()
    answer = request.form.get("answer", "").strip()
    new_password = request.form.get("new_password", "").strip()
    u = User.query.filter_by(usn=usn).first()
    if not u:
        flash("USN not found", "danger")
        return redirect(url_for('student_forgot'))
    if not u.check_security_answer(answer):
        flash("Incorrect security answer", "danger")
        return redirect(url_for('student_forgot'))
    if not new_password:
        flash("New password required", "warning")
        return redirect(url_for('student_forgot'))
    u.set_password(new_password)
    db.session.commit()
    flash("Password reset successful. You can now login.", "success")
    return redirect(url_for('student_login'))


# ---------------- Logout ----------------
@app.route("/logout")
def logout():
    session.pop("instructor_logged_in", None)
    session.pop("instructor_username", None)
    session.pop("instructor_id", None)
    session.pop("student_logged_in", None)
    session.pop("student_id", None)
    session.pop("student_name", None)
    session.pop("student_usn", None)
    flash("Logged out.", "info")
    return redirect(url_for("index"))


# ---------------- Instructor dashboard ----------------
@app.route("/instructor")
def instructor_dashboard():
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    instr_id = session.get("instructor_id")
    tests = Test.query.filter_by(created_by=instr_id).all()
    tests_map = {}
    now = datetime.now()
    
    for t in tests:
        # Calculate test status
        status = "active"
        if t.start_time and t.start_time > now:
            status = "upcoming"
        elif t.end_time and t.end_time < now:
            status = "expired"
            
        questions = Question.query.filter_by(test_id=t.id).all()
        submissions = Submission.query.filter(Submission.test_id == t.id, Submission.submitted_at != None).all()
        tests_map[t.uuid] = {
            "title": t.title, 
            "created": t.created_at, 
            "status": status,
            "start_time": t.start_time,
            "end_time": t.end_time,
            "questions": questions, 
            "submissions": submissions, 
            "reviews": []
        }
    return render_template("instructor_dashboard.html", tests=tests_map)


# ---------------- Create test ----------------
@app.route("/instructor/create", methods=["GET", "POST"])
def create_test():
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        duration = int(request.form.get("duration_minutes", 0) or 0)
        syllabus = request.form.get("syllabus", "").strip()
        
        start_time_str = request.form.get("start_time")
        end_time_str = request.form.get("end_time")
        
        start_time = None
        if start_time_str:
            try:
                start_time = datetime.strptime(start_time_str, "%Y-%m-%dT%H:%M")
            except ValueError:
                pass
                
        end_time = None
        if end_time_str:
            try:
                end_time = datetime.strptime(end_time_str, "%Y-%m-%dT%H:%M")
            except ValueError:
                pass
        
        instr_id = session.get("instructor_id")
        t = Test(
            uuid=new_uuid(), 
            title=title or f"Test", 
            created_by=instr_id, 
            duration_minutes=duration, 
            start_time=start_time, 
            end_time=end_time,
            syllabus=syllabus if syllabus else None
        )
        db.session.add(t)
        db.session.flush()
        
        # Auto-create exam entry if test has scheduling
        if start_time or end_time:
            exam = UpcomingExam(
                title=title or "Test",
                exam_date=start_time or end_time,
                duration_minutes=duration if duration > 0 else None,
                syllabus=syllabus if syllabus else None,
                test_id=t.id,
                created_by=instr_id
            )
            db.session.add(exam)
            db.session.flush()
            
            # Link selected materials to exam
            material_ids = request.form.getlist("material_ids")
            for material_id in material_ids:
                if material_id:
                    exam_material = ExamMaterial(exam_id=exam.id, material_id=int(material_id))
                    db.session.add(exam_material)
            
            t.exam_id = exam.id
        
        idx = 1
        while True:
            q_text = request.form.get(f"q_text_{idx}")
            q_model = request.form.get(f"q_model_{idx}")
            if q_text is None:
                break
            q_text = (q_text or "").strip()
            q_model = (q_model or "").strip()
            if q_text:
                q = Question(test_id=t.id, qid=idx, text=q_text, model_answer=q_model)
                db.session.add(q)
            idx += 1
        db.session.commit()
        flash("Test created.", "success")
        return redirect(url_for("view_test", test_id=t.uuid))
    
    # Get all folders and materials for selection
    folders = StudyMaterialFolder.query.order_by(StudyMaterialFolder.subject, StudyMaterialFolder.name).all()
    materials = StudyMaterial.query.order_by(StudyMaterial.uploaded_at.desc()).all()
    
    # Build folder tree structure
    folder_tree = {}
    for folder in folders:
        if folder.parent_folder_id is None:
            subject_key = folder.subject or "General"
            if subject_key not in folder_tree:
                folder_tree[subject_key] = []
            folder_tree[subject_key].append({
                'folder': folder,
                'materials': [m for m in materials if m.folder_id == folder.id],
                'subfolders': [f for f in folders if f.parent_folder_id == folder.id]
            })
    
    # Materials without folders
    orphan_materials = [m for m in materials if m.folder_id is None]
    
    return render_template("create_test.html", 
                         folder_tree=folder_tree,
                         orphan_materials=orphan_materials,
                         all_materials=materials)


# ---------------- View test (instructor) ----------------
@app.route("/instructor/test/<test_id>")
def view_test(test_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
    
    # Calculate test status
    now = datetime.now()
    status = "active"
    if test.start_time and test.start_time > now:
        status = "upcoming"
    elif test.end_time and test.end_time < now:
        status = "expired"
    
    questions = Question.query.filter_by(test_id=test.id).all()
    tdict = {
        "title": test.title, 
        "created": test.created_at, 
        "start_time": test.start_time,
        "end_time": test.end_time,
        "status": status,
        "questions": [{"qid": q.qid, "text": q.text} for q in questions], 
        "submissions": []
    }
    subs = Submission.query.filter_by(test_id=test.id).all()
    for s in subs:
        user = User.query.get(s.student_id)
        answers = []
        for a in Answer.query.filter_by(submission_id=s.id).all():
            q = Question.query.get(a.question_id)
            answers.append({"qid": q.qid, "question": q.text, "answer": a.text, "score": a.score_json or {}})
        revs = []
        for r in Review.query.filter_by(submission_id=s.id).all():
            revs.append({"id": r.id, "reviewer": r.reviewer, "comment": r.comment, "rating": r.rating, "timestamp": r.timestamp})
        tdict["submissions"].append({"sid": s.id, "student_id": user.usn if user else None, "student_name": user.name if user else None, "timestamp": s.submitted_at or s.started_at, "answers": answers, "total_marks": s.total_marks or 0.0, "percent": s.percent or 0.0, "reviews": revs})
    test_revs = []
    for r in Review.query.filter_by(test_id=test.id).all():
        test_revs.append({"rid": r.id, "reviewer": r.reviewer, "title": r.title, "comment": r.comment, "rating": r.rating, "timestamp": r.timestamp})
    tdict["reviews"] = test_revs
    return render_template("view_test.html", test_id=test_id, test=tdict)


# ---------------- Delete Test ----------------
@app.route("/instructor/test/<test_id>/delete", methods=["POST"])
def delete_test(test_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        flash("Test not found", "danger")
        return redirect(url_for("instructor_dashboard"))
    
    try:
        # Delete related records in proper order
        # Get all submissions for this test
        submissions = Submission.query.filter_by(test_id=test.id).all()
        submission_ids = [s.id for s in submissions]
        
        # Delete reviews for submissions
        if submission_ids:
            Review.query.filter(Review.submission_id.in_(submission_ids)).delete(synchronize_session=False)
        
        # Delete reviews for test
        Review.query.filter_by(test_id=test.id).delete(synchronize_session=False)
        
        # Delete answers for these submissions
        if submission_ids:
            Answer.query.filter(Answer.submission_id.in_(submission_ids)).delete(synchronize_session=False)
        
        # Delete submissions
        Submission.query.filter_by(test_id=test.id).delete(synchronize_session=False)
        
        # Delete questions
        Question.query.filter_by(test_id=test.id).delete(synchronize_session=False)
        
        # Handle upcoming exams that reference this test
        # Option 1: Set test_id to NULL for any upcoming exams linked to this test
        linked_exams = UpcomingExam.query.filter_by(test_id=test.id).all()
        for exam in linked_exams:
            exam.test_id = None
        
        # Delete the test
        db.session.delete(test)
        db.session.commit()
        
        flash(f"Test '{test.title}' deleted successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error deleting test: {str(e)}", "danger")
    
    return redirect(url_for("instructor_dashboard"))


# ---------------- Reviews ----------------
@app.route("/instructor/test/<test_id>/add_review", methods=["POST"])
def add_test_review(test_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
    reviewer = session.get("instructor_username", "instructor")
    title = request.form.get("review_title", "").strip()
    comment = request.form.get("review_comment", "").strip()
    rating = request.form.get("review_rating")
    r = Review(reviewer=reviewer, title=title, comment=comment, rating=float(rating) if rating else None, test_id=test.id, timestamp=datetime.utcnow())
    db.session.add(r)
    db.session.commit()
    flash("Review added for test.", "success")
    return redirect(url_for("view_test", test_id=test_id))


@app.route("/instructor/test/<test_id>/submission/<int:sid>/add_review", methods=["POST"])
def add_submission_review(test_id, sid):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
    submission = Submission.query.filter_by(id=sid, test_id=test.id).first()
    if not submission:
        return "Submission not found", 404
    reviewer = session.get("instructor_username", "instructor")
    comment = request.form.get("sub_review_comment", "").strip()
    rating = request.form.get("sub_review_rating")
    r = Review(reviewer=reviewer, title=None, comment=comment, rating=float(rating) if rating else None, submission_id=submission.id, timestamp=datetime.utcnow())
    db.session.add(r)
    db.session.commit()
    flash("Review added for submission.", "success")
    return redirect(url_for("view_test", test_id=test_id))


@app.route("/instructor/test/<test_id>/download_reviews_csv")
def download_reviews_csv(test_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
        
    # Check if test is still active
    now = datetime.now()
    if test.end_time and test.end_time > now:
        return render_template("message.html", title="Test Active", message="The test is still being taken. Reviews will be available after the deadline.", icon="⏳", back_url=url_for('view_test', test_id=test_id))

    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(["type", "id", "reviewer", "title_or_blank", "comment", "rating", "timestamp", "target_sid"])

    test_reviews = Review.query.filter_by(test_id=test.id).all()
    for r in test_reviews:
        cw.writerow(["test", r.id, r.reviewer, r.title or "", r.comment or "", r.rating if r.rating is not None else "", r.timestamp.isoformat() if r.timestamp else "", ""])

    sub_reviews = Review.query.filter(Review.submission_id.isnot(None)).join(Submission, Review.submission_id == Submission.id).filter(Submission.test_id == test.id).all()
    for r in sub_reviews:
        cw.writerow(["submission", r.id, r.reviewer, "", r.comment or "", r.rating if r.rating is not None else "", r.timestamp.isoformat() if r.timestamp else "", r.submission_id])

    output = si.getvalue()
    return Response(output, mimetype="text/csv", headers={"Content-Disposition":f"attachment;filename={test_id}_reviews.csv"})


# ---------------- Student pages ----------------
@app.route("/student/tests")
def student_tests():
    if not is_student_logged_in():
        return redirect(url_for("student_login"))
    student_db_id = session.get("student_id")
    tests = Test.query.all()
    tests_map = {}
    now = datetime.now()
    
    for t in tests:
        qs = Question.query.filter_by(test_id=t.id).all()
        # Check if student has submitted this test
        sub = Submission.query.filter_by(test_id=t.id, student_id=student_db_id).filter(Submission.submitted_at != None).first()
        is_attempted = True if sub else False
        
        status = "active"
        if t.start_time and t.start_time > now:
            status = "scheduled"
        elif t.end_time and t.end_time < now:
            status = "expired"
            
        tests_map[t.uuid] = {
            "title": t.title, 
            "questions": qs, 
            "submissions": [], 
            "is_attempted": is_attempted,
            "status": status,
            "start_time": t.start_time,
            "end_time": t.end_time
        }
    return render_template("student_tests.html", tests=tests_map)


# ---------------- Student performance API (for charts) ----------------
@app.route("/api/student/performance_json")
def api_student_performance_json():
    """
    Returns JSON: list of student's submitted test results ordered by submission time.
    Example:
    [
      {"label": "Quiz 1 (2025-11-01)", "percent": 72.5, "timestamp": "2025-11-01T12:34:56Z"},
      ...
    ]
    """
    if not is_student_logged_in():
        return jsonify({"error": "login required"}), 401

    student_db_id = session.get("student_id")
    # get all finalized submissions for this student, ordered by submitted_at
    subs = Submission.query.filter_by(student_id=student_db_id).filter(Submission.submitted_at != None).order_by(Submission.submitted_at.asc()).all()

    out = []
    for s in subs:
        # get test title
        t = Test.query.get(s.test_id)
        title = t.title if t else f"Test {s.test_id}"
        submitted_at = s.submitted_at.isoformat() + "Z" if s.submitted_at else None
        label = f"{title} ({s.submitted_at.date() if s.submitted_at else 'unknown'})" if s.submitted_at else title
        out.append({
            "label": label,
            "percent": float(s.percent) if s.percent is not None else 0.0,
            "timestamp": submitted_at,
            "total_marks": float(s.total_marks) if s.total_marks is not None else 0.0
        })

    return jsonify(out)



# ---------------- Take test (does NOT automatically set started_at) ----------------
@app.route("/student/take/<test_id>", methods=["GET"])
def take_test(test_id):
    if not is_student_logged_in():
        return redirect(url_for("student_login", next=url_for("take_test", test_id=test_id)))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
        
    # Check scheduling - start time only
    now = datetime.now()
    if test.start_time and test.start_time > now:
        return render_template("message.html", title="Test Scheduled", message="This test has not started yet. Please come back later.", icon="⏳", back_url=url_for('student_tests'))
        
    student_db_id = session.get("student_id")

    # if student already submitted (finalized), allow them to view results regardless of deadline
    existing_sub = Submission.query.filter_by(test_id=test.id, student_id=student_db_id).filter(Submission.submitted_at != None).first()
    if existing_sub:
        questions = Question.query.filter_by(test_id=test.id).all()
        tdict = {"title": test.title, "questions": [{"qid": q.qid, "text": q.text} for q in questions], "submissions": []}
        answers = []
        for a in Answer.query.filter_by(submission_id=existing_sub.id).all():
            q = Question.query.get(a.question_id)
            answers.append({"qid": q.qid, "question": q.text, "answer": a.text, "score": a.score_json or {}})
        
        # Fetch reviews
        reviews = []
        for r in Review.query.filter_by(submission_id=existing_sub.id).order_by(Review.timestamp.desc()).all():
            reviews.append({
                "reviewer": r.reviewer,
                "comment": r.comment,
                "rating": r.rating,
                "timestamp": r.timestamp
            })

        submission_payload = {
            "sid": existing_sub.id, 
            "student_id": session.get("student_usn"), 
            "student_name": session.get("student_name"), 
            "timestamp": existing_sub.submitted_at, 
            "answers": answers, 
            "total_marks": existing_sub.total_marks, 
            "percent": existing_sub.percent,
            "reviews": reviews
        }
        return render_template("result.html", test=tdict, submission=submission_payload)

    # Check deadline ONLY for new attempts (student hasn't submitted yet)
    if test.end_time and test.end_time < now:
        return render_template("message.html", title="Test Expired", message="The deadline for this test has passed.", icon="⚠️", back_url=url_for('student_tests'))

    # else: reuse or create an in-progress submission but DO NOT set started_at yet
    inprog = Submission.query.filter_by(test_id=test.id, student_id=student_db_id, submitted_at=None).first()
    if not inprog:
        # create record WITHOUT started_at so timer won't start until student clicks Start
        inprog = Submission(test_id=test.id, student_id=student_db_id, started_at=None, total_marks=0.0, percent=0.0)
        db.session.add(inprog)
        db.session.commit()

    questions = Question.query.filter_by(test_id=test.id).all()
    tdict = {"title": test.title, "questions": [{"qid": q.qid, "text": q.text} for q in questions], "submissions": []}

    # pass started_at (may be None) and duration to template
    started_iso = inprog.started_at.isoformat() + "Z" if inprog.started_at else ""
    return render_template("take_test.html", test_id=test_id, test=tdict, submission_id=inprog.id, started_at_iso=started_iso, duration_minutes=test.duration_minutes)


# ---------------- Start test (AJAX) ----------------
@app.route("/student/start/<test_id>", methods=["POST"])
def start_test(test_id):
    if not is_student_logged_in():
        return jsonify({"error": "login required"}), 401

    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return jsonify({"error": "test not found"}), 404

    student_db_id = session.get("student_id")
    sub = Submission.query.filter_by(test_id=test.id, student_id=student_db_id, submitted_at=None).first()
    if not sub:
        sub = Submission(test_id=test.id, student_id=student_db_id, started_at=None, total_marks=0.0, percent=0.0)
        db.session.add(sub)
        db.session.commit()

    if not sub.started_at:
        sub.started_at = datetime.utcnow()
        db.session.commit()

    started_iso = sub.started_at.isoformat() + "Z"
    return jsonify({"started_at_iso": started_iso})


# ---------------- Submit test ----------------
@app.route("/student/submit/<test_id>", methods=["POST"])
def submit_test(test_id):
    if not is_student_logged_in():
        return redirect(url_for("student_login", next=url_for("take_test", test_id=test_id)))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
    student_db_id = session.get("student_id")
    sub = Submission.query.filter_by(test_id=test.id, student_id=student_db_id, submitted_at=None).first()
    if not sub:
        flash("No active submission found.", "danger")
        return redirect(url_for("student_tests"))
    now = datetime.utcnow()
    time_taken = (now - sub.started_at).total_seconds() if sub.started_at else None
    # server-side duration enforcement or warning
    if test.duration_minutes and sub.started_at:
        if request.form.get("auto_submitted") == "1":
            flash("⏱️ Test auto-submitted.", "info")
    # remove previous answers if any
    for prev in Answer.query.filter_by(submission_id=sub.id).all():
        db.session.delete(prev)
    db.session.flush()

    total_marks = 0.0
    questions = Question.query.filter_by(test_id=test.id).all()
    for q in questions:
        aid = f"answer_{q.qid}"
        student_ans = request.form.get(aid, "").strip()
        eval_out = evaluate_answer(q.model_answer or "", student_ans or "")
        ans_row = Answer(submission_id=sub.id, question_id=q.id, text=student_ans, score_json=eval_out)
        db.session.add(ans_row)
        db.session.flush()
        total_marks += float(eval_out.get("marks_out_of_10", 0.0))

    percent = (total_marks / (10.0 * len(questions))) * 100 if questions else 0.0
    sub.submitted_at = now
    sub.total_marks = round(total_marks, 2)
    sub.percent = round(percent, 2)
    # store time taken in extra (ensure it's a dict or JSON field available on Submission)
    try:
        existing_extra = sub.extra if sub.extra else {}
    except Exception:
        existing_extra = {}
    existing_extra.update({"time_taken_seconds": int(time_taken) if time_taken is not None else None})
    sub.extra = existing_extra
    db.session.commit()

    # prepare payload for result page
    answers_payload = []
    for a in Answer.query.filter_by(submission_id=sub.id).all():
        q = Question.query.get(a.question_id)
        answers_payload.append({"qid": q.qid, "question": q.text, "answer": a.text, "score": a.score_json or {}})
    submission_payload = {"sid": sub.id, "student_id": session.get("student_usn"), "student_name": session.get("student_name"), "timestamp": sub.submitted_at, "answers": answers_payload, "total_marks": sub.total_marks, "percent": sub.percent}
    test_payload = {"title": test.title, "questions": [{"qid": q.qid, "text": q.text} for q in questions], "submissions": []}
    return render_template("result.html", test=test_payload, submission=submission_payload)


@app.route("/student/leaderboard/<test_id>")
def student_leaderboard(test_id):
    if not is_student_logged_in():
        return redirect(url_for("student_login"))
    
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
        
    # Check if test is still active
    now = datetime.now()
    if test.end_time and test.end_time > now:
        return render_template("message.html", title="Test Active", message="The test is still being taken. Leaderboard will be available after the deadline.", icon="⏳", back_url=url_for('student_leaderboard_list'))
    
    student_db_id = session.get("student_id")
    # Check if student has taken this test
    submission = Submission.query.filter_by(test_id=test.id, student_id=student_db_id).filter(Submission.submitted_at != None).first()
    
    if not submission:
        flash("You must complete the test before viewing the leaderboard.", "warning")
        return redirect(url_for("student_tests"))
    
    leaderboard = get_test_leaderboard(test)
    current_student = User.query.get(student_db_id)
    
    return render_template("student_leaderboard.html", test=test, leaderboard=leaderboard, current_student=current_student, submission=submission)


@app.route("/student/leaderboards")
def student_leaderboard_list():
    if not is_student_logged_in():
        return redirect(url_for("student_login"))
    
    student_db_id = session.get("student_id")
    # Get all tests that the student has submitted
    submissions = Submission.query.filter_by(student_id=student_db_id).filter(Submission.submitted_at != None).all()
    submitted_test_ids = [s.test_id for s in submissions]
    
    # Get test details for submitted tests
    tests = Test.query.filter(Test.id.in_(submitted_test_ids)).all()
    
    # Search functionality
    query = request.args.get('q', '').lower()
    if query:
        tests = [t for t in tests if query in t.title.lower()]
    
    return render_template("student_leaderboard_list.html", tests=tests, query=query, now=datetime.now())


# ---------------- Download marks XLSX ----------------
@app.route("/instructor/test/<test_id>/download_marks_xlsx")
def download_marks_xlsx(test_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
        
    # Check if test is still active
    now = datetime.now()
    if test.end_time and test.end_time > now:
        return render_template("message.html", title="Test Active", message="The test is still being taken. Results will be available after the deadline.", icon="⏳", back_url=url_for('view_test', test_id=test_id))
    subs = Submission.query.filter_by(test_id=test.id).all()
    rows = []
    for s in subs:
        user = User.query.get(s.student_id)
        rows.append({
            'USN': user.usn if user else None,
            'Name': user.name if user else None,
            'Total Marks': s.total_marks or 0.0,
            'Percent': s.percent or 0.0,
            'TimeTakenSec': (s.extra or {}).get('time_taken_seconds') if hasattr(s, 'extra') else None
        })
    df = pd.DataFrame(rows)
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='marks')
    buf.seek(0)
    return send_file(buf, download_name=f'{test_id}_marks.xlsx', as_attachment=True, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


# ---------------- Analysis helpers (DB-backed) ----------------
def _friendly_phrase_from_missed_phrases(phrases):
    if not phrases:
        return []
    lowered = [p.lower() for p in phrases if p]
    freq = Counter(lowered)
    friendly = []
    for phrase, count in freq.most_common(6):
        p = phrase
        if "time complexity" in p and ("forgot" in p or "miss" in p or "did not mention" in p):
            friendly.append("Many students did not mention the time complexity.")
            continue
        m = re.match(r'missing concept\/key:\s*(.+)', p)
        if m:
            kw = m.group(1).strip()
            friendly.append(f"Many students missed the concept: {kw}.")
            continue
        if p.startswith("missing ") or "missing" in p:
            friendly.append(("Many students missed: " + p.replace("missing", "").strip()).strip())
            continue
        clean = (phrase[:120]).strip()
        friendly.append(clean.capitalize())
    seen = set()
    out = []
    for s in friendly:
        if s not in seen:
            out.append(s)
            seen.add(s)
    return out


def compute_test_analysis_db(test):
    questions = Question.query.filter_by(test_id=test.id).all()
    # Get all students (not just those who submitted) to calculate true class average/unattempted
    all_students_count = User.query.filter_by(is_instructor=False).count()
    submissions = Submission.query.filter_by(test_id=test.id).filter(Submission.submitted_at != None).all()
    total_subs = len(submissions)

    per_question = []
    for q in questions:
        qid = q.qid
        q_text = q.text or ""

        marks_sum = 0.0
        sim_sum = 0.0
        cov_sum = 0.0
        answered_count = 0

        missed_count = 0
        incorrect_count = 0
        low_score_count = 0
        missed_phrases_all = []
        
        # Count how many students actually answered this specific question
        # (Submission exists AND Answer exists AND Answer is not empty)
        question_answers = []
        for s in submissions:
            ans = Answer.query.filter_by(submission_id=s.id, question_id=q.id).first()
            if ans and ans.text and ans.text.strip():
                question_answers.append(ans)

        answered_count = len(question_answers)
        
        # Unattempted = Total Class Size - Answered Count
        # (This assumes all students should take the test. If not, maybe use total_subs - answered_count for "skipped")
        # User asked for "Unattempted" column. 
        # If "Unattempted" means "Did not take test OR took test but left blank":
        # Let's define Unattempted relative to the class size if possible, or at least relative to submissions.
        # Given the request "Average score per answer... reflect the entire class, including unattempted",
        # it implies we should use total_subs as the denominator for averages if we only care about test-takers,
        # OR all_students_count if we care about the whole class.
        # Let's stick to "Test Takers" context for now to avoid skewing if class size is huge but only few took it.
        # BUT user said "reflect the entire class". Let's assume "entire class" means "all submissions".
        # Wait, "Average score per answer seems to be calculated only when attempted. It should reflect the entire class, including unattempted answers."
        # This usually means denominator should be `total_subs`, treating unattempted as 0 marks.
        
        unattempted_count = total_subs - answered_count

        for ans in question_answers:
            score = (ans.score_json or {}) or {}
            marks = float(score.get("marks_out_of_10", 0.0))
            sim = float(score.get("similarity", 0.0))
            cov = float(score.get("coverage", 0.0))
            feedback = score.get("feedback", {}) or {}

            marks_sum += marks
            sim_sum += sim
            cov_sum += cov

            missed = feedback.get("missed_points") or []
            incorrect = feedback.get("incorrect_points") or []

            if missed:
                missed_count += 1
                for m in missed:
                    if isinstance(m, str):
                        missed_phrases_all.append(m.strip()[:240])
            
            # Fix Wrong Answers display: Check if incorrect_points exist OR marks are very low (e.g. < 4) implies "wrong"
            if incorrect or marks < 4.0:
                incorrect_count += 1
            
            if marks < 5.0:
                low_score_count += 1

        # Average marks should be total marks / total submissions (treating unattempted as 0)
        avg_marks = marks_sum / max(1, total_subs)
        
        # Calculate average percentage (avg_marks out of 10 * 100)
        avg_percentage = (avg_marks / 10.0) * 100.0
        
        # Similarity/Coverage can remain average of attempted, or 0 for unattempted. 
        # Usually these metrics make sense only for attempted.
        avg_similarity = sim_sum / max(1, answered_count)
        avg_coverage = cov_sum / max(1, answered_count)

        missed_pct = (missed_count / max(1, total_subs)) * 100.0
        incorrect_pct = (incorrect_count / max(1, total_subs)) * 100.0
        low_score_pct = (low_score_count / max(1, total_subs)) * 100.0
        unanswered_pct = (unattempted_count / max(1, total_subs)) * 100.0

        missed_pct_answered = (missed_count / max(1, answered_count)) * 100.0

        friendly_phrases = _friendly_phrase_from_missed_phrases(missed_phrases_all) if missed_phrases_all else []

        per_question.append({
            "qid": qid,
            "text": q_text,
            "answered_count": answered_count,
            "unanswered_count": unattempted_count, # Renamed for clarity in template
            "avg_marks": round(avg_marks, 2),
            "avg_percentage": round(avg_percentage, 2),
            "avg_similarity": round(avg_similarity, 3),
            "avg_coverage": round(avg_coverage, 3),
            "missed_count": missed_count,
            "incorrect_count": incorrect_count,
            "low_score_count": low_score_count,
            "missed_pct": round(missed_pct, 2),
            "missed_pct_answered": round(missed_pct_answered, 2),
            "incorrect_pct": round(incorrect_pct, 2),
            "low_score_pct": round(low_score_pct, 2),
            "unanswered_pct": round(unanswered_pct, 2),
            "common_missed_phrases": friendly_phrases
        })

    avg_marks_weight = 0.6
    unanswered_weight = 0.25
    missed_weight = 0.15

    def _normalize_avg_marks(m):
        try:
            v = float(m)
        except Exception:
            v = 0.0
        v = max(0.0, min(v, 10.0))
        return 1.0 - (v / 10.0)

    scored = []
    for q in per_question:
        nm = _normalize_avg_marks(q.get("avg_marks", 0.0))
        nu = (q.get("unanswered_pct", 0.0) / 100.0)
        nmiss = (q.get("missed_pct", 0.0) / 100.0)
        weakness_score = (avg_marks_weight * nm) + (unanswered_weight * nu) + (missed_weight * nmiss)
        q["weakness_score"] = round(weakness_score, 4)
        scored.append((weakness_score, q))

    scored.sort(key=lambda t: t[0], reverse=True)
    top_weak = [q for score, q in scored[:5]]

    class_avg_marks = 0.0
    if len(per_question) > 0:
        class_avg_marks = round(sum(q["avg_marks"] for q in per_question) / len(per_question), 2)

    return {
        "total_submissions": total_subs,
        "per_question": per_question,
        "top_weak": top_weak,
        "class_avg_marks": class_avg_marks
    }


def get_test_leaderboard(test):
    """
    Get top 3 ranks for a test based on percentage scores.
    Returns a list of rank groups, where each group contains all students with the same percentage.
    """
    # Get all submitted submissions for this test
    submissions = Submission.query.filter_by(test_id=test.id).filter(Submission.submitted_at != None).all()
    
    if not submissions:
        return []
    
    # Group submissions by percentage
    from collections import defaultdict
    percent_groups = defaultdict(list)
    
    for sub in submissions:
        student = User.query.get(sub.student_id)
        if student:
            percent_groups[sub.percent].append({
                'name': student.name,
                'usn': student.usn,
                'percent': sub.percent
            })
    
    # Sort percentages in descending order
    sorted_percentages = sorted(percent_groups.keys(), reverse=True)
    
    # Get top 3 unique percentages (ranks)
    top_percentages = sorted_percentages[:3]
    
    # Build leaderboard with ranks
    leaderboard = []
    for rank_num, percent in enumerate(top_percentages, start=1):
        students = percent_groups[percent]
        # Sort students alphabetically within same rank
        students.sort(key=lambda x: x['name'])
        
        leaderboard.append({
            'rank': rank_num,
            'percent': percent,
            'students': students,
            'medal': '🥇' if rank_num == 1 else ('🥈' if rank_num == 2 else '🥉')
        })
    
    return leaderboard


# ---------------- Analysis view & CSV ----------------
@app.route("/instructor/test/<test_id>/analysis")
def view_test_analysis(test_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
        
    # Check if test is still active
    now = datetime.now()
    if test.end_time and test.end_time > now:
        return render_template("message.html", title="Test Active", message="The test is still being taken. Analysis will be available after the deadline.", icon="⏳", back_url=url_for('instructor_dashboard'))
        
    analysis = compute_test_analysis_db(test)
    leaderboard = get_test_leaderboard(test)
    return render_template("test_analysis.html", test_id=test_id, test=test, analysis=analysis, leaderboard=leaderboard)


@app.route("/instructor/analytics")
def instructor_analytics():
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    # Get all tests created by this instructor
    instructor_id = session.get("instructor_id")
    all_tests = Test.query.filter_by(created_by=instructor_id).order_by(Test.created_at.desc()).all()
    
    # Filter out active tests (deadline in future)
    now = datetime.now()
    tests = []
    for t in all_tests:
        if t.end_time and t.end_time > now:
            continue
        tests.append(t)
    
    # Calculate average percentage for each test
    test_data = []
    for test in tests:
        submissions = Submission.query.filter_by(test_id=test.id).filter(Submission.submitted_at != None).all()
        if submissions:
            avg_percent = sum(s.percent for s in submissions) / len(submissions)
        else:
            avg_percent = 0.0
        
        test_data.append({
            "uuid": test.uuid,
            "title": test.title,
            "avg_percent": round(avg_percent, 2),
            "total_submissions": len(submissions),
            "created_at": test.created_at
        })
    
    return render_template("instructor_analytics.html", tests=test_data)


@app.route("/instructor/test/<test_id>/analysis_csv")
def download_analysis_csv(test_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return "Test not found", 404
        
    # Check if test is still active
    now = datetime.now()
    if test.end_time and test.end_time > now:
        return render_template("message.html", title="Test Active", message="The test is still being taken. Analysis will be available after the deadline.", icon="⏳", back_url=url_for('view_test_analysis', test_id=test_id))

    analysis = compute_test_analysis_db(test)
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow([
        "qid","question","answered_count","unanswered_count","avg_marks",
        "avg_similarity","avg_coverage","missed_pct","missed_pct_answered","incorrect_pct",
        "low_score_pct","unanswered_pct","weakness_score","common_missed_phrases"
    ])
    for q in analysis["per_question"]:
        cw.writerow([
            q["qid"], q["text"], q["answered_count"], q["unanswered_count"], q["avg_marks"],
            q["avg_similarity"], q["avg_coverage"], q["missed_pct"], q["missed_pct_answered"], q["incorrect_pct"],
            q["low_score_pct"], q["unanswered_pct"], q.get("weakness_score",""), "; ".join(q["common_missed_phrases"])
        ])
    output = si.getvalue()
    return Response(output, mimetype="text/csv", headers={"Content-Disposition":f"attachment;filename={test_id}_analysis.csv"})


# ---------------- Analysis API (JSON for charts) ----------------
@app.route("/api/test/<test_id>/analysis_json")
def api_test_analysis_json(test_id):
    if not is_instructor_logged_in():
        return jsonify({"error": "login required"}), 401
    test = Test.query.filter_by(uuid=test_id).first()
    if not test:
        return jsonify({"error": "not found"}), 404
    analysis = compute_test_analysis_db(test)
    return jsonify(analysis)



# ---------------- Study Materials ----------------
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'pptx'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route("/study-materials")
def study_materials():
    # Get all folders and materials
    folders = StudyMaterialFolder.query.order_by(StudyMaterialFolder.subject, StudyMaterialFolder.name).all()
    materials = StudyMaterial.query.order_by(StudyMaterial.uploaded_at.desc()).all()
    
    # Build folder tree structure
    folder_tree = {}
    for folder in folders:
        if folder.parent_folder_id is None:
            subject_key = folder.subject or "General"
            if subject_key not in folder_tree:
                folder_tree[subject_key] = []
            folder_tree[subject_key].append({
                'folder': folder,
                'materials': [m for m in materials if m.folder_id == folder.id],
                'subfolders': [f for f in folders if f.parent_folder_id == folder.id]
            })
    
    # Materials without folders
    orphan_materials = [m for m in materials if m.folder_id is None]
    
    is_instructor = session.get('instructor_logged_in', False)
    
    return render_template("study_materials.html", 
                         folder_tree=folder_tree,
                         orphan_materials=orphan_materials,
                         is_instructor=is_instructor)

@app.route("/instructor/study-materials/folder/create", methods=["POST"])
def create_material_folder():
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    name = request.form.get("folder_name", "").strip()
    subject = request.form.get("subject", "").strip()
    parent_id = request.form.get("parent_folder_id")
    
    if not name:
        flash("Folder name is required", "danger")
        return redirect(url_for("study_materials"))
    
    folder = StudyMaterialFolder(
        name=name,
        subject=subject if subject else None,
        parent_folder_id=int(parent_id) if parent_id else None,
        created_by=session.get("instructor_id")
    )
    db.session.add(folder)
    db.session.commit()
    
    flash(f"Folder '{name}' created successfully!", "success")
    return redirect(url_for("study_materials"))

@app.route("/instructor/study-materials/upload", methods=["POST"])
def upload_study_material():
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    if 'file' not in request.files:
        flash("No file selected", "danger")
        return redirect(url_for("study_materials"))
    
    file = request.files['file']
    if file.filename == '':
        flash("No file selected", "danger")
        return redirect(url_for("study_materials"))
    
    if not allowed_file(file.filename):
        flash("Invalid file type. Only PDF, DOCX, and PPTX files are allowed.", "danger")
        return redirect(url_for("study_materials"))
    
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    folder_id = request.form.get("folder_id")
    
    if not title:
        title = file.filename
    
    # Generate unique filename
    filename = secure_filename(file.filename)
    unique_filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
    file_path = os.path.join('uploads', 'study_materials', unique_filename)
    
    # Save file
    full_path = os.path.join(os.path.dirname(__file__), file_path)
    file.save(full_path)
    
    # Get file size
    file_size = os.path.getsize(full_path)
    
    if file_size > MAX_FILE_SIZE:
        os.remove(full_path)
        flash("File size exceeds 10MB limit", "danger")
        return redirect(url_for("study_materials"))
    
    # Save to database
    material = StudyMaterial(
        title=title,
        description=description if description else None,
        file_path=file_path,
        file_type=filename.rsplit('.', 1)[1].lower(),
        file_size=file_size,
        folder_id=int(folder_id) if folder_id else None,
        uploaded_by=session.get("instructor_id")
    )
    db.session.add(material)
    db.session.commit()
    
    flash(f"Material '{title}' uploaded successfully!", "success")
    return redirect(url_for("study_materials"))

@app.route("/study-materials/download/<int:material_id>")
def download_study_material(material_id):
    material = StudyMaterial.query.get_or_404(material_id)
    file_path = os.path.join(os.path.dirname(__file__), material.file_path)
    
    if not os.path.exists(file_path):
        flash("File not found", "danger")
        return redirect(url_for("study_materials"))
    
    return send_file(file_path, as_attachment=True, download_name=f"{material.title}.{material.file_type}")

@app.route("/instructor/study-materials/delete/<int:material_id>", methods=["POST"])
def delete_study_material(material_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    material = StudyMaterial.query.get_or_404(material_id)
    
    # Delete file from disk
    file_path = os.path.join(os.path.dirname(__file__), material.file_path)
    if os.path.exists(file_path):
        os.remove(file_path)
    
    # Remove links to exams first
    ExamMaterial.query.filter_by(material_id=material_id).delete()

    # Delete from database
    db.session.delete(material)
    db.session.commit()
    
    flash("Material deleted successfully", "success")
    return redirect(url_for("study_materials"))

@app.route("/instructor/study-materials/folder/delete/<int:folder_id>", methods=["POST"])
def delete_material_folder(folder_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    folder = StudyMaterialFolder.query.get_or_404(folder_id)
    
    # Check if folder has materials
    materials_count = StudyMaterial.query.filter_by(folder_id=folder_id).count()
    if materials_count > 0:
        flash("Cannot delete folder with materials. Please delete or move materials first.", "danger")
        return redirect(url_for("study_materials"))
    
    # Check if folder has subfolders
    subfolders_count = StudyMaterialFolder.query.filter_by(parent_folder_id=folder_id).count()
    if subfolders_count > 0:
        flash("Cannot delete folder with subfolders. Please delete subfolders first.", "danger")
        return redirect(url_for("study_materials"))
    
    db.session.delete(folder)
    db.session.commit()
    
    flash("Folder deleted successfully", "success")
    return redirect(url_for("study_materials"))



# ---------------- Upcoming Exams ----------------
@app.route("/upcoming-exams")
def upcoming_exams():
    # Get only upcoming exams (future exams only)
    now = datetime.now()
    exams = UpcomingExam.query.filter(UpcomingExam.exam_date >= now).order_by(UpcomingExam.exam_date).all()
    
    # Get materials for each exam
    exam_data = []
    for exam in exams:
        materials = db.session.query(StudyMaterial).join(
            ExamMaterial, ExamMaterial.material_id == StudyMaterial.id
        ).filter(ExamMaterial.exam_id == exam.id).all()
        
        exam_data.append({
            'exam': exam,
            'materials': materials,
            'is_past': False  # All are upcoming now
        })
    
    # Get all materials and folders for selection
    folders = StudyMaterialFolder.query.order_by(StudyMaterialFolder.subject, StudyMaterialFolder.name).all()
    materials = StudyMaterial.query.order_by(StudyMaterial.uploaded_at.desc()).all()
    
    # Build folder tree structure
    folder_tree = {}
    for folder in folders:
        if folder.parent_folder_id is None:
            subject_key = folder.subject or "General"
            if subject_key not in folder_tree:
                folder_tree[subject_key] = []
            folder_tree[subject_key].append({
                'folder': folder,
                'materials': [m for m in materials if m.folder_id == folder.id],
                'subfolders': [f for f in folders if f.parent_folder_id == folder.id]
            })
    
    # Materials without folders
    orphan_materials = [m for m in materials if m.folder_id is None]
    all_materials = materials
    
    is_instructor = session.get('instructor_logged_in', False)
    
    return render_template("upcoming_exams.html", 
                         exam_data=exam_data,
                         all_materials=all_materials,
                         folder_tree=folder_tree,
                         orphan_materials=orphan_materials,
                         is_instructor=is_instructor)

@app.route("/instructor/upcoming-exams/create", methods=["POST"])
def create_upcoming_exam():
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    exam_date_str = request.form.get("exam_date")
    duration = request.form.get("duration_minutes")
    syllabus = request.form.get("syllabus", "").strip()
    
    if not title or not exam_date_str:
        flash("Title and exam date are required", "danger")
        return redirect(url_for("upcoming_exams"))
    
    # Parse exam date
    try:
        exam_date = datetime.strptime(exam_date_str, "%Y-%m-%dT%H:%M")
    except ValueError:
        flash("Invalid date format", "danger")
        return redirect(url_for("upcoming_exams"))
    
    exam = UpcomingExam(
        title=title,
        description=description if description else None,
        exam_date=exam_date,
        duration_minutes=int(duration) if duration else None,
        syllabus=syllabus if syllabus else None,
        created_by=session.get("instructor_id")
    )
    db.session.add(exam)
    db.session.commit()
    
    # Add selected materials
    material_ids = request.form.getlist("material_ids")
    for material_id in material_ids:
        if material_id:
            exam_material = ExamMaterial(exam_id=exam.id, material_id=int(material_id))
            db.session.add(exam_material)
    
    db.session.commit()
    
    flash(f"Exam '{title}' created successfully!", "success")
    return redirect(url_for("upcoming_exams"))

@app.route("/instructor/upcoming-exams/<int:exam_id>/edit", methods=["POST"])
def edit_upcoming_exam(exam_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    exam = UpcomingExam.query.get_or_404(exam_id)
    
    exam.title = request.form.get("title", exam.title).strip()
    exam.description = request.form.get("description", "").strip() or None
    exam.syllabus = request.form.get("syllabus", "").strip() or None
    
    exam_date_str = request.form.get("exam_date")
    if exam_date_str:
        try:
            exam.exam_date = datetime.strptime(exam_date_str, "%Y-%m-%dT%H:%M")
        except ValueError:
            pass
    
    duration = request.form.get("duration_minutes")
    if duration:
        exam.duration_minutes = int(duration)
    
    db.session.commit()
    
    flash("Exam updated successfully!", "success")
    return redirect(url_for("upcoming_exams"))

@app.route("/instructor/upcoming-exams/<int:exam_id>/delete", methods=["POST"])
def delete_upcoming_exam(exam_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    exam = UpcomingExam.query.get_or_404(exam_id)
    
    # Delete associated materials links
    ExamMaterial.query.filter_by(exam_id=exam_id).delete()
    
    # Unlink from any tests
    linked_tests = Test.query.filter_by(exam_id=exam_id).all()
    for t in linked_tests:
        t.exam_id = None
    
    # Delete exam
    db.session.delete(exam)
    db.session.commit()
    
    flash("Exam deleted successfully", "success")
    return redirect(url_for("upcoming_exams"))

@app.route("/instructor/upcoming-exams/<int:exam_id>/add-material", methods=["POST"])
def add_exam_material(exam_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    material_id = request.form.get("material_id")
    
    if not material_id:
        flash("Please select a material", "danger")
        return redirect(url_for("upcoming_exams"))
    
    # Check if already linked
    existing = ExamMaterial.query.filter_by(exam_id=exam_id, material_id=int(material_id)).first()
    if existing:
        flash("Material already linked to this exam", "warning")
        return redirect(url_for("upcoming_exams"))
    
    exam_material = ExamMaterial(exam_id=exam_id, material_id=int(material_id))
    db.session.add(exam_material)
    db.session.commit()
    
    flash("Material added to exam", "success")
    return redirect(url_for("upcoming_exams"))

@app.route("/instructor/upcoming-exams/<int:exam_id>/remove-material/<int:material_id>", methods=["POST"])
def remove_exam_material(exam_id, material_id):
    if not is_instructor_logged_in():
        return redirect(url_for("instructor_login"))
    
    exam_material = ExamMaterial.query.filter_by(exam_id=exam_id, material_id=material_id).first()
    if exam_material:
        db.session.delete(exam_material)
        db.session.commit()
        flash("Material removed from exam", "success")
    
    return redirect(url_for("upcoming_exams"))


# ---------------- Convenience ----------------
@app.route("/tests")
def list_tests():
    return redirect(url_for("student_tests"))


# ---------------- Run ----------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=True, port=port)
