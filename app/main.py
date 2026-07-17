from fastapi import FastAPI

app = FastAPI(title="Smart Greenhouse Backend")

# TODO: include routers (control, ai, export)
# TODO: start MQTT subscriber sebagai background task saat startup

@app.get("/health")
def health_check():
    return {"status": "ok"}
