#!/usr/bin/env python3
"""Launcher for Polymarket platform API."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Insert at front so our platform package is found before stdlib
sys.path.insert(0, str(ROOT))

from pm_platform.api.main import app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "run_platform:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_dirs=[str(ROOT / "pm_platform"), str(ROOT / "bots")],
    )
