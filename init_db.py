#!/usr/bin/env python
"""Initialize the SQLite database."""
import sys
sys.path.insert(0, '.')

from app.database import engine, Base
from app.models import User, Report, StudentRecord

def init_database():
    print("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("Database initialized successfully!")
    print("Database file: smart_suggestion.db")

if __name__ == "__main__":
    init_database()
