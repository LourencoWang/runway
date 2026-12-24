# Saves whatever is in results/ of this run to the data branch
mkdir -p /tmp/out; cp -r agent_out/* /tmp/out/ 2>/dev/null || exit 0
rm -rf /tmp/data; git init -q /tmp/data; cd /tmp/data; git remote add origin "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"
if git fetch -q --depth 1 origin agent-site-data 2>/dev/null; then git checkout -q -B agent-site-data FETCH_HEAD; else git checkout -q --orphan agent-site-data; fi
cp -r /tmp/out/* .; git add -A; git config user.name Claude; git config user.email noreply@anthropic.com
git commit -qm "Test output $(date -u +%FT%H:%M) $1" && git push -q origin agent-site-data; true
