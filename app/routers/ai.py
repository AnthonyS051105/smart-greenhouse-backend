from typing import Optional

import requests
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.services.firestore_client import get_db
from app.services.vision_model import predict_ripeness

router = APIRouter(tags=["ai"])

# NOTE: actuator model (actuator_*.joblib) is not yet available in
# app/models/ — see TASK.md Fase 1. The irrigation recommendation and
# auto-fill-health-score routes remain stubbed until it's ready.


@router.post("/vision/analyze")
async def analyze_vision(
    file: Optional[UploadFile] = File(default=None),
    image_id: Optional[str] = Form(default=None),
):
    if file is None and image_id is None:
        raise HTTPException(status_code=400, detail="Provide either 'file' or 'image_id'")

    db = get_db()
    image_doc_ref = None

    if file is not None:
        image_bytes = await file.read()
    else:
        image_doc_ref = db.collection("crop_images").document(image_id)
        image_doc = image_doc_ref.get()
        if not image_doc.exists:
            raise HTTPException(status_code=404, detail="image_id not found")
        image_url = image_doc.to_dict().get("image_url")
        response = requests.get(image_url, timeout=10)
        response.raise_for_status()
        image_bytes = response.content

    result = predict_ripeness(image_bytes)

    if image_doc_ref is not None:
        image_doc_ref.update(
            {
                "ripeness_class": result["ripeness_class"],
                "confidence_score": result["confidence_score"],
            }
        )

    return {"image_id": image_id, **result}


@router.get("/plots/{plot_id}/irrigation/recommendation")
def get_irrigation_recommendation(plot_id: str):
    raise HTTPException(status_code=501, detail="Irrigation recommendation model not yet available")


@router.post("/listings/auto-fill-health-score")
def auto_fill_health_score():
    raise HTTPException(status_code=501, detail="Vision model not yet available")
