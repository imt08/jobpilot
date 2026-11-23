"""Local review page: http://127.0.0.1:8765  (only reachable from this computer).

Shows every job with its summary, tailored resume, cover letter and founder contacts, and lets the
user approve / apply themselves / dismiss, edit the cover letter, and track outcomes.
"""
from __future__ import annotations

import csv
import io
import json
import mimetypes
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from . import paths, store, usage

WEB = paths.ROOT / "jobpilot" / "web"
FILES = {"resume.pdf", "cover_letter.pdf", "resume.docx", "resume.tex", "jd.md", "summary.md", "log.md"}
DECISIONS = {store.APPROVED, store.SELF_APPLY, store.DISMISSED, store.APPLIED, store.INTERVIEW, store.OFFER,
             store.REJECTED, store.READY, store.NEEDS_YOU}
_lock = threading.Lock()


def _read(p, default=""):
    try:
        return p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return default


def job_payload(s: dict) -> dict:
    d = store.job_dir(s["id"])
    a = None
    if (d / "analysis.json").exists():
        try:
            a = json.loads(_read(d / "analysis.json"))
        except json.JSONDecodeError:
            pass
    return {**s, "analysis": a, "cover_letter": _read(d / "cover_letter.md"), "changes": _read(d / "changes.md"),
            "outreach_email": _read(d / "outreach_email.md"),
            "files": sorted(f for f in FILES if (d / f).exists())}


def status_payload() -> dict:
    jobs = store.all_jobs()
    counts: dict[str, int] = {}
    for j in jobs:
        counts[j["stage"]] = counts.get(j["stage"], 0) + 1
    from .config import preferences
    run = store.current_run()
    per_run = preferences()["limits"]["max_new_jobs_per_run"]
    return {"counts": counts, "total": len(jobs), "run": run, "estimate": usage.estimate(per_run)}


def export_csv() -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["company", "title", "stage", "flag", "fit", "location", "source", "posting", "apply_url",
                "discovered", "next_action", "next_action_date", "notes"])
    for s in store.all_jobs():
        w.writerow([s["company"], s["title"], s["stage"], s.get("flag") or "", s.get("fit") or "", s.get("location", ""),
                    s.get("source", ""), s["url"], s.get("apply_url", ""), s.get("discovered_at", "")[:10],
                    s.get("next_action", ""), s.get("next_action_date", ""), s.get("notes", "")])
    return buf.getvalue()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code: int, body: bytes | str, ctype="application/json", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def do_GET(self):
        u = urlparse(self.path)
        p = unquote(u.path)
        if p in ("/", "/index.html"):
            return self._send(200, _read(WEB / "review.html"), "text/html; charset=utf-8")
        if p == "/api/jobs":
            return self._json([job_payload(s) for s in store.all_jobs()])
        if p == "/api/status":
            return self._json(status_payload())
        if p == "/api/export":
            return self._send(200, export_csv(), "text/csv; charset=utf-8",
                              {"Content-Disposition": 'attachment; filename="job_tracker.csv"'})
        m = re.fullmatch(r"/files/([\w\-]+)/([\w.]+)", p)
        if m and m.group(2) in FILES:
            f = store.job_dir(m.group(1)) / m.group(2)
            if f.exists() and f.resolve().is_relative_to(paths.JOBS.resolve()):
                ctype = mimetypes.guess_type(f.name)[0] or "text/plain; charset=utf-8"
                if f.suffix in (".md", ".tex"):
                    ctype = "text/plain; charset=utf-8"
                return self._send(200, f.read_bytes(), ctype)
        self._send(404, '{"error":"not found"}')

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "bad json"}, 400)
        m = re.fullmatch(r"/api/jobs/([\w\-]+)/(decision|note|cover_letter)", p)
        if not m:
            return self._json({"error": "not found"}, 404)
        jid, what = m.groups()
        with _lock:
            try:
                s = store.load(jid)
            except SystemExit:
                return self._json({"error": "unknown job"}, 404)
            if what == "decision":
                dec = body.get("decision")
                if dec not in DECISIONS:
                    return self._json({"error": f"bad decision {dec}"}, 400)
                extra = {"decision": dec}
                if dec == store.APPLIED:
                    extra["applied_at"] = store.now()
                store.set_stage(s, dec, "set by user on review page", **extra)
            elif what == "note":
                for k in ("notes", "next_action", "next_action_date"):
                    if k in body:
                        s[k] = str(body[k])[:4000]
                store.save(s)
            elif what == "cover_letter":
                text = str(body.get("text", ""))
                d = store.job_dir(jid)
                (d / "cover_letter.md").write_text(text, encoding="utf-8")
                try:
                    from .resume import markdown_to_pdf
                    markdown_to_pdf(text, d / "cover_letter.pdf")
                except Exception as e:
                    return self._json({"ok": False, "error": f"saved, but PDF failed: {e}"})
                store.job_log(jid, "cover letter edited on review page")
            return self._json({"ok": True, "job": job_payload(store.load(jid))})


def serve(port: int = 8765, open_browser: bool = True) -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}"
    print(f"Review page running at {url}  (leave this running; close the window/terminal to stop)", flush=True)
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    srv.serve_forever()
