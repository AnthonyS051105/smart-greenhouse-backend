from fastapi import APIRouter, HTTPException

router = APIRouter(tags=["ai"])

# NOTE: model artifacts (fruit_ripeness_*.pth, actuator_*.joblib) are not
# yet available in app/models/ — see TASK.md Fase 1. These routes are
# stubbed until inference services (app/services/vision_model.py,
# app/services/actuator_model.py) are implemented.


@router.post("/vision/analyze")
def analyze_vision():
    raise HTTPException(status_code=501, detail="Vision model not yet available")


@router.get("/plots/{plot_id}/irrigation/recommendation")
def get_irrigation_recommendation(plot_id: str):
    raise HTTPException(status_code=501, detail="Irrigation recommendation model not yet available")


@router.post("/listings/auto-fill-health-score")
def auto_fill_health_score():
    raise HTTPException(status_code=501, detail="Vision model not yet available")
