import socket
import threading
import time
import webview

from app import app, PORT, discovery_listener


def run_flask():
    app.run(host="127.0.0.1", port=PORT, debug=False, use_reloader=False)


def wait_for_flask(timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def main():
    # 后台启动 UDP 发现监听
    threading.Thread(target=discovery_listener, daemon=True).start()

    # 后台启动 Flask
    threading.Thread(target=run_flask, daemon=True).start()

    if not wait_for_flask():
        raise RuntimeError(f"Flask 未能在 {PORT} 端口启动")

    webview.create_window(
        "NetBox - 个人局域网工具箱",
        f"http://127.0.0.1:{PORT}/",
        width=1080,
        height=780,
        min_size=(700, 520),
    )
    webview.start()


if __name__ == "__main__":
    main()