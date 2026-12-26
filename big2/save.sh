# Adds a file or folder to the data branch: save.sh MESSAGE PATH. Used by the workflow only.
set -e
git config user.name "runway-data-bot"; git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
if git fetch -q origin "$DATA" 2>/dev/null; then git checkout -q -f -B "$DATA" FETCH_HEAD; else git checkout -q --orphan "$DATA"; git rm -rfq .; fi
cp -r "$2" .; git add "$(basename "$2")"; git commit -qm "Second big-company study: $1"; git push -q origin "$DATA"
