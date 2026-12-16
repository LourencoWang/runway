# Prospective log, step 3: seal each new log file so it can't be changed later without it showing.
# prospective/chain.txt gets one line per log file: date, file name, the file's SHA-256, and the SHA-256 of the line before
# (so changing any old file or line breaks every line after it). The workflow then timestamps the new log files and the chain
# with OpenTimestamps (independent public timestamp servers), and the commit itself is dated by GitHub.
# Usage: python prospective/seal.py            (also: python prospective/seal.py --verify, which re-checks every line)
import glob, hashlib, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); CHAIN = f"{HERE}/chain.txt"
sha = lambda b: hashlib.sha256(b).hexdigest()
lines = open(CHAIN).read().splitlines() if os.path.exists(CHAIN) else []
body = [l for l in lines if l and not l.startswith("#")]
if "--verify" in sys.argv:
    prev, bad = "0" * 64, []
    for l in body:
        day, name, fh, ph = l.split()
        if ph != prev: bad.append(f"{name}: link to the line before is wrong")
        if sha(open(f"{HERE}/log/{name}", "rb").read()) != fh: bad.append(f"{name}: file changed since it was sealed")
        prev = sha(l.encode())
    print(f"chain OK: {len(body)} files" if not bad else "CHAIN BROKEN: " + "; ".join(bad)); sys.exit(1 if bad else 0)
sealed = {l.split()[1] for l in body}
prev = sha(body[-1].encode()) if body else "0" * 64
new = []
for p in sorted(glob.glob(f"{HERE}/log/*.jsonl")):
    name = os.path.basename(p)
    if name in sealed: continue
    line = f"{name[:10]} {name} {sha(open(p, 'rb').read())} {prev}"; new.append(line); prev = sha(line.encode())
if not lines: lines = ["# date  file  sha256(file)  sha256(previous line). Check with: python prospective/seal.py --verify"]
open(CHAIN, "w").write("\n".join(lines + new) + "\n")
print("sealed:", [l.split()[1] for l in new])
