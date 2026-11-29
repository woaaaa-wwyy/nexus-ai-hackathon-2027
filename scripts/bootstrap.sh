#!/usr/bin/env bash
# 本地环境初始化：技术栈确定后往里加
set -euo pipefail
echo "== 检查基础工具 =="
command -v git >/dev/null || { echo "缺 git"; exit 1; }
git --version
echo
echo "== 准备 .env =="
[ -f .env ] || { cp -n .env.example .env 2>/dev/null && echo "已从 .env.example 生成 .env" || echo "还没有 .env.example"; }
echo
echo "== 完成 =="
