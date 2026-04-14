#!/bin/bash
# Smart Copy Trading Bot 启动脚本

SMART_COPY_DIR="/root/smart-copy"
VENV_PYTHON="/root/.hermes/hermes-agent/venv/bin/python3"

cd "$SMART_COPY_DIR"

# 运行主程序
$VENV_PYTHON -m src.main "$@"
