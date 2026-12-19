from app.services.model_artifacts import load_verified_model
from app.services.s3_operations import get_s3_client
from starlette.concurrency import run_in_threadpool
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import os
from datetime import datetime

from app.db import get_db
from app.models import Experiment, User
from app.security import get_current_user_id

router = APIRouter()
templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "..", "templates"))

# ── VIEW DEPLOY PAGE ─────────────────────────────────────────────────────────
@router.get("/deploy", response_class=HTMLResponse)
async def deploy_page(request: Request, db: Session = Depends(get_db)):
    user_id = get_current_user_id(request)
    if not user_id:
        return RedirectResponse(url="/login")

    user = db.query(User).filter(User.user_id == int(user_id)).first()
    
    # Fetch only completed (saved) models for this user
    user_models = db.query(Experiment).filter(
        Experiment.user_id == int(user_id),
        Experiment.status.in_(["COMPLETED", "DEPLOYED"])
    ).order_by(Experiment.id.desc()).all()

    return templates.TemplateResponse("deploy.html", {
        "request": request,
        "username": user.username if user else "User",
        "models": user_models
    })

# ── PROCESS DEPLOYMENT ────────────────────────────────────────────────────────
@router.post("/deploy_model")
async def process_deployment(request: Request, db: Session = Depends(get_db)):
    user_id = get_current_user_id(request)
    if not user_id:
        return JSONResponse(status_code=401, content={"error": "Not authenticated"})

    data = await request.json()
    model_id = data.get("model_id")
    strategy = data.get("strategy", "api")

    # 1. Verify the model exists and belongs to the user
    model = db.query(Experiment).filter(
        Experiment.id == model_id, 
        Experiment.user_id == int(user_id)
    ).first()

    if not model:
        return JSONResponse(status_code=404, content={"error": "Model not found"})

    if not model.model_artifact_path:
        raise HTTPException(status_code=400, detail="Train the model before enabling predictions")
    if strategy != "api":
        raise HTTPException(status_code=400, detail="Only the authenticated prediction API is supported")
    try:
        stored = await run_in_threadpool(get_s3_client().get_object,
                                         Bucket=os.environ["S3_BUCKET_NAME"], Key=model.model_artifact_path)
        await run_in_threadpool(load_verified_model, model, stored["Body"].read())
        model.status = "DEPLOYED" 
        db.commit()

        # Return the existing authenticated prediction endpoint
        return JSONResponse(content={
            "status": "success",
            "message": f"Model '{model.name}' enabled for authenticated API predictions",
            "endpoint": str(request.base_url).rstrip("/") + f"/v1/predict/{model.id}",
            "deployed_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        })

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        return JSONResponse(status_code=500, content={"error": str(e)})
