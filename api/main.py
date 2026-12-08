"""FastAPI app: REST API + Server-Sent Events + the built React website (docs 03 §8).

Run with `vb serve` (http://localhost:8000). `VB_MODE=reviewer vb serve` → read-only demo mode.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from voltbalance.config import PACKAGE_ROOT

from .routes import core, results

app = FastAPI(title="VoltBalance API", version="1.0.0",
              description="Power- and carbon-aware GPU cluster scheduler simulator with a parallel experiment runner")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                                                  "http://localhost:8000", "http://127.0.0.1:8000"],
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(core.router, prefix="/api")
app.include_router(results.router, prefix="/api")

DIST = PACKAGE_ROOT / "web" / "dist"


@app.get("/{full_path:path}", include_in_schema=False)
def spa(full_path: str):
    """Serve the built single-page app (any non-API path falls back to index.html)."""
    if full_path.startswith("api/"):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    target = (DIST / full_path).resolve()
    if full_path and target.is_file() and DIST.resolve() in target.parents:
        return FileResponse(target)
    index = DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "Website not built. Run: cd web && npm install && npm run build"},
                        status_code=404)
