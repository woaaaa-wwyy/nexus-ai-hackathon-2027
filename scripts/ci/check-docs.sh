#!/usr/bin/env bash
# 文档卫生检查（CI 与本地共用）
# 用法: bash scripts/ci/check-docs.sh
set -uo pipefail
fail=0
say() { printf '  %s %s\n' "$1" "$2"; }

echo "[1/4] 密钥文件"
if git ls-files | grep -qxE '\.env|.*/\.env'; then say FAIL '仓库里存在 .env'; fail=1; else say ok '.env 未入库'; fi

echo "[2/4] 大文件（>20MB）"
big=$(git ls-files -z | xargs -0 -r du -k 2>/dev/null | awk '$1 > 20480 {print $2}')
if [ -n "$big" ]; then say FAIL "超过 20MB: $big"; fail=1; else say ok '无超大文件'; fi

echo "[3/4] Markdown 相对链接"
n=0; miss=0
while IFS= read -r f; do
  dir=$(dirname "$f")
  while IFS= read -r link; do
    [ -z "$link" ] && continue
    case "$link" in http*|mailto:*|'#'*) continue;; esac
    n=$((n+1))
    rel=$(printf '%s' "$link" | sed -E 's/#.*$//')
    if [ ! -e "$dir/$rel" ]; then say FAIL "$f -> $link"; miss=$((miss+1)); fail=1; fi
  done <<< "$(grep -oE '\]\([^)[:space:]]+\)' "$f" 2>/dev/null | sed -E 's/^\]\(//; s/\)$//')"
done <<< "$(git ls-files '*.md')"
say ok "检查了 $n 个相对链接，$miss 个失效"

echo "[4/4] 文件末尾换行"
bad=0
while IFS= read -r f; do
  [ -s "$f" ] || continue
  [ "$(tail -c 1 "$f" | od -An -c | tr -d ' \n')" = '\n' ] || { say FAIL "缺少换行: $f"; bad=$((bad+1)); }
done <<< "$(git ls-files '*.md' '*.yml' '*.sh')"
[ "$bad" -eq 0 ] && say ok '全部以换行结尾'
[ "$bad" -gt 0 ] && fail=1

echo
[ "$fail" -eq 0 ] && echo "文档检查通过" || { echo "文档检查失败"; exit 1; }
