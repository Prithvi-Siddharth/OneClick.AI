import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

#DB environment variables
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_USERNAME = os.getenv("DB_USERNAME")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME")
DB_SSL_CA = os.getenv("DB_SSL_CA")

from sqlalchemy.engine import URL

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    if not all([DB_HOST, DB_PORT, DB_USERNAME, DB_PASSWORD, DB_SSL_CA, DB_NAME]):
        raise RuntimeError("Configure DATABASE_URL or all DB_* settings")
    DATABASE_URL = URL.create("mysql+pymysql", username=DB_USERNAME, password=DB_PASSWORD,
                              host=DB_HOST, port=int(DB_PORT), database=DB_NAME,
                              query={"ssl_ca": os.path.join(os.path.dirname(os.path.dirname(__file__)), DB_SSL_CA)})
engine = create_engine(DATABASE_URL, pool_pre_ping=True,
                       connect_args={"check_same_thread": False} if str(DATABASE_URL).startswith("sqlite") else {})

#DB session 
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# DB Session helper
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()