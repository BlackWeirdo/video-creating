"""Lists Python functions/methods longer than a threshold (default 120 lines).

Usage: python -I -X utf8 longfuncs.py <src_dir> [max_lines] [path_filter ...]
"""
import ast
import os
import sys

root = sys.argv[1]
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 120
filters = sys.argv[3:]
rows = []
for d, _, files in os.walk(root):
    if "pycache" in d:
        continue
    for f in files:
        if not f.endswith(".py"):
            continue
        p = os.path.join(d, f)
        rel = os.path.relpath(p, root).replace("\\", "/")
        if filters and not any(rel.startswith(x) for x in filters):
            continue
        tree = ast.parse(open(p, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                n = (node.end_lineno or node.lineno) - node.lineno + 1
                if n > limit:
                    rows.append((n, rel, node.lineno, node.name))
for n, rel, ln, name in sorted(rows, reverse=True):
    print(f"{n:5d}  {rel}:{ln}  {name}")
print(f"functions over {limit} lines: {len(rows)}")
