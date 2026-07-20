import json

import firebase_admin
from fastapi import Header, HTTPException
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials, firestore

from app.config import FIREBASE_CREDENTIALS, FIREBASE_CREDENTIALS_JSON

_app = None
_db = None


def init_firebase():
    global _app, _db
    if _app is not None:
        return
    if FIREBASE_CREDENTIALS_JSON:
        cred = credentials.Certificate(json.loads(FIREBASE_CREDENTIALS_JSON))
    else:
        cred = credentials.Certificate(FIREBASE_CREDENTIALS)
    _app = firebase_admin.initialize_app(cred)
    _db = firestore.client()


def get_db():
    if _db is None:
        init_firebase()
    return _db


async def get_current_user(authorization: str = Header(default="")) -> dict:
    """FastAPI dependency: verifies the Firebase ID token from the
    Authorization header and returns the decoded token claims."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header")

    id_token = authorization.removeprefix("Bearer ").strip()
    try:
        decoded_token = firebase_auth.verify_id_token(id_token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return decoded_token
