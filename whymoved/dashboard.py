"""Local dashboard: serves the briefs directory over HTTP (stdlib only).

Regenerates index.html from ledger.jsonl on start, then serves the
directory. Read-only, localhost by default.
"""
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from .brief import render_index_html


def build_index(outdir):
    briefs = []
    ledger = os.path.join(outdir, "ledger.jsonl")
    if os.path.exists(ledger):
        with open(ledger, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    briefs.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    # newest first; link to the matching html file by symbol+mint+stamp
    html_files = sorted(
        (fn for fn in os.listdir(outdir) if fn.endswith(".html")
         and fn != "index.html"),
        reverse=True)
    for b in briefs:
        stem = f"{b['symbol'].lower()}-{b['mint'][:8]}"
        match = next((fn for fn in html_files if fn.startswith(stem)), None)
        b["file"] = match or "#"
    briefs.sort(key=lambda b: b.get("generated_at", ""), reverse=True)
    with open(os.path.join(outdir, "index.html"), "w",
              encoding="utf-8") as f:
        f.write(render_index_html(briefs[:20]))
    return len(briefs)


def serve(outdir, host="127.0.0.1", port=8000):
    os.makedirs(outdir, exist_ok=True)
    count = build_index(outdir)
    handler = partial(SimpleHTTPRequestHandler, directory=outdir)
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"WhyMoved dashboard: {count} brief(s) — "
          f"http://{host}:{port}/ (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
