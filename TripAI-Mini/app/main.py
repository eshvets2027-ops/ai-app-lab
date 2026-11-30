from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routes.trips import router as trips_router
from app.schemas import HealthStatus

app = FastAPI(
    title="TripAI Mini API",
    description="API для генерації маршрутів подорожей та приблизного бюджету.",
    version="1.0.0",
)
app.include_router(trips_router)


@app.get("/api/health", response_model=HealthStatus, tags=["health"])
async def health_check() -> HealthStatus:
    return HealthStatus(status="ok")


frontend_dist = Path(__file__).resolve().parent.parent / "artifacts" / "tripai-mini" / "dist" / "public"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
