#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
    echo "未找到 python3，请先安装 Python 3。"
    exit 1
fi

echo "正在启动 NetBox..."
exec python3 start.py "$@"