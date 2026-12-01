"""Run the FACE Data Modeler:  ``python -m facemodeler [--host 127.0.0.1] [--port 8765] [--no-browser]``"""
from __future__ import annotations

import argparse
import threading
import webbrowser


def main() -> None:
    from .config import Settings

    s = Settings()
    ap = argparse.ArgumentParser(prog="facemodeler", description="FACE Data Modeler (Open UDDL 1.1)")
    ap.add_argument("--host", default=s.get("host", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(s.get("port", 8765)))
    ap.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = ap.parse_args()

    import uvicorn

    from .api import create_app

    app = create_app()
    url = f"http://{args.host}:{args.port}/"
    print(f"FACE Data Modeler → {url}  (data: {s.home})")
    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
