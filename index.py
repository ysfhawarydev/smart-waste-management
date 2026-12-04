"""Vercel entrypoint for the WasteFlow API and built dashboard."""
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from wasteflow.api import create_app

app = create_app()
frontend = Path(__file__).resolve().parent / "frontend" / "dist"
if frontend.is_dir():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="dashboard")
