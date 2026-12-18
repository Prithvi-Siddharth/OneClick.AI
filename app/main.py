import os
from datetime import datetime
from dotenv import load_dotenv
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware


from app.db import engine
from app.models import Base, User
from app.db import get_db
from sqlalchemy.orm import Session
from fastapi import Depends
from app.security import get_current_user_id

# Import all routers
from app.routers import auth, dashboard, data_catalog, model_catalog, preprocessing, training, notes, deploy, prediction, profile, chatbot, model_comparison
from app.services.cleanup_tasks import cleanup_expired_temp_data
try:
    from apscheduler.schedulers.background import BackgroundScheduler
except ImportError:
    BackgroundScheduler = None

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

app = FastAPI(title="ML SaaS Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")



# ── Background Scheduler Setup ────────────────────────────────────────────────
scheduler = None

@app.on_event("startup")
def start_scheduler():
    global scheduler
    if os.getenv("VERCEL") or BackgroundScheduler is None:
        print("Serverless/Vercel environment detected: Background Scheduler skipped.")
        return

    # 1. Run the cleanup once immediately on startup
    print(f"[{datetime.utcnow()}] Initializing Startup Cleanup...")
    try:
        cleanup_expired_temp_data()
    except Exception as e:
        print(f"[{datetime.utcnow()}] Error during startup cleanup: {e}")

    # 2. Schedule to run every 6 hours thereafter
    try:
        scheduler = BackgroundScheduler()
        scheduler.add_job(cleanup_expired_temp_data, 'interval', hours=6, id="cleanup_id")
        scheduler.start()
        print(f"[{datetime.utcnow()}] Background Scheduler started: Cleanup task scheduled every 6 hours.")
    except Exception as e:
        print(f"[{datetime.utcnow()}] Could not start Background Scheduler: {e}")

@app.on_event("shutdown")
def shutdown_scheduler():
    if scheduler is not None:
        scheduler.shutdown(wait=False)

# ── Register all routers ──────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(data_catalog.router)
app.include_router(model_catalog.router)
app.include_router(preprocessing.router)
app.include_router(training.router)
app.include_router(notes.router)
app.include_router(deploy.router)
app.include_router(profile.router)
app.include_router(prediction.router)
app.include_router(chatbot.router)
app.include_router(model_comparison.router)



# rendering of home.html page
@app.get("/")
def read_root(request: Request, response_class=HTMLResponse):
    return templates.TemplateResponse("home.html", {"request": request, "hide_user_nav": True})
    



def get_optional_user(request: Request, db: Session):
    try:
        user_id = get_current_user_id(request)
        if user_id:
            user = db.query(User).filter(User.user_id == int(user_id)).first()
            if user:
                return user.username
    except Exception:
        pass
    return None

@app.get("/about_developers")
def about_developers(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse("about_developers.html", {"request": request, "username": get_optional_user(request, db)})

@app.get("/about_mission")
def about_mission(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse("about_mission.html", {"request": request, "username": get_optional_user(request, db)})

@app.get("/about_techstack")
def about_techstack(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse("about_techstack.html", {"request": request, "username": get_optional_user(request, db)})

@app.get("/about_guide")
def about_guide(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse("about_guide.html", {"request": request, "username": get_optional_user(request, db)})

#websocket route for testing
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    #accept the websocket connection
    await websocket.accept()
    print("Client connected")
    while True:
        #receive the message from the client
        data = await websocket.receive_text()
        #send the message to the client
        await websocket.send_text(f"Message text was: {data}")

@app.get("/health")
def health():
    return {"status": "ok"}
