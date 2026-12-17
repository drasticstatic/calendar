"""The built page asks no other address for anything, and carries no join link, passcode, address or number."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import calgen  # noqa: E402

out = sys.argv[1] if len(sys.argv) > 1 else "dist"
probs = []
for dp, _, fs in os.walk(out):
    for f in fs:
        if not f.endswith((".html", ".json", ".css", ".js")):
            continue
        t = open(os.path.join(dp, f), encoding="utf-8").read()
        if f.endswith(".html"):
            if re.search(r'<(script|img|iframe|source|video|audio)[^>]+src="(https?:)?//', t):
                probs.append(f"{f}: loads something from another address")
            for tag in re.findall(r"<link [^>]+>", t):
                if re.search(r'rel="(stylesheet|icon|preload|preconnect)"', tag) and re.search(r'href="(https?:)?//', tag):
                    probs.append(f"{f}: loads a stylesheet or icon from another address")
        t = re.sub(r"<svg\b.*?</svg>", " ", t, flags=re.S)
        t = re.sub(r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?Z?)?|\d{8}(T\d{6}Z?)?|\b\d{12,13}\b", " ", t)
        for pat, what in calgen.DEFAULT_FORBID:
            if re.search(pat, t):
                probs.append(f"{f}: {what}")
print("\n".join(probs) if probs else f"check_built: {out} asks no other address and carries no join details")
sys.exit(1 if probs else 0)
