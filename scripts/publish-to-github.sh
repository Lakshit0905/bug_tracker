#!/usr/bin/env bash
# Publish the complete repository history (all branches and annotated tags) to an empty GitHub repository.
# Usage: scripts/publish-to-github.sh git@github.com:<you>/bugtrackr.git
# Then: GitHub → Settings → Collaborators → add the instructor; Settings → Branches → protect main and develop.
set -euo pipefail
url="${1:?usage: $0 <empty GitHub repo URL>}"
git remote get-url origin >/dev/null 2>&1 && git remote set-url origin "$url" || git remote add origin "$url"
git push -u origin main
git push origin develop 'refs/heads/feature/*:refs/heads/feature/*' 'refs/heads/release/*:refs/heads/release/*'
git push origin --tags
git ls-remote --heads --tags origin
