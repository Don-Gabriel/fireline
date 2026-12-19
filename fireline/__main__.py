"""Start the duty desk:  python -m fireline  [--lan] [--port 8000] [--no-browser]

Without --lan the desk answers on this machine only. With --lan it also listens on the local network, so
that crew leaders' phones on the same Wi-Fi or hotspot can open their order pages; other devices are shown
those pages and nothing else.
"""
from __future__ import annotations

import argparse
import threading
import webbrowser


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m fireline", description="Start the Fireline duty desk.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--lan", action="store_true", help="also listen on the local network, for the crews' phones")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()

    import uvicorn

    from . import server

    here = f"http://localhost:{args.port}"
    print(f"Fireline duty desk: {here}   (Ctrl+C stops it)")
    if args.lan:
        address = server.lan_address()
        print(f"Phones on the same Wi-Fi or hotspot: http://{address}:{args.port}/order/<incident>/<unit>" if address
              else "This machine is not on a local network, so phones cannot reach it.")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(here,)).start()
    uvicorn.run(server.app, host="0.0.0.0" if args.lan else "127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
