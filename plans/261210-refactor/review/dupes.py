import sys, os, re, hashlib, collections
root = sys.argv[1]; W = int(sys.argv[2]); exts = tuple(sys.argv[3].split(","))
files = []
for d, dn, fn in os.walk(root):
    if any(x in d for x in ("node_modules", "pycache", ".next")): continue
    for f in fn:
        if f.endswith(exts): files.append(os.path.join(d, f))
idx = collections.defaultdict(list); per_file_lines = {}
for p in files:
    try: lines = open(p, encoding="utf-8").read().splitlines()
    except Exception: continue
    norm = []
    for i, l in enumerate(lines):
        s = l.strip()
        if not s or s.startswith(("#", "//", "import ", "from ", '"""', "*")) or len(s) < 4: continue
        norm.append((i + 1, re.sub(r"\s+", " ", s)))
    per_file_lines[p] = len(lines)
    for k in range(len(norm) - W + 1):
        block = "\n".join(t for _, t in norm[k:k + W])
        h = hashlib.md5(block.encode()).hexdigest()
        idx[h].append((p, norm[k][0]))
dup_lines = collections.Counter(); pairs = collections.Counter()
for h, locs in idx.items():
    fs = {p for p, _ in locs}
    if len(locs) > 1:
        for p, ln in locs: dup_lines[p] += 1
        if len(fs) > 1:
            key = tuple(sorted(os.path.relpath(f, root) for f in fs))[:3]
            pairs[key] += 1
tot = sum(per_file_lines.values())
print("files", len(files), "lines", tot, "dup-window-starts", sum(dup_lines.values()))
print("== files with most duplicated windows")
for p, c in dup_lines.most_common(15): print(c, os.path.relpath(p, root))
print("== cross-file pairs")
for k, c in pairs.most_common(20): print(c, " | ".join(k))
