set -e
mkdir -p agent_out work/archive
gh release download accounts-archive -p 'accounts-*' -D work/archive
python3 agent_test/list.py && cp candidates.json agent_out/
