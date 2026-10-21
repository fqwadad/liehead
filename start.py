"""Local LieHead launcher without development reload."""

import socket
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import uvicorn


HOST = "127.0.0.1"
PORT = 8000
HOME_URL = f"http://{HOST}:{PORT}/"
HEALTH_URL = f"http://{HOST}:{PORT}/api/v1/health"


def ensure_port_available() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        connection.settimeout(0.5)
        if connection.connect_ex((HOST, PORT)) == 0:
            raise RuntimeError(f"Port {PORT} is already in use. Close the running LieHead window first.")


def open_browser_when_ready() -> None:
    for _ in range(60):
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=0.5) as response:
                if response.status == 200:
                    webbrowser.open(HOME_URL)
                    return
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.25)
    print(f"Browser did not open automatically. Visit {HOME_URL}")


def main() -> None:
    ensure_port_available()
    print(f"Starting LieHead at {HOME_URL}. Close this window or press Ctrl+C to stop.")
    threading.Thread(target=open_browser_when_ready, daemon=True).start()
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False, use_colors=False)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
