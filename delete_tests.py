# delete_tests.py
from app import app
from models import db, Test, Question, Submission, Answer

with app.app_context():
    print("\n--- SmartExaminer DELETE SCRIPT ---")

    # Show all existing tests
    tests = Test.query.all()
    if not tests:
        print("No tests found in database.")
    else:
        print("\nExisting tests:")
        for t in tests:
            print(f"ID={t.id} | Title={t.title}")

    confirm = input("\nType the TEST ID you want to delete (or type 'all' to delete every test): ").strip()

    if confirm.lower() == "all":
        print("\nDeleting ALL tests...")
        # Delete in correct dependency order
        Answer.query.delete()
        Submission.query.delete()
        Question.query.delete()
        Test.query.delete()
        db.session.commit()
        print("All tests deleted successfully.")

    else:
        test_id = confirm
        test = Test.query.filter_by(id=test_id).first()

        if not test:
            print(f"Test with ID '{test_id}' not found.")
        else:
            print(f"Deleting test '{test.title}' (ID={test.id})...")

            # Delete related rows first
            # Get all submissions for this test
            submissions = Submission.query.filter_by(test_id=test.id).all()
            submission_ids = [s.id for s in submissions]
            
            # Delete answers for these submissions
            if submission_ids:
                Answer.query.filter(Answer.submission_id.in_(submission_ids)).delete(synchronize_session=False)
            
            # Delete submissions
            Submission.query.filter_by(test_id=test.id).delete(synchronize_session=False)
            
            # Delete questions
            Question.query.filter_by(test_id=test.id).delete(synchronize_session=False)

            # Delete the test last
            db.session.delete(test)
            db.session.commit()

            print("Test deleted successfully.")

    print("\nDone.\n")
