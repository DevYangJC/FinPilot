#!/usr/bin/env bash
# FinPilot 三端同步推送：GitHub / GitCode / Gitee（以本地 main 为准，force 覆盖镜像）
#
# 用法：
#   GH_TOKEN=xxx GC_TOKEN=xxx GITEE_TOKEN=xxx ./scripts/push_all.sh
# 凭据只从环境变量读取，不写入仓库与 .git/config。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
BRANCH="${1:-main}"
LOCAL="main"

echo "==> GitHub (weed33834/FinPilot)"
if [ -n "${GH_TOKEN:-}" ]; then
  git push "https://x-access-token:${GH_TOKEN}@github.com/weed33834/FinPilot.git" "${LOCAL}:${BRANCH}" --force
else
  echo "   跳过：未设置 GH_TOKEN"
fi

echo "==> GitCode (badhope/FinPilot)"
if [ -n "${GC_TOKEN:-}" ]; then
  git push "https://oauth2:${GC_TOKEN}@gitcode.com/badhope/FinPilot.git" "${LOCAL}:${BRANCH}" --force
else
  echo "   跳过：未设置 GC_TOKEN"
fi

echo "==> Gitee (badhope/FinPilot)"
if [ -n "${GITEE_TOKEN:-}" ]; then
  git push "https://badhope:${GITEE_TOKEN}@gitee.com/badhope/FinPilot.git" "${LOCAL}:${BRANCH}" --force
else
  echo "   跳过：未设置 GITEE_TOKEN"
fi

echo "==> 全部完成"
