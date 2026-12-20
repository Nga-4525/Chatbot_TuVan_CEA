from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler
import webbrowser


def launch():
    root = Path(__file__).resolve().parent
    python = root / ".venv/Scripts/python.exe"
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8510))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen([
        str(python) if python.is_file() else sys.executable,
        "-m", "streamlit", "run", "app.py", "--server.headless=true",
        "--server.address=127.0.0.1", f"--server.port={port}",
        "--browser.serverAddress=127.0.0.1", "--server.fileWatcherType=none",
        "--browser.gatherUsageStats=false",
    ], cwd=root)
    try:
        opener = build_opener(ProxyHandler({}))
        for _ in range(180):
            if proc.poll() is not None:
                return proc.returncode or 1
            try:
                with opener.open(url + "/_stcore/health", timeout=1) as r:
                    if r.read().strip() == b"ok":
                        break
            except OSError:
                pass
            time.sleep(.5)
        else:
            print("Server startup timed out.")
            return 1
        print("Mo trinh duyet:", url, flush=True)
        if "--check" in sys.argv:
            with opener.open(url, timeout=5) as r:
                assert b"<html" in r.read().lower()
            from streamlit.testing.v1 import AppTest
            app = AppTest.from_file("app.py", default_timeout=90).run()
            app.chat_input[0].set_value("Hoc phi VSTEP bao nhieu?").run()
            assert not app.exception and len(app.chat_message) >= 2
            print("HTTP OK, chat OK")
            return 0
        webbrowser.open(url)
        return proc.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()


if __name__ == "__main__":
    sys.exit(launch())
