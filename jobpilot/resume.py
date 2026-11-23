"""Resume handling: read base resumes, apply tailoring edits, render PDFs.

.docx  - the agent never touches Word XML. It reads a numbered dump of paragraphs
         (`jobpilot resume dump`) and writes resume_edits.json; code applies the edits while
         keeping each paragraph's original formatting.
.tex   - the agent edits a copy (resume.tex) directly; code compiles it with Tectonic.
PDFs   - docx -> Word (docx2pdf) or LibreOffice; HTML (cover letters) -> Playwright Chromium.
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import paths

EDITABLE = (".docx", ".tex")


# ---- base resumes --------------------------------------------------------------------------
def base_resumes() -> list[dict]:
    """Resumes from profile/resumes/index.yaml (ranked), else every resume in the folder."""
    from .config import load_yaml
    idx = load_yaml(paths.RESUMES / "index.yaml", []) or []
    items = []
    listed = set()
    for i, r in enumerate(idx):
        f = paths.RESUMES / r["file"]
        listed.add(f.name)
        items.append({"file": r["file"], "rank": r.get("rank", i + 1), "use_for": r.get("use_for", []),
                      "notes": r.get("notes", ""), "exists": f.exists(), "editable": f.suffix.lower() in EDITABLE})
    for f in sorted(paths.RESUMES.glob("*")):
        if f.suffix.lower() in (".docx", ".tex", ".pdf") and f.name not in listed:
            items.append({"file": f.name, "rank": len(items) + 1, "use_for": [], "notes": "", "exists": True,
                          "editable": f.suffix.lower() in EDITABLE})
    return sorted(items, key=lambda r: r["rank"])


# ---- docx ----------------------------------------------------------------------------------
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _paragraph_elements(doc):
    return [p for p in doc.element.body.iter(f"{W}p")]


def _p_text(p) -> str:
    return "".join(t.text or "" for t in p.iter(f"{W}t"))


def dump_docx(path: Path) -> list[dict]:
    from docx import Document
    doc = Document(str(path))
    out = []
    for i, p in enumerate(_paragraph_elements(doc)):
        txt = _p_text(p)
        if txt.strip():
            style = p.find(f"{W}pPr/{W}pStyle")
            out.append({"id": f"p{i}", "text": txt, "style": style.get(f"{W}val") if style is not None else ""})
    return out


def _set_text(p, text: str) -> None:
    """Replace a paragraph's text, keeping the formatting of its first text run."""
    runs = [r for r in p.iter(f"{W}r") if r.find(f"{W}t") is not None]
    if not runs:
        return
    first = runs[0]
    ts = first.findall(f"{W}t")
    ts[0].text = text
    ts[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    for t in ts[1:]:
        first.remove(t)
    for r in runs[1:]:
        parent = r.getparent()
        if parent is not None:
            parent.remove(r)


def apply_docx_edits(src: Path, edits: dict, dst: Path) -> list[str]:
    """edits = {"replace": {"p12": "text"}, "delete": ["p20"], "insert_after": {"p15": ["new bullet", ...]},
                "move_after": {"p30": "p18"}}  -- ids come from dump_docx(src). Returns warnings."""
    from docx import Document
    doc = Document(str(src))
    els = _paragraph_elements(doc)
    by_id = {f"p{i}": p for i, p in enumerate(els)}
    warn = []

    def get(pid):
        if pid not in by_id:
            warn.append(f"unknown paragraph id {pid}")
        return by_id.get(pid)

    for pid, text in (edits.get("replace") or {}).items():
        p = get(pid)
        if p is not None:
            _set_text(p, text)
    for pid, new_texts in (edits.get("insert_after") or {}).items():
        p = get(pid)
        if p is None:
            continue
        anchor = p
        for t in ([new_texts] if isinstance(new_texts, str) else new_texts):
            clone = copy.deepcopy(p)
            _set_text(clone, t)
            anchor.addnext(clone)
            anchor = clone
    for pid, after in (edits.get("move_after") or {}).items():
        p, a = get(pid), get(after)
        if p is not None and a is not None:
            a.addnext(p)
    for pid in edits.get("delete") or []:
        p = get(pid)
        if p is not None and p.getparent() is not None:
            p.getparent().remove(p)
    doc.save(str(dst))
    return warn


def docx_text(path: Path) -> str:
    return "\n".join(x["text"] for x in dump_docx(path))


# ---- PDF rendering ---------------------------------------------------------------------------
def _soffice() -> str | None:
    for c in ("soffice", "libreoffice"):
        if shutil.which(c):
            return shutil.which(c)
    for c in (r"C:\Program Files\LibreOffice\program\soffice.exe", r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
              "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if Path(c).exists():
            return c
    return None


def has_word() -> bool:
    if sys.platform == "win32":
        try:
            import winreg
            winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application")
            return True
        except OSError:
            return False
    return sys.platform == "darwin" and Path("/Applications/Microsoft Word.app").exists()


class _ConverterLock:
    """Word/LibreOffice break when several agents convert at once: serialize across processes."""
    def __init__(self, timeout: float = 300):
        self.path = paths.CACHE / "converter.lock"
        self.timeout = timeout

    def __enter__(self):
        import time
        paths.CACHE.mkdir(parents=True, exist_ok=True)
        start = time.time()
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                try:  # stale lock from a crashed process
                    if time.time() - self.path.stat().st_mtime > 240:
                        self.path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.time() - start > self.timeout:
                    raise RuntimeError("timed out waiting for the PDF converter")
                time.sleep(0.5)

    def __exit__(self, *a):
        os.close(self.fd)
        self.path.unlink(missing_ok=True)


def docx_to_pdf(src: Path, dst: Path) -> None:
    last = None
    for _ in range(2):  # one retry: Word automation is occasionally flaky
        try:
            with _ConverterLock():
                return _docx_to_pdf(src, dst)
        except RuntimeError as e:
            last = e
    raise last


def _docx_to_pdf(src: Path, dst: Path) -> None:
    dst.unlink(missing_ok=True)
    if has_word():
        # run in a child process: Word automation can hang, a timeout keeps the pipeline alive
        code = ("import sys; from docx2pdf import convert; convert(sys.argv[1], sys.argv[2])")
        try:
            subprocess.run([sys.executable, "-c", code, str(src), str(dst)], timeout=120,
                           capture_output=True, text=True)
        except subprocess.TimeoutExpired:
            pass
        if dst.exists():
            return
    so = _soffice()
    if so:
        subprocess.run([so, "--headless", "--convert-to", "pdf", "--outdir", str(dst.parent), str(src)],
                       timeout=180, capture_output=True)
        produced = dst.parent / (src.stem + ".pdf")
        if produced.exists() and produced != dst:
            produced.replace(dst)
        if dst.exists():
            return
    raise RuntimeError("Could not convert .docx to PDF: install Microsoft Word or LibreOffice (run setup again).")


def tectonic() -> str | None:
    local = paths.ROOT / ".tools" / ("tectonic.exe" if sys.platform == "win32" else "tectonic")
    if local.exists():
        return str(local)
    return shutil.which("tectonic")


def tex_to_pdf(src: Path, dst: Path) -> None:
    exe = tectonic()
    if not exe:
        raise RuntimeError("LaTeX resume found but Tectonic isn't installed. Run setup with LaTeX support.")
    # resumes often \input files or use a .cls next to them: compile from the base resumes folder
    r = subprocess.run([exe, "--outdir", str(dst.parent), "-Z", f"search-path={paths.RESUMES}", str(src)],
                       capture_output=True, text=True, timeout=300)
    produced = dst.parent / (src.stem + ".pdf")
    if r.returncode != 0 or not produced.exists():
        raise RuntimeError("LaTeX compile failed:\n" + (r.stderr or r.stdout)[-2500:])
    if produced != dst:
        produced.replace(dst)


def html_to_pdf(html: str, dst: Path) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page()
        pg.set_content(html, wait_until="load")
        pg.pdf(path=str(dst), format="A4", margin={"top": "22mm", "bottom": "20mm", "left": "22mm", "right": "22mm"})
        b.close()


def pdf_pages(path: Path) -> int:
    from pypdf import PdfReader
    return len(PdfReader(str(path)).pages)


def pdf_text(path: Path) -> str:
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)


def base_page_count(name: str) -> int:
    """Page count of a base resume (cached) - tailored versions must not get longer."""
    cache = paths.CACHE / "base_pages.json"
    data = json.loads(cache.read_text()) if cache.exists() else {}
    src = paths.RESUMES / name
    key = f"{name}:{int(src.stat().st_mtime)}"
    if key in data:
        return data[key]
    paths.CACHE.mkdir(parents=True, exist_ok=True)
    out = paths.CACHE / (Path(name).stem + ".base.pdf")
    if src.suffix.lower() == ".pdf":
        n = pdf_pages(src)
    else:
        (docx_to_pdf if src.suffix.lower() == ".docx" else tex_to_pdf)(src, out)
        n = pdf_pages(out)
    data[key] = n
    cache.write_text(json.dumps(data))
    return n


LETTER_CSS = """
body{font-family:Calibri,'Segoe UI',Arial,sans-serif;font-size:11pt;line-height:1.45;color:#111}
p{margin:0 0 10pt} h1,h2,h3{font-size:12pt;margin:0 0 8pt}
"""


def markdown_to_pdf(md_text: str, dst: Path) -> None:
    import markdown
    body = markdown.markdown(md_text)
    html_to_pdf(f"<!doctype html><html><head><meta charset='utf-8'><style>{LETTER_CSS}</style></head><body>{body}</body></html>", dst)


def text_of(path: Path) -> str:
    s = path.suffix.lower()
    if s == ".docx":
        return docx_text(path)
    if s == ".pdf":
        return pdf_text(path)
    return path.read_text(encoding="utf-8", errors="replace")


def main_dump(path: str) -> None:
    p = Path(path)
    if not p.is_absolute():
        cand = paths.RESUMES / path
        p = cand if cand.exists() else p
    if p.suffix.lower() == ".docx":
        for row in dump_docx(p):
            print(f"{row['id']}\t[{row['style'] or '-'}]\t{row['text']}")
    else:
        print(text_of(p))
