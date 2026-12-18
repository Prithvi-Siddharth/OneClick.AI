import os
os.environ["VERCEL"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "test-secret-" * 8
os.environ["JWT_ALGORITHM"] = "HS256"
os.environ["COOKIE_SECURE"] = "false"
os.environ["S3_BUCKET_NAME"] = "test-bucket"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app.main import app
from app.db import get_db
from app.models import Base, User
from app.security import create_access_token

@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(User(user_id=1, username="tester", email="test@example.com", password="unused"))
        session.commit()
        yield session
    engine.dispose()

@pytest.fixture
def client(session):
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as client:
        client.cookies.set("access_token", create_access_token({"sub": "1"}))
        yield client
    app.dependency_overrides.clear()
