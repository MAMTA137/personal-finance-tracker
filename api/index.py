"""Vercel entry point: serves the Flask backend (backend/app.py) as a Python function.

vercel.json rewrites every /api/... request here; Flask sees the original path.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backend'))

from app import app  # noqa: E402  (Vercel looks for a WSGI variable named `app`)
