import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.services.firestore_client import get_current_user, get_db

router = APIRouter(tags=["export"])

CSV_COLUMNS = [
    "timestamp",
    "temperature",
    "humidity",
    "pressure",
    "gas_level",
    "water_level",
    "N",
    "P",
    "K",
]


@router.get("/export/csv")
def export_sensor_readings_csv(
    plot_id: str = Query(...),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    user: dict = Depends(get_current_user),
):
    db = get_db()
    query = db.collection("sensor_readings").where("plot_id", "==", plot_id)

    if start_date:
        query = query.where("timestamp", ">=", datetime.fromisoformat(start_date))
    if end_date:
        query = query.where("timestamp", "<=", datetime.fromisoformat(end_date))

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for doc in query.stream():
        row = doc.to_dict()
        writer.writerow({col: row.get(col, "") for col in CSV_COLUMNS})

    buffer.seek(0)
    filename = f"sensor_readings_{plot_id}.csv"
    return StreamingResponse(
        buffer,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
