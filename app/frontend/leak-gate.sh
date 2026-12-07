#!/bin/sh
# DIH-10 leak gate (execution-plan section 4.4): the v2 UI port must carry no
# Eswatini brand literals in user-visible code. Fails CI on a hardcoded
# `#3E5EB9` brand hex or an `Eswatini`/`Inkhundla`/`Tinkhundla` string in
# src — except the allow-listed homes:
#   - src/static/config.js   (THEME_PRESETS Ocean-Blue + ADMIN_LABEL_DEFAULT)
#   - src/static/tokens.js   (default token ramp)
#   - *.test.js / __tests__/  (fixtures)
#   - comment lines (// , * , /*)
set -e

MATCHES=$(grep -rnE "#3E5EB9|Eswatini|Inkhundla|Tinkhundla" src \
  --include="*.js" --include="*.jsx" 2>/dev/null \
  | grep -vE "src/static/config\.js:|src/static/tokens\.js:|\.test\.js:|/__tests__/" \
  | grep -vE ":[0-9]+:[[:space:]]*(//|\*|/\*)" || true)

if [ -n "$MATCHES" ]; then
  echo "❌ Leak gate failed — Eswatini brand literal in user-visible code:"
  echo "$MATCHES"
  echo ""
  echo "Use var(--primary-*) / useAdminLabel() instead; allow-listed homes are"
  echo "static/config.js, static/tokens.js, tests, and comments."
  exit 1
fi

echo "✅ Leak gate clean"
