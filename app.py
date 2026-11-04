from datetime import datetime
from pathlib import Path
from uuid import uuid4
import hashlib
import io
import json
import socket
import threading
import time

import qrcode
import qrcode.image.svg
from flask import (
    Flask,
    abort,
    jsonify,
    render_template,
    request,
    send_from_directory,
)
from werkzeug.utils import secure_filename


BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

META_FILE = UPLOAD_DIR / ".meta.json"
META_LOCK = threading.Lock()

PORT = 5000
DISCOVERY_PORT = 50505
DISCOVERY_REQUEST = "NETBOX_DISCOVER_V1"
DISCOVERY_REPLY = "NETBOX_REPLY_V1"

app = Flask(__name__)


# ---------- 通用工具 ----------

def get_lan_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        sock.close()


def make_qr_svg(text):
    image = qrcode.make(
        text,
        image_factory=qrcode.image.svg.SvgPathImage,
        box_size=10,
        border=2,
    )
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode("utf-8")


def human_size(num_bytes):
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def load_meta():
    if META_FILE.is_file():
        try:
            return json.loads(META_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def save_meta(meta):
    META_FILE.write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def sha256_of_file(path, chunk_size=1024 * 1024):
    digest = hashlib.sha256()
    with open(path, "rb") as fp:
        while True:
            chunk = fp.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def save_with_hash(file_stream, dest, chunk_size=1024 * 1024):
    digest = hashlib.sha256()
    with open(dest, "wb") as out:
        while True:
            chunk = file_stream.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
            out.write(chunk)
    return digest.hexdigest()


def list_uploaded_files():
    meta = load_meta()
    items = []
    for path in UPLOAD_DIR.iterdir():
        if not path.is_file() or path.name.startswith("."):
            continue

        stat = path.stat()
        display_name = path.name.split("_", 1)[-1] if "_" in path.name else path.name
        record = meta.get(path.name, {})
        sha = record.get("sha256", "")
        speed = record.get("upload_speed_mbps")

        items.append({
            "saved_name": path.name,
            "display_name": display_name,
            "size": human_size(stat.st_size),
            "size_bytes": stat.st_size,
            "mtime": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "mtime_ts": stat.st_mtime,
            "sha256": sha,
            "sha256_short": f"{sha[:16]}…" if sha else "—",
            "upload_speed_mbps": speed,
            "upload_speed_text": f"{speed:.2f} MB/s" if speed is not None else "—",
        })

    items.sort(key=lambda item: item["mtime_ts"], reverse=True)

    speeds = [item["upload_speed_mbps"] for item in items if item["upload_speed_mbps"] is not None]
    max_speed = max(speeds) if speeds else 0.0
    for item in items:
        speed = item["upload_speed_mbps"]
        item["speed_percent"] = round(speed / max_speed * 100, 1) if speed and max_speed > 0 else 0

    return items


def render_index(**kwargs):
    lan_ip = get_lan_ip()
    access_url = f"http://{lan_ip}:{PORT}/"
    qr_svg = make_qr_svg(access_url)
    return render_template(
        "index.html",
        access_url=access_url,
        qr_svg=qr_svg,
        **kwargs,
    )


# ---------- 文件上传 / 列表 / 下载 / 校验 ----------

@app.route("/")
def index():
    return render_index()


@app.route("/upload", methods=["POST"])
def upload():
    files = [f for f in request.files.getlist("file") if f and f.filename]

    if not files:
        return jsonify({"ok": False, "error": "请先选择至少一个文件"}), 400

    results = []
    total_bytes = 0
    total_start = time.perf_counter()

    for file in files:
        original_name = file.filename.replace("\\", "/").split("/")[-1].strip()

        if not original_name:
            results.append({
                "ok": False,
                "original_name": file.filename,
                "error": "文件名无效",
            })
            continue

        suffix = Path(original_name).suffix.lower()
        stem = secure_filename(Path(original_name).stem) or "file"
        saved_name = f"{uuid4().hex[:8]}_{stem}{suffix}"

        save_path = UPLOAD_DIR / saved_name

        start = time.perf_counter()
        digest = save_with_hash(file.stream, save_path)
        elapsed = time.perf_counter() - start

        size = save_path.stat().st_size
        total_bytes += size

        speed_mbps = (size / (1024 * 1024)) / elapsed if elapsed > 0 else 0.0

        with META_LOCK:
            meta = load_meta()
            meta[saved_name] = {
                "original_name": original_name,
                "sha256": digest,
                "size": size,
                "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "upload_speed_mbps": round(speed_mbps, 2),
                "upload_elapsed_ms": round(elapsed * 1000, 1),
            }
            save_meta(meta)

        results.append({
            "ok": True,
            "original_name": original_name,
            "saved_name": saved_name,
            "size": human_size(size),
            "size_bytes": size,
            "sha256": digest,
            "sha256_short": f"{digest[:16]}…",
            "elapsed_ms": round(elapsed * 1000, 1),
            "speed_mbps": round(speed_mbps, 2),
        })

    total_elapsed = time.perf_counter() - total_start
    total_speed = (total_bytes / (1024 * 1024)) / total_elapsed if total_elapsed > 0 else 0.0

    return jsonify({
        "ok": True,
        "files": results,
        "count": len(results),
        "ok_count": sum(1 for r in results if r["ok"]),
        "total_bytes": total_bytes,
        "total_size": human_size(total_bytes),
        "total_elapsed_ms": round(total_elapsed * 1000, 1),
        "total_speed_mbps": round(total_speed, 2),
    })


@app.route("/files")
def files():
    items = list_uploaded_files()
    speeds = [i["upload_speed_mbps"] for i in items if i["upload_speed_mbps"] is not None]
    summary = {
        "count": len(items),
        "total_size": human_size(sum(i["size_bytes"] for i in items)),
        "avg_speed": f"{sum(speeds)/len(speeds):.2f} MB/s" if speeds else "—",
        "max_speed": f"{max(speeds):.2f} MB/s" if speeds else "—",
    }
    return render_template("files.html", files=items, summary=summary)


@app.route("/download/<path:name>")
def download(name):
    root = UPLOAD_DIR.resolve()
    target = (UPLOAD_DIR / name).resolve()

    try:
        target.relative_to(root)
    except ValueError:
        abort(404)

    if not target.is_file():
        abort(404)

    return send_from_directory(root, target.name, as_attachment=True)


@app.route("/api/verify/<path:name>")
def api_verify(name):
    root = UPLOAD_DIR.resolve()
    target = (UPLOAD_DIR / name).resolve()

    try:
        target.relative_to(root)
    except ValueError:
        return jsonify({"ok": False, "error": "非法路径"}), 400

    if not target.is_file():
        return jsonify({"ok": False, "error": "文件不存在"}), 404

    current = sha256_of_file(target)

    with META_LOCK:
        record = load_meta().get(name)

    if not record:
        return jsonify({
            "ok": True,
            "name": name,
            "current": current,
            "recorded": None,
            "match": None,
            "message": "该文件没有上传时的哈希记录",
        })

    recorded = record.get("sha256")
    match = (recorded == current)

    return jsonify({
        "ok": True,
        "name": name,
        "current": current,
        "recorded": recorded,
        "match": match,
        "message": "哈希一致，文件完整" if match else "哈希不一致，文件可能被修改",
    })


# ---------- 网络诊断 ----------

def get_local_info():
    hostname = socket.gethostname()
    addresses = []
    try:
        for info in socket.getaddrinfo(hostname, None):
            addr = info[4][0]
            if addr not in addresses:
                addresses.append(addr)
    except OSError:
        pass

    lan_ip = get_lan_ip()
    return {
        "hostname": hostname,
        "lan_ip": lan_ip,
        "addresses": addresses,
        "access_url": f"http://{lan_ip}:{PORT}/",
    }


def diagnose_dns(host):
    start = time.perf_counter()
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return {
            "ok": True,
            "action": "dns",
            "success": False,
            "message": f"DNS 解析失败：{exc}",
        }

    elapsed = (time.perf_counter() - start) * 1000
    addresses = sorted({info[4][0] for info in infos})
    return {
        "ok": True,
        "action": "dns",
        "success": True,
        "addresses": addresses,
        "elapsed_ms": round(elapsed, 2),
        "message": f"{host} 解析到 {len(addresses)} 个地址",
    }


def diagnose_port(host, port, timeout=3):
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            elapsed = (time.perf_counter() - start) * 1000
            return {
                "ok": True,
                "action": "port",
                "success": True,
                "open": True,
                "elapsed_ms": round(elapsed, 2),
                "message": f"TCP {host}:{port} 可连接",
            }
    except socket.timeout:
        return {
            "ok": True,
            "action": "port",
            "success": True,
            "open": False,
            "message": f"TCP {host}:{port} 连接超时（{timeout} 秒）",
        }
    except ConnectionRefusedError:
        return {
            "ok": True,
            "action": "port",
            "success": True,
            "open": False,
            "message": f"TCP {host}:{port} 被拒绝，端口可能关闭",
        }
    except OSError as exc:
        return {
            "ok": True,
            "action": "port",
            "success": True,
            "open": False,
            "message": f"连接失败：{exc}",
        }


def diagnose_latency(host, port, attempts=3, timeout=2):
    samples = []
    for _ in range(attempts):
        start = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                samples.append(round((time.perf_counter() - start) * 1000, 2))
        except OSError:
            samples.append(None)

    valid = [s for s in samples if s is not None]
    if not valid:
        return {
            "ok": True,
            "action": "latency",
            "success": False,
            "samples": samples,
            "message": f"无法连接 {host}:{port}，延迟测试失败",
        }

    return {
        "ok": True,
        "action": "latency",
        "success": True,
        "samples": samples,
        "min_ms": min(valid),
        "max_ms": max(valid),
        "avg_ms": round(sum(valid) / len(valid), 2),
        "loss_percent": round((attempts - len(valid)) / attempts * 100, 1),
        "message": f"TCP {host}:{port} 延迟测试完成",
    }


@app.route("/diagnostics")
def diagnostics():
    return render_template("diagnostics.html", local=get_local_info())


@app.route("/api/diagnose", methods=["POST"])
def api_diagnose():
    payload = request.get_json(silent=True) or {}
    action = payload.get("action", "")
    host = str(payload.get("host", "")).strip()
    port_raw = payload.get("port", 80)

    if not host:
        return jsonify({"ok": False, "error": "请输入目标地址或域名"}), 400

    if action == "dns":
        return jsonify(diagnose_dns(host))

    try:
        port = int(port_raw)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "端口必须是整数"}), 400

    if not 1 <= port <= 65535:
        return jsonify({"ok": False, "error": "端口范围是 1-65535"}), 400

    if action == "port":
        return jsonify(diagnose_port(host, port))

    if action == "latency":
        return jsonify(diagnose_latency(host, port))

    return jsonify({"ok": False, "error": "未知操作"}), 400


# ---------- UDP 局域网设备发现 ----------

def discovery_listener():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("0.0.0.0", DISCOVERY_PORT))
    except OSError as exc:
        print(f"[discovery] UDP 监听失败：{exc}")
        return

    print(f"[discovery] UDP 发现监听已启动，端口 {DISCOVERY_PORT}")

    while True:
        try:
            data, addr = sock.recvfrom(2048)
        except OSError:
            break

        text = data.decode("utf-8", errors="ignore").strip()
        if text != DISCOVERY_REQUEST:
            continue

        reply = "|".join([
            DISCOVERY_REPLY,
            socket.gethostname(),
            get_lan_ip(),
            str(PORT),
        ])

        try:
            sock.sendto(reply.encode("utf-8"), addr)
        except OSError:
            pass


def scan_netbox_devices(timeout=2.5):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.4)
    sock.bind(("", 0))

    targets = {"255.255.255.255"}
    lan_ip = get_lan_ip()
    if lan_ip and not lan_ip.startswith("127."):
        parts = lan_ip.split(".")
        if len(parts) == 4:
            targets.add(f"{parts[0]}.{parts[1]}.{parts[2]}.255")

    payload = DISCOVERY_REQUEST.encode("utf-8")
    for target in targets:
        try:
            sock.sendto(payload, (target, DISCOVERY_PORT))
        except OSError:
            pass

    devices = {}
    end = time.time() + timeout

    while time.time() < end:
        try:
            data, addr = sock.recvfrom(2048)
        except socket.timeout:
            continue
        except OSError:
            break

        text = data.decode("utf-8", errors="ignore").strip()
        parts = text.split("|")
        if len(parts) < 4 or parts[0] != DISCOVERY_REPLY:
            continue

        _, hostname, service_ip, service_port = parts[:4]
        ip = addr[0]
        devices[ip] = {
            "ip": ip,
            "hostname": hostname,
            "service_ip": service_ip,
            "port": service_port,
            "url": f"http://{ip}:{service_port}/",
        }

    sock.close()
    return list(devices.values())


@app.route("/api/discover")
def api_discover():
    try:
        devices = scan_netbox_devices()
        return jsonify({"ok": True, "devices": devices, "count": len(devices)})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


if __name__ == "__main__":
    listener = threading.Thread(target=discovery_listener, daemon=True)
    listener.start()
    app.run(host="0.0.0.0", port=PORT, debug=False)