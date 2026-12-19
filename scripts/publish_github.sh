#!/usr/bin/env bash
# Publish yiway_tweaks to GitHub after authenticating via `gh auth login`.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! gh auth status >/dev/null 2>&1; then
  echo "Run: gh auth login (choose GitHub.com -> HTTPS -> Login with a web browser -> open in Vivaldi)"
  exit 1
fi

REPO_NAME="${1:-yiway_tweaks}"
GH_USER="$(gh api user -q .login)"
echo "Authenticated as: $GH_USER"

python3 scripts/build_elyx.py

# Update catalog.json owner automatically
python3 -c "
import json, pathlib
p = pathlib.Path('catalog.json')
d = json.loads(p.read_text(encoding='utf-8'))
d['repo']['owner'] = '$GH_USER'
d['repo']['name'] = '$REPO_NAME'
p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
"

git add -A
git commit -m "chore: update catalog for $GH_USER/$REPO_NAME" || true

if ! gh repo view "$GH_USER/$REPO_NAME" >/dev/null 2>&1; then
  gh repo create "$REPO_NAME" --public --source=. --remote=origin --push
else
  git remote set-url origin "https://github.com/$GH_USER/$REPO_NAME.git" 2>/dev/null || git remote add origin "https://github.com/$GH_USER/$REPO_NAME.git"
  git push -u origin main
fi

echo "Published: https://github.com/$GH_USER/$REPO_NAME"
