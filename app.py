from datetime import datetime
from pathlib import Path
from uuid import uuid4
import io
import socket

import qrcode
import qrcode.image.svg
from flask import (
    Flask,
    abort,
    render_template,
    request,
    send_from_directory,
)
from werkzeug.utils import secure_filename


BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

PORT = 5000
app = Flask(__name__)


def get_lan_ip():
    """自动获取本机局域网 IP，避免手动 ipconfig。"""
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
    """生成 SVG 二维码，直接嵌入网页，不依赖外部 CDN。"""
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


def list_uploaded_files():
    items = []
    for path in UPLOAD_DIR.iterdir():
        if not path.is_file():
            continue

        stat = path.stat()

        # 保存名形如 a1b2c3d4_report.pdf，展示时去掉随机前缀
        display_name = path.name.split("_", 1)[-1] if "_" in path.name else path.name

        items.append({
            "saved_name": path.name,
            "display_name": display_name,
            "size": human_size(stat.st_size),
            "mtime": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "mtime_ts": stat.st_mtime,
        })

    items.sort(key=lambda item: item["mtime_ts"], reverse=True)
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


@app.route("/")
def index():
    return render_index()


@app.route("/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return render_index(error="没有找到上传文件")

    file = request.files["file"]

    if file.filename == "":
        return render_index(error="请先选择一个文件")

    original_name = file.filename.replace("\\", "/").split("/")[-1].strip()

    if not original_name:
        return render_index(error="文件名无效")

    suffix = Path(original_name).suffix.lower()
    stem = secure_filename(Path(original_name).stem) or "file"
    saved_name = f"{uuid4().hex[:8]}_{stem}{suffix}"

    file.save(UPLOAD_DIR / saved_name)

    return render_index(
        success=f"文件上传成功：{original_name}",
        saved_name=saved_name,
    )


@app.route("/files")
def files():
    return render_template("files.html", files=list_uploaded_files())


@app.route("/download/<path:name>")
def download(name):
    root = UPLOAD_DIR.resolve()
    target = (UPLOAD_DIR / name).resolve()

    # 防止 ../ 路径穿越，只允许下载 uploads 目录内的文件
    try:
        target.relative_to(root)
    except ValueError:
        abort(404)

    if not target.is_file():
        abort(404)

    return send_from_directory(root, target.name, as_attachment=True)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=PORT,
        debug=False,
    )