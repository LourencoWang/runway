pip install -q playwright && python -m playwright install --with-deps chromium >/dev/null 2>&1
mkdir -p agent_out
python -u agent_test/phase2.py
