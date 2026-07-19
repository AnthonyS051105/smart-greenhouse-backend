from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.mqtt.subscriber import start_mqtt_client, stop_mqtt_client
from app.routers import ai, control, export
from app.services.firestore_client import init_firebase


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_firebase()
    start_mqtt_client()
    yield
    stop_mqtt_client()


app = FastAPI(title="Smart Greenhouse Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(control.router)
app.include_router(ai.router)
app.include_router(export.router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
