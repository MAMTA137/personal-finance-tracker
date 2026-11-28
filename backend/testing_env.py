"""Import this BEFORE importing `app` in any test.

It points the app at a throwaway SQLite file, so tests can never touch the
database configured in backend/.env (the tests drop and recreate all tables).
"""
import os
import tempfile

TEST_DB_PATH = os.path.join(tempfile.gettempdir(), 'financetracker_test.db')
os.environ['DATABASE_URL'] = f'sqlite:///{TEST_DB_PATH}'
os.environ['JWT_SECRET_KEY'] = 'test-only-secret-key-not-used-anywhere-else'


def assert_test_database(app):
    uri = app.config['SQLALCHEMY_DATABASE_URI']
    if TEST_DB_PATH not in uri:
        raise RuntimeError(f'Refusing to run tests against a non-test database: {uri}')
