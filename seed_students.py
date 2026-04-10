import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import SessionLocal, init_db
from app.models import Student


def seed_students():
    init_db()
    db = SessionLocal()
    
    try:
        existing_count = db.query(Student).count()
        if existing_count > 0:
            print(f"Students table already has {existing_count} records. Skipping seed.")
            return
        
        students = []
        for i in range(1, 101):
            school_id_num = 12345 + (i - 1) * 1111
            school_unique_id = f"SCH-{school_id_num}"
            student = Student(school_unique_id=school_unique_id)
            students.append(student)
        
        db.add_all(students)
        db.commit()
        print(f"Successfully seeded {len(students)} students.")
        print(f"Sample IDs: {[s.school_unique_id for s in students[:5]]}")
        
    except Exception as e:
        print(f"Error seeding students: {e}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    seed_students()
