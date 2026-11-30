#!/usr/bin/env bash
# Stoppar videofiler, signerade nedladdningslänkar och nyckelliknande strängar i git.
# Kör lokalt före commit:  .github/scripts/check_forbidden.sh
# Skriptet själv innehåller mönstren och undantas därför från innehållskontrollen.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
self=".github/scripts/check_forbidden.sh"
fail=0

videos=$(git ls-files -- '*.mp4' '*.MP4' '*.mov' '*.MOV' '*.m4v' '*.mkv' '*.ts' || true)
if [ -n "$videos" ]; then
  echo "::error::Videofiler får inte checkas in:"
  echo "$videos"
  fail=1
fi

patterns=(
  'signature=[A-Za-z0-9%_.~-]{16,}'         # signerade nedladdningslänkar (med värde)
  'download\?s=[A-Za-z0-9%_.~-]{6,}'        # delningslänkar för nedladdning (med värde)
  'AIza[0-9A-Za-z_-]{35}'                   # Google API-nyckel
  'gh[pousr]_[A-Za-z0-9]{36}'               # GitHub-token
  'github_pat_[A-Za-z0-9_]{20,}'            # GitHub fine-grained token
  '-----BEGIN [A-Z ]*PRIVATE KEY-----'      # privat nyckel
  'xox[baprs]-[A-Za-z0-9-]{10,}'            # Slack-token
)
files=$(git ls-files -z | tr '\0' '\n' | grep -vxF "$self" || true)
if [ -n "$files" ]; then
  for p in "${patterns[@]}"; do
    hits=$(printf '%s\n' "$files" | tr '\n' '\0' | xargs -0 grep -nIE -e "$p" -- 2>/dev/null || true)
    if [ -n "$hits" ]; then
      echo "::error::Förbjuden sträng (mönster: $p):"
      echo "$hits" | cut -c1-200
      fail=1
    fi
  done
fi

if [ "$fail" -ne 0 ]; then
  echo "Ta bort filen eller strängen ur commiten. Hemligheter hör hemma i GitHub Secrets eller lokalt utanför git."
  exit 1
fi
echo "OK: inga videofiler, länkar eller nyckelliknande strängar."
