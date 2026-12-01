"""Export a PPTX slide to PNG through PowerPoint, so it can be eyeballed
against the HTML render.

    python docs/diagrams/export_pptx_png.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import win32com.client

HERE = Path(__file__).resolve().parent
PPTX = HERE / "Pipeline-uat-prod-draft.pptx"
PNG = HERE / "pptx-render.png"


def main() -> int:
    if not PPTX.exists():
        raise SystemExit(f"{PPTX} not found — run build_design_pptx.py first")

    app = win32com.client.Dispatch("PowerPoint.Application")
    pres = None
    try:
        pres = app.Presentations.Open(str(PPTX), ReadOnly=1, WithWindow=0)
        pres.Slides(1).Export(str(PNG), "PNG", 1620, 593)
    finally:
        if pres is not None:
            pres.Close()
        app.Quit()
    print(f"wrote {PNG}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
