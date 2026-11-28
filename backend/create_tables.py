#!/usr/bin/env python3
"""
Script to create the database tables
Run this after setting DATABASE_URL in backend/.env (see .env.example)
"""

from app import app, db

def create_tables():
    with app.app_context():
        print("Creating database tables...")
        db.create_all()
        print("✅ Tables created successfully!")

if __name__ == "__main__":
    create_tables()