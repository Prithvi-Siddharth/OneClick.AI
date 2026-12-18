import hashlib
import hmac
from io import BytesIO
import joblib
from fastapi import HTTPException


def load_verified_model(experiment, content):
    expected = experiment.artifact_sha256
    if not expected or not hmac.compare_digest(expected, hashlib.sha256(content).hexdigest()):
        raise HTTPException(status_code=409, detail="Unverified model artifact. Retrain this model on the platform.")
    return joblib.load(BytesIO(content))
