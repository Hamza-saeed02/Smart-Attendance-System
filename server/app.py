"""FastAPI backend for the attendance system.

Run (dev):   uvicorn server.app:app --reload --port 8000
Run (demo):  npm --prefix web run build && uvicorn server.app:app --port 8000
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import db  # noqa: E402

from .api import router  # noqa: E402


def create_app() -> FastAPI:
    db.init()

    app = FastAPI(title="Smart Attendance API", version="1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)

    dist = ROOT / "web" / "dist"
    index = dist / "index.html"
    if (dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(dist / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        """Serve the React single-page app for any non-API path."""
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="not found")
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        if not index.exists():
            raise HTTPException(
                status_code=503, detail="frontend not built - run npm --prefix web run build"
            )
        return FileResponse(str(index))

    return app


app = create_app()
