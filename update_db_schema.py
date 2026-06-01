from app import app, db
from sqlalchemy import text

def update_schema():
    with app.app_context():
        # Add start_time column
        try:
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE tests ADD COLUMN start_time TIMESTAMP"))
                conn.commit()
                print("Added start_time column")
        except Exception as e:
            print(f"Error adding start_time (might already exist): {e}")

        # Add end_time column
        try:
            with db.engine.connect() as conn:
                conn.execute(text("ALTER TABLE tests ADD COLUMN end_time TIMESTAMP"))
                conn.commit()
                print("Added end_time column")
        except Exception as e:
            print(f"Error adding end_time (might already exist): {e}")

if __name__ == "__main__":
    update_schema()
