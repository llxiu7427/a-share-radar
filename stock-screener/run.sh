#!/bin/bash
# 启动 A股策略选股器
cd "$(dirname "$0")"
exec .venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8790
