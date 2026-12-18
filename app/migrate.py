"""Run explicitly before starting the application: python -m app.migrate."""
from sqlalchemy import inspect, text
from app.db import engine
from app.models import Base


def migrate():
    Base.metadata.create_all(engine)
    if "artifact_sha256" not in {column["name"] for column in inspect(engine).get_columns("experiments")}:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE experiments ADD COLUMN artifact_sha256 VARCHAR(64) NULL"))


if __name__ == "__main__":
    migrate()
