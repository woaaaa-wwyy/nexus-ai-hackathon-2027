#!/usr/bin/env bash
# 文档卫生检查（CI 与本地共用）
# 用法: bash scripts/ci/check-docs.sh
set -uo pipefail
fail=0
say() { printf '  %s %s\n' "$1" "$2"; }

echo "[1/6] 密钥文件"
if git ls-files | grep -qxE '\.env|.*/\.env'; then say FAIL '仓库里存在 .env'; fail=1; else say ok '.env 未入库'; fi

echo "[2/6] 大文件（>20MB）"
big=$(git ls-files -z | xargs -0 -r du -k 2>/dev/null | awk '$1 > 20480 {print $2}')
if [ -n "$big" ]; then say FAIL "超过 20MB: $big"; fail=1; else say ok '无超大文件'; fi

echo "[3/6] Markdown 相对链接"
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

echo "[4/6] 文件末尾换行"
bad=0
while IFS= read -r f; do
  [ -s "$f" ] || continue
  [ "$(tail -c 1 "$f" | od -An -c | tr -d ' \n')" = '\n' ] || { say FAIL "缺少换行: $f"; bad=$((bad+1)); }
done <<< "$(git ls-files '*.md' '*.yml' '*.sh')"
[ "$bad" -eq 0 ] && say ok '全部以换行结尾'
[ "$bad" -gt 0 ] && fail=1

echo "[5/6] 隐私（公开仓库不写真人姓名 / 邮箱 / 手机号）"
text=$(git ls-files '*.md' '*.yml' '*.yaml' '*.sh' '*.json' | tr '\n' '\0' | xargs -0 -r grep -nIE '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|(^|[^0-9])1[3-9][0-9]{9}([^0-9]|$)' 2>/dev/null | grep -v '@users\.noreply\.github\.com' || true)
if [ -n "$text" ]; then
  say FAIL '发现疑似邮箱/手机号：'
  printf '%s\n' "$text" | sed 's/^/      /'
  fail=1
else
  say ok '无邮箱 / 手机号'
fi
if grep -q 'GitHub handle' CONTRIBUTING.md 2>/dev/null; then say ok '联系规则已写明用 GitHub handle'; else say FAIL 'CONTRIBUTING 缺少「用 GitHub handle 联系」的约定'; fail=1; fi

echo "[6/6] 密钥特征（token / 私钥不许进仓库）"
pat='gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY'
secret=$(git ls-files -z | xargs -0 -r grep -nIE "$pat" 2>/dev/null | grep -v '^scripts/ci/check-docs.sh:' || true)
if [ -n "$secret" ]; then
  say FAIL '发现疑似密钥：'
  printf '%s\n' "$secret" | sed -E 's/(gh[pousr]_|github_pat_|sk-|AKIA)[A-Za-z0-9_]{6,}/\1<REDACTED>/g' | sed 's/^/      /'
  fail=1
else
  say ok '无 token / 私钥'
fi

echo
[ "$fail" -eq 0 ] && echo "文档检查通过" || { echo "文档检查失败"; exit 1; }
