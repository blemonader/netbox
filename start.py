import argparse
import importlib.util
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
APP_FILE = BASE_DIR / "app.py"

REQUIRED = ["flask", "qrcode"]
PREFERRED_PORTS = [5000, 5001, 5002, 5003, 5004, 5005]


def ensure_python_version():
    if sys.version_info < (3, 8):
        print(f"需要 Python 3.8 或更高版本，当前是 {sys.version.split()[0]}")
        sys.exit(1)


def ensure_dependencies():
    missing = [name for name in REQUIRED if importlib.util.find_spec(name) is None]
    if not missing:
        return

    print(f"检测到缺少依赖：{', '.join(missing)}")
    print("正在尝试自动安装……")

    cmd = [sys.executable, "-m", "pip", "install", *missing]
    result = subprocess.run(cmd)

    if result.returncode != 0:
        print("依赖安装失败。请手动执行：")
        print(f"  {sys.executable} -m pip install {' '.join(missing)}")
        sys.exit(1)

    print("依赖安装完成。")


def is_port_free(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def pick_port(preferred):
    if preferred:
        if not is_port_free(preferred):
            print(f"端口 {preferred} 已被占用，请换一个端口。")
            sys.exit(1)
        return preferred

    for port in PREFERRED_PORTS:
        if is_port_free(port):
            return port

    print(f"{PREFERRED_PORTS[0]}-{PREFERRED_PORTS[-1]} 都被占用，请用 --port 指定端口。")
    sys.exit(1)


def open_browser_later(port, delay=1.5):
    def _open():
        time.sleep(delay)
        url = f"http://127.0.0.1:{port}/"
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=_open, daemon=True).start()


def main():
    parser = argparse.ArgumentParser(description="NetBox 启动器")
    parser.add_argument("--port", type=int, default=None, help="指定端口；不指定则从 5000 开始自动选空闲端口")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    ensure_python_version()
    ensure_dependencies()

    port = pick_port(args.port)
    os.environ["NETBOX_PORT"] = str(port)

    print("=" * 44)
    print(f"NetBox 即将启动，端口：{port}")
    print("首次启动如果弹出防火墙提示，请只允许专用网络。")
    print("手机访问请扫码，不要把端口开放到公网。")
    print("按 Ctrl+C 停止服务。")
    print("=" * 44)

    if not args.no_browser:
        open_browser_later(port)

    import runpy

    try:
        runpy.run_path(str(APP_FILE), run_name="__main__")
    except KeyboardInterrupt:
        print("\n已停止。")
    except Exception as exc:
        print(f"启动失败：{exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()