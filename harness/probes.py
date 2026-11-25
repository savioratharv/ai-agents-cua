"""Read-only evidence from the VM for the done gate (router arms plan_stall_shadow and plan_stall_vmgate).

The screenshot-only gate (harness/decider.py) misses false "done" claims whose errors don't show on screen:
an unsaved file, wrong values in the saved file, a cell off-screen (README, `g4-gate60`). When Holo claims done,
VMProbe gathers a little state through OSWorld's own VM server and renders it as text for the decision model:
  - window titles (with the active one marked), status-bar text and open dialogs, from the accessibility tree;
  - the visible elements of the active window (role, name, text, value), from the same tree;
  - files under the home directory changed since the attempt started (VM clock, read at step 0);
  - the text of the newest changed documents (docx/xlsx/pptx, odt/ods/odp, plain text), copied off the VM and
    read here with the standard library.

Read-only: it only calls GET /accessibility, POST /file, and POST /execute with `date` and `find`.
Same probes for every task: it never sees the task config, so it cannot read `evaluator` fields.
Never raises: every failure is recorded in `errors`, and the gate still runs on whatever was collected.
"""

from __future__ import annotations

import io
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import PurePosixPath

import requests

ST = "{https://accessibility.ubuntu.example.org/ns/state}"
VAL = "{https://accessibility.ubuntu.example.org/ns/value}"
WINDOW_ROLES = {"frame", "dialog", "window", "alert", "file-chooser"}
DIALOG_ROLES = {"dialog", "alert", "file-chooser"}
LAYOUT_ROLES = {"filler", "panel", "scroll-pane", "layered-pane", "viewport", "split-pane", "unknown", "root-pane"}
DOC_EXT = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"}
TEXT_EXT = {".txt", ".csv", ".tsv", ".md", ".py", ".json", ".xml", ".html", ".htm", ".sh", ".js", ".css", ".yaml",
            ".yml", ".ini", ".conf", ".cfg", ".toml", ".tex", ".srt", ".log", ".java", ".c", ".cpp", ".h", ".rc"}
NOISE = ("/.cache/", "/Cache/", "/GPUCache/", "/Code Cache/", "/Service Worker/", "/.local/share/gvfs",
         "/.local/share/Trash/", "/.config/pulse/", "/.mozilla/", "/.config/google-chrome/", "/.config/chromium/",
         "/.pki/", "/.dbus/", "/snap/", "/.~lock.")
NOISE_END = ("-journal", ".swp", ".lock", ".tmp", "~")
BUDGET = {"windows": 1500, "files": 1500, "contents": 5000, "tree": 4000}  # characters, about 3k tokens in all
MAX_FILE_BYTES = 5_000_000
N_CONTENTS = 3
MAX_KEPT_CHARS, MAX_TREE_LINES = 50_000, 3000  # what is kept for probes.json; render() sends far less


def _clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n - 20].rstrip() + "\n[... truncated]"


def _showing(el: ET.Element) -> bool:
    return el.get(ST + "showing") == "true" and el.get(ST + "visible") == "true"


def _label(el: ET.Element) -> str:
    name, text, value = (el.get("name") or "").strip(), (el.text or "").strip(), el.get(VAL + "value")
    flags = [f for f in ("focused", "selected", "checked") if el.get(ST + f) == "true"]
    parts = [el.tag + (f" {name!r}" if name else "")]
    if text and text != name:  # a terminal's text is its whole buffer: keep the latest output
        parts.append(f"= {(text[-600:] if el.tag == 'terminal' else text[:300])!r}")
    if value not in (None, ""):
        parts.append(f"value={value}")
    if flags:
        parts.append("[" + ",".join(flags) + "]")
    return " ".join(parts)


def summarize_tree(xml: str) -> dict:
    """Window titles, status bars, open dialogs, and the visible elements of the active window(s)."""
    root = ET.fromstring(xml)
    windows, active = [], []
    for app in root:
        for win in app:
            if win.tag not in WINDOW_ROLES:
                continue
            is_active = win.get(ST + "active") == "true"
            windows.append(f"{app.get('name') or '?'}: {win.tag} {win.get('name') or ''!r}" + (" [active]" if is_active else ""))
            if is_active:
                active.append(win)
    dialogs = [f"{el.tag} {el.get('name') or ''!r}" for el in root.iter() if el.tag in DIALOG_ROLES and _showing(el)]
    status = []
    for bar in (b for scope in (active or [root]) for b in scope.iter("status-bar")):
        if _showing(bar):
            bits = [s for el in bar.iter() for s in ((el.get("name") or "").strip(), (el.text or "").strip()) if s]
            status.append(" | ".join(dict.fromkeys(bits)))
    lines, prev = [], None
    for win in active or [w for app in root for w in app if w.tag in WINDOW_ROLES and _showing(w)]:
        for el in win.iter():
            if not _showing(el) or (el.tag in LAYOUT_ROLES and not (el.text or "").strip()):
                continue
            if not ((el.get("name") or "").strip() or (el.text or "").strip() or el.get(VAL + "value")):
                continue
            if el.tag == "table-cell" and not (el.text or "").strip():  # empty cells are named "A1", "B7", ...
                continue
            line = _label(el)
            if line != prev and len(lines) < MAX_TREE_LINES:
                lines.append(line)
            prev = line
    return {"windows": windows, "dialogs": dialogs, "status": [s for s in status if s], "tree": lines}


# ---------------------------------------------------------------- saved documents

def _paras(root: ET.Element, para_tags: tuple[str, ...]) -> list[str]:
    return [t for el in root.iter() if el.tag.rsplit("}", 1)[-1] in para_tags
            for t in ["".join(el.itertext()).strip()] if t]


def _col_name(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _xlsx(z: zipfile.ZipFile) -> str:
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        shared = ["".join(si.itertext()) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns)]
    rid = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    targets = {}
    if "xl/_rels/workbook.xml.rels" in z.namelist():
        for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")):
            targets[rel.get("Id")] = "xl/" + rel.get("Target", "").lstrip("/").removeprefix("xl/")
    out = []
    for sheet in ET.fromstring(z.read("xl/workbook.xml")).iter("{%s}sheet" % ns["m"]):
        path = targets.get(sheet.get(rid))
        if not path or path not in z.namelist():
            continue
        out.append(f"[sheet {sheet.get('name')}]")
        for c in ET.fromstring(z.read(path)).iter("{%s}c" % ns["m"]):
            v, f, t = c.find("m:v", ns), c.find("m:f", ns), c.get("t")
            if t == "inlineStr":
                val = "".join(c.find("m:is", ns).itertext()) if c.find("m:is", ns) is not None else ""
            elif v is None:
                val = ""
            elif t == "s":
                val = shared[int(v.text)] if v.text and int(v.text) < len(shared) else ""
            else:
                val = v.text or ""
            if val or f is not None:
                out.append(f"{c.get('r')}={val!r}" + (f" (={f.text})" if f is not None and f.text else ""))
    return "\n".join(out)


def _pptx_slides(z: zipfile.ZipFile) -> list[str]:
    """Slide parts in presentation order (presentation.xml's slide list), else by file number."""
    names = set(z.namelist())
    try:
        R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
        rels = {rel.get("Id"): "ppt/" + rel.get("Target", "").lstrip("/").removeprefix("ppt/")
                for rel in ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))}
        order = [rels.get(el.get(R + "id")) for el in ET.fromstring(z.read("ppt/presentation.xml")).iter()
                 if el.tag.endswith("}sldId")]
        if order and all(n in names for n in order):
            return order
    except (KeyError, ET.ParseError):
        pass
    return sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                  key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))


def _ods(root: ET.Element) -> str:
    T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
    O = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
    out = []
    for table in root.iter(T + "table"):
        out.append(f"[sheet {table.get(T + 'name')}]")
        r = 0
        for row in table.iter(T + "table-row"):
            col = 0
            for cell in row:
                if cell.tag not in (T + "table-cell", T + "covered-table-cell"):
                    continue
                reps = int(cell.get(T + "number-columns-repeated", "1"))
                text = "\n".join(_paras(cell, ("p",)))
                val = cell.get(O + "value") or cell.get(O + "date-value") or cell.get(O + "boolean-value")
                shown = text or val or ""
                formula = cell.get(T + "formula")
                if shown or formula:
                    for k in range(min(reps, 50)):
                        out.append(f"{_col_name(col + k)}{r + 1}={shown!r}" + (f" ({formula})" if formula else ""))
                col += reps
            r += int(row.get(T + "number-rows-repeated", "1"))
    return "\n".join(out)


def extract_text(name: str, data: bytes) -> str:
    """Plain text of a saved document; '' for formats it doesn't read."""
    ext = PurePosixPath(name).suffix.lower()
    if ext in TEXT_EXT:
        return data.decode("utf-8", errors="replace")
    if ext not in DOC_EXT:
        return ""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if ext == ".docx":
            return "\n".join(_paras(ET.fromstring(z.read("word/document.xml")), ("p",)))
        if ext == ".pptx":
            return "\n".join(f"[slide {k}] " + " / ".join(_paras(ET.fromstring(z.read(n)), ("p",)))
                             for k, n in enumerate(_pptx_slides(z), 1))
        if ext == ".xlsx":
            return _xlsx(z)
        root = ET.fromstring(z.read("content.xml"))
        if ext == ".ods":
            return _ods(root)
        if ext == ".odp":
            D = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
            return "\n".join(f"[slide {k}] " + " / ".join(_paras(page, ("p", "h")))
                             for k, page in enumerate(root.iter(D + "page"), 1))
        return "\n".join(_paras(root, ("p", "h")))


def is_noise(path: str) -> bool:
    return any(n in path for n in NOISE) or path.endswith(NOISE_END)


def readable(path: str, home: str) -> bool:
    """Documents worth dumping: anything readable outside hidden dirs, plus text config files under ~/.config."""
    ext = PurePosixPath(path).suffix.lower()
    rel = path[len(home):] if home and path.startswith(home) else path
    hidden = any(part.startswith(".") for part in PurePosixPath(rel).parts[:-1])
    return ext in DOC_EXT | TEXT_EXT and (not hidden or rel.startswith("/.config/") and ext in TEXT_EXT)


# ---------------------------------------------------------------- the probe

class VMProbe:
    """Talks to the OSWorld VM server at `base_url` (env.controller.http_server after a reset)."""

    def __init__(self, base_url, timeout: float = 45, session: requests.Session | None = None):
        """base_url: a URL, or a callable returning one (each reset starts a new VM, so it is read at use)."""
        self._base, self.timeout = base_url, timeout
        self.session = session or requests.Session()
        self.start_ts: float | None = None
        self.start_local: float | None = None

    @property
    def base(self) -> str:
        return (self._base() if callable(self._base) else self._base).rstrip("/")

    def _sh(self, script: str) -> str:
        r = self.session.post(self.base + "/execute", json={"command": script, "shell": True}, timeout=self.timeout)
        r.raise_for_status()
        out = r.json()
        if out.get("status") != "success":
            raise RuntimeError(out.get("message") or out.get("error") or "execute failed")
        return out.get("output") or ""

    def start(self) -> None:
        """Mark the start of the attempt on the VM's clock (call after reset, before the first action)."""
        self.start_local = time.time()
        try:
            self.start_ts = float(self._sh("date +%s").strip())
        except Exception:  # noqa: BLE001
            self.start_ts = None

    def _changed_files(self) -> tuple[str, list[tuple[float, int, str]]]:
        if self.start_ts is not None:
            newer = f"-newermt @{int(self.start_ts)}"
        else:
            newer = f"-mmin -{int((time.time() - (self.start_local or time.time())) / 60) + 2}"
        # The VM server runs as `user` (OSWorld's osworld_server.service); fall back to /home/user if HOME isn't set.
        out = self._sh('H="$HOME"; case "$H" in /home/*) ;; *) H=/home/user ;; esac; echo "$H"; '
                       'find "$H" -xdev \\( -path "$H/.cache" -o -path "$H/.mozilla" -o -path "$H/snap" '
                       '-o -path "$H/.local/share/Trash" \\) -prune -o -type f '
                       f"{newer} -printf '%T@\\t%s\\t%p\\n' 2>/dev/null | head -n 2000")
        lines = out.splitlines()
        home = lines[0].strip() if lines else ""
        files = []
        for line in lines[1:]:
            parts = line.split("\t", 2)
            if len(parts) == 3 and not is_noise(parts[2]):
                files.append((float(parts[0]), int(parts[1]), parts[2]))
        return home, sorted(files, reverse=True)

    def collect(self) -> dict:
        """{"windows", "dialogs", "status", "tree", "files", "contents", "errors", "latency_s"}. Never raises."""
        t0, ev = time.time(), {"windows": [], "dialogs": [], "status": [], "tree": [], "files": [], "contents": {},
                               "errors": []}
        try:
            r = self.session.get(self.base + "/accessibility", timeout=self.timeout)
            r.raise_for_status()
            ev.update(summarize_tree(r.json()["AT"]))
        except Exception as error:  # noqa: BLE001
            ev["errors"].append(f"accessibility: {error!r}"[:200])
        try:
            home, files = self._changed_files()
            ev["files"] = [f"{time.strftime('%H:%M:%S', time.gmtime(ts))}  {size:>9} B  {path}" for ts, size, path in files[:30]]
            for _, size, path in [f for f in files if readable(f[2], home) and f[1] <= MAX_FILE_BYTES][:N_CONTENTS]:
                try:
                    resp = self.session.post(self.base + "/file", data={"file_path": path}, timeout=self.timeout)
                    resp.raise_for_status()
                    ev["contents"][path] = extract_text(path, resp.content)[:MAX_KEPT_CHARS]
                except Exception as error:  # noqa: BLE001
                    ev["errors"].append(f"read {path}: {error!r}"[:200])
        except Exception as error:  # noqa: BLE001
            ev["errors"].append(f"changed files: {error!r}"[:200])
        ev["latency_s"] = round(time.time() - t0, 3)
        return ev


def render(ev: dict | None) -> str:
    """The evidence as text for the decision model, each section capped (BUDGET)."""
    if not ev:
        return "(no evidence: the probe was unavailable)"
    win = ["Windows (application: role 'title'):"] + (ev.get("windows") or ["(none found)"])
    if ev.get("status"):
        win += ["Status bar: " + s for s in ev["status"]]
    win += ["Open dialogs: " + ("; ".join(ev["dialogs"]) if ev.get("dialogs") else "none")]
    files = ["Files changed under the home directory since the task started (newest first; UTC time, size, path):"]
    files += ev.get("files") or ["(none)"]
    contents = ["Saved contents of the newest changed documents:"]
    per = BUDGET["contents"] // max(1, len(ev.get("contents") or {}))
    contents += [f"--- {p} ---\n" + _clip(t or "(empty or unreadable)", per) for p, t in (ev.get("contents") or {}).items()]
    if len(contents) == 1:
        contents.append("(none)")
    tree = ["Visible elements of the active window (accessibility tree):"] + (ev.get("tree") or ["(none)"])
    parts = [_clip("\n".join(win), BUDGET["windows"]), _clip("\n".join(files), BUDGET["files"]),
             _clip("\n".join(contents), BUDGET["contents"] + 200), _clip("\n".join(tree), BUDGET["tree"])]
    if ev.get("errors"):
        parts.append("Probe errors: " + "; ".join(ev["errors"])[:500])
    return "\n\n".join(parts)
