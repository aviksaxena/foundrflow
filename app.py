"""FoundrFlow backend: Flask + SQLite. Profile -> ranked founders -> fact-grounded drafts -> outreach tracker."""
from __future__ import annotations
import csv, io, json, os, re, secrets, smtplib, sqlite3, time, uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, Response, g, jsonify, request, send_from_directory

import cvparse, drafting, emailfinder, matching

BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("FOUNDRFLOW_DB", BASE / "foundrflow.db"))
DATA = BASE / "data"
app = Flask(__name__, static_folder=str(BASE / "app" / "static"))
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
STATUSES = ["draft", "sent", "replied", "meeting", "no_reply", "archived"]
PROFILE_FIELDS = ["name", "email", "location", "role", "education", "companies", "skills", "interests", "summary", "cv_text"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
WS_COOKIE = "ff_ws"
_sent_log: dict[str, list[float]] = {}

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

@contextmanager
def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

SCHEMA = """
CREATE TABLE IF NOT EXISTS startups (id TEXT PRIMARY KEY, name TEXT NOT NULL, sector TEXT, hq TEXT, stage TEXT, description TEXT,
  website TEXT, tags TEXT, confidence TEXT, source_url TEXT, source_checked_at TEXT);
CREATE TABLE IF NOT EXISTS founders (id TEXT PRIMARY KEY, startup_id TEXT NOT NULL REFERENCES startups(id), name TEXT NOT NULL, role TEXT,
  education TEXT, previous TEXT, expertise TEXT, interests TEXT, background TEXT, confidence TEXT, source_url TEXT, source_checked_at TEXT);
CREATE TABLE IF NOT EXISTS profile (ws TEXT PRIMARY KEY, name TEXT DEFAULT '', email TEXT DEFAULT '', location TEXT DEFAULT '', role TEXT DEFAULT '',
  education TEXT DEFAULT '', companies TEXT DEFAULT '', skills TEXT DEFAULT '', interests TEXT DEFAULT '', summary TEXT DEFAULT '',
  cv_text TEXT DEFAULT '', cv_file BLOB, cv_name TEXT DEFAULT '', cv_mime TEXT DEFAULT '', updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS contacts (ws TEXT NOT NULL, founder_id TEXT NOT NULL REFERENCES founders(id), email TEXT DEFAULT '',
  status TEXT DEFAULT 'not_found', source TEXT DEFAULT '', updated_at TEXT NOT NULL, PRIMARY KEY (ws, founder_id));
CREATE TABLE IF NOT EXISTS outreach (id TEXT PRIMARY KEY, ws TEXT NOT NULL, founder_id TEXT NOT NULL REFERENCES founders(id), subject TEXT NOT NULL,
  body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft', recipient_email TEXT DEFAULT '', notes TEXT DEFAULT '', attach_cv INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, ws TEXT NOT NULL, outreach_id TEXT NOT NULL REFERENCES outreach(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, note TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_outreach_ws ON outreach(ws, updated_at);
"""

def _csv_rows(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

MIGRATIONS = [("profile", "cv_file", "BLOB"), ("profile", "cv_name", "TEXT DEFAULT ''"), ("profile", "cv_mime", "TEXT DEFAULT ''"), ("outreach", "attach_cv", "INTEGER NOT NULL DEFAULT 0")]

def migrate(c):
    """Add columns introduced after a database file was first created."""
    for table, col, ddl in MIGRATIONS:
        if col not in {r[1] for r in c.execute(f"PRAGMA table_info({table})")}:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

def init_db():
    with db() as c:
        c.executescript(SCHEMA)
        migrate(c)
        for r in _csv_rows("startups.csv"):
            cols = ["id", "name", "sector", "hq", "stage", "description", "website", "tags", "confidence", "source_url", "source_checked_at"]
            c.execute(f"INSERT OR REPLACE INTO startups({','.join(cols)}) VALUES({','.join('?'*len(cols))})", [r.get(k, "") for k in cols])
        for r in _csv_rows("founders.csv"):
            cols = ["id", "startup_id", "name", "role", "education", "previous", "expertise", "interests", "background", "confidence", "source_url", "source_checked_at"]
            c.execute(f"INSERT OR REPLACE INTO founders({','.join(cols)}) VALUES({','.join('?'*len(cols))})", [r.get(k, "") for k in cols])
        cutoff = (datetime.now(timezone.utc) - timedelta(days=int(os.getenv("WORKSPACE_TTL_DAYS", "30")))).isoformat(timespec="seconds")
        old = [r[0] for r in c.execute("SELECT ws FROM profile WHERE updated_at < ?", (cutoff,))]
        for ws in old:
            for t in ("events", "outreach", "contacts", "profile"):
                c.execute(f"DELETE FROM {t} WHERE ws=?", (ws,))

# ---------- request plumbing ----------
@app.before_request
def guard():
    ws = request.cookies.get(WS_COOKIE, "")
    g.new_ws = not re.fullmatch(r"[0-9a-f]{32}", ws)
    g.ws = secrets.token_hex(16) if g.new_ws else ws
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("Origin")
        if origin and urlparse(origin).netloc != request.host:
            return jsonify(error="Cross-origin request blocked."), 403
        if request.content_length and not (request.is_json or request.mimetype == "multipart/form-data"):
            return jsonify(error="Send JSON."), 415

@app.after_request
def headers(resp):
    if g.get("new_ws"):
        resp.set_cookie(WS_COOKIE, g.ws, max_age=60 * 60 * 24 * 30, httponly=True, samesite="Lax", secure=request.is_secure)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
                                               "img-src 'self' data:; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if request.path.startswith("/api/") or request.path == "/":
        resp.headers["Cache-Control"] = "no-store"
    return resp

def bad(msg, code=400):
    return jsonify(error=msg), code

def get_json():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}

# ---------- helpers ----------
PROFILE_COLS = "ws, name, email, location, role, education, companies, skills, interests, summary, cv_text, cv_name, updated_at"

def profile_row(c):
    c.execute("INSERT OR IGNORE INTO profile(ws, updated_at) VALUES(?,?)", (g.ws, now()))
    return dict(c.execute(f"SELECT {PROFILE_COLS} FROM profile WHERE ws=?", (g.ws,)).fetchone())

def stored_cv(c):
    r = c.execute("SELECT cv_file, cv_name, cv_mime FROM profile WHERE ws=?", (g.ws,)).fetchone()
    return (bytes(r["cv_file"]), r["cv_name"], r["cv_mime"] or "application/octet-stream") if r and r["cv_file"] else None

def completeness(p):
    keys = ["name", "email", "location", "role", "education", "skills", "interests"]
    return round(100 * sum(1 for k in keys if (p.get(k) or "").strip()) / len(keys))

FOUNDER_Q = """SELECT f.*, s.name AS s_name, s.sector AS s_sector, s.hq AS s_hq, s.stage AS s_stage, s.description AS s_description,
  s.website AS s_website, s.tags AS s_tags, s.confidence AS s_confidence, s.source_url AS s_source_url, s.source_checked_at AS s_checked
  FROM founders f JOIN startups s ON s.id=f.startup_id"""

def shape(row, profile, contact=None):
    f = dict(row)
    m = matching.score(profile, f)
    return {"id": f["id"], "name": f["name"], "role": f["role"], "education": f["education"], "previous": f["previous"], "expertise": f["expertise"],
            "interests": f["interests"], "background": f["background"], "confidence": f["confidence"], "source_url": f["source_url"],
            "source_checked_at": f["source_checked_at"], "score": m["score"], "reasons": m["reasons"],
            "startup": {"id": f["startup_id"], "name": f["s_name"], "sector": f["s_sector"], "hq": f["s_hq"], "stage": f["s_stage"], "description": f["s_description"],
                        "website": f["s_website"], "tags": [t.strip() for t in f["s_tags"].split(",") if t.strip()], "confidence": f["s_confidence"],
                        "source_url": f["s_source_url"], "source_checked_at": f["s_checked"]},
            "contact": contact or {"email": "", "status": "not_found", "source": ""}}

def contacts_map(c):
    return {r["founder_id"]: {"email": r["email"], "status": r["status"], "source": r["source"]} for r in c.execute("SELECT * FROM contacts WHERE ws=?", (g.ws,))}

def csv_safe(v):
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in "=+-@\t\r" else v

def to_csv(rows, cols):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow([csv_safe(r.get(k, "")) for k in cols])
    return buf.getvalue()

def log_event(c, oid, kind, note=""):
    c.execute("INSERT INTO events(ws, outreach_id, kind, note, created_at) VALUES(?,?,?,?,?)", (g.ws, oid, kind, note[:1000], now()))

# ---------- pages ----------
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

@app.get("/docs/<path:name>")
def docs_file(name):
    return send_from_directory(BASE / "docs", name)

def md_to_html(md: str) -> str:
    """Tiny, safe Markdown renderer for the methodology page: headings, paragraphs, lists, **bold**, `code`."""
    import html as _html
    def inline(s):
        s = _html.escape(s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    out, mode = [], None
    def close():
        nonlocal mode
        if mode:
            out.append(f"</{mode}>"); mode = None
    for line in md.splitlines():
        if not line.strip():
            close(); continue
        m = re.match(r"^(#{1,3}) (.+)", line)
        if m:
            close(); n = len(m.group(1)); slug = re.sub(r"[^a-z0-9]+", "-", m.group(2).lower()).strip("-")
            out.append(f'<h{n} id="{slug}">{inline(m.group(2))}</h{n}>'); continue
        li = re.match(r"^- (.+)", line); ol = re.match(r"^\d+\. (.+)", line)
        if li or ol:
            want = "ul" if li else "ol"
            if mode != want:
                close(); out.append(f"<{want}>"); mode = want
            out.append(f"<li>{inline((li or ol).group(1))}</li>"); continue
        close(); out.append(f"<p>{inline(line)}</p>")
    close()
    return "\n".join(out)

@app.get("/methodology")
def methodology():
    body = md_to_html((BASE / "docs" / "METHODOLOGY.md").read_text(encoding="utf-8"))
    page = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Methodology - FoundrFlow</title><meta name="color-scheme" content="light dark"><script src="/static/theme.js"></script>'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700&family=Public+Sans:wght@400;500;600&display=swap">'
            '<link rel="stylesheet" href="/static/styles.css"></head><body><div class="doc-wrap"><div class="doc-top">'
            '<a class="btn small" href="/#/about">Back to FoundrFlow</a><a class="btn small" href="/docs/FoundrFlow-Methodology.docx">Download as Word</a></div>'
            f'<article class="doc">{body}</article></div></body></html>')
    return Response(page, mimetype="text/html")

@app.get("/health")
def health():
    with db() as c:
        n = c.execute("SELECT COUNT(*) FROM founders").fetchone()[0]
    return jsonify(ok=True, service="FoundrFlow", founders=n, time=now())

@app.get("/api/config")
def config():
    return jsonify(smtp_enabled=bool(os.getenv("SMTP_HOST")), token_required=bool(os.getenv("ADMIN_ACTION_TOKEN")),
                   ollama=bool(os.getenv("OLLAMA_MODEL")), statuses=STATUSES)

# ---------- profile & CV ----------
@app.get("/api/profile")
def get_profile():
    with db() as c:
        p = profile_row(c)
    return jsonify({**p, "completeness": completeness(p), "has_cv": bool(p["cv_name"])})

@app.put("/api/profile")
def put_profile():
    d = get_json()
    vals = {k: str(d.get(k, ""))[:20000 if k == "cv_text" else 3000].strip() for k in PROFILE_FIELDS}
    if vals["email"] and not EMAIL_RE.match(vals["email"]):
        return bad("Enter a valid email address.")
    with db() as c:
        profile_row(c)
        c.execute("UPDATE profile SET " + ", ".join(f"{k}=?" for k in PROFILE_FIELDS) + ", updated_at=? WHERE ws=?", [vals[k] for k in PROFILE_FIELDS] + [now(), g.ws])
        p = profile_row(c)
    return jsonify({**p, "completeness": completeness(p), "has_cv": bool(p["cv_name"])})

@app.post("/api/cv")
def parse_cv():
    f = request.files.get("file")
    if not f or not f.filename:
        return bad("Choose a PDF or TXT file.")
    name = f.filename.lower()
    raw = f.read()
    if name.endswith(".txt"):
        text = raw.decode("utf-8", "replace")
    elif name.endswith(".pdf"):
        if not raw.startswith(b"%PDF"):
            return bad("That file is not a valid PDF.")
        try:
            from pypdf import PdfReader
            text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)
        except Exception as e:
            return bad("Could not read this PDF: " + str(e)[:120])
    else:
        return bad("Supported formats: PDF and TXT.")
    text = text.replace("\x00", "")[:20000]
    if len(text.strip()) < 40:
        return bad("No text found. Scanned or image-only PDFs need OCR, which is not included. Paste your details into the form instead.", 422)
    kept = False
    if request.form.get("keep") == "1":
        safe = re.sub(r"[^A-Za-z0-9._ -]+", "_", Path(f.filename).name)[:100] or "cv"
        with db() as c:
            profile_row(c)
            c.execute("UPDATE profile SET cv_file=?, cv_name=?, cv_mime=? WHERE ws=?", (raw, safe, "application/pdf" if name.endswith(".pdf") else "text/plain", g.ws))
        kept = True
    return jsonify(text=text, extracted=cvparse.extract_all(text), filename=f.filename[:120], kept=kept)

@app.get("/api/cv/file")
def cv_file():
    with db() as c:
        cv = stored_cv(c)
    if not cv:
        return bad("No CV is stored.", 404)
    data, name, mime = cv
    return Response(data, mimetype=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})

@app.delete("/api/cv")
def delete_cv():
    with db() as c:
        profile_row(c)
        c.execute("UPDATE profile SET cv_file=NULL, cv_name='', cv_mime='' WHERE ws=?", (g.ws,))
    return jsonify(success=True)

# ---------- people / matching ----------
@app.get("/api/people")
def people():
    q = request.args.get("q", "").strip().lower()
    sector = request.args.get("sector", "").strip().lower()
    city = request.args.get("city", "").strip().lower()
    try:
        min_score = int(request.args.get("min_score", "0"))
    except ValueError:
        min_score = 0
    with db() as c:
        p = profile_row(c)
        cm = contacts_map(c)
        out = []
        for r in c.execute(FOUNDER_Q):
            d = shape(r, p, cm.get(r["id"]))
            hay = " ".join([d["name"], d["role"], d["background"], d["expertise"], d["interests"], d["startup"]["name"], d["startup"]["sector"], d["startup"]["description"], " ".join(d["startup"]["tags"])]).lower()
            if q and q not in hay:
                continue
            if sector and d["startup"]["sector"].lower() != sector:
                continue
            if city and d["startup"]["hq"].lower() != city:
                continue
            if d["score"] < min_score:
                continue
            out.append(d)
        facets = {"sectors": sorted({r[0] for r in c.execute("SELECT sector FROM startups")}), "cities": sorted({r[0] for r in c.execute("SELECT hq FROM startups")}),
                  "startups": c.execute("SELECT COUNT(*) FROM startups").fetchone()[0], "people": c.execute("SELECT COUNT(*) FROM founders").fetchone()[0]}
    out.sort(key=lambda x: (-x["score"], x["startup"]["name"], x["name"]))
    return jsonify(people=out, facets=facets, profile_ready=completeness(p) >= 40)

@app.get("/api/people/<fid>")
def person(fid):
    with db() as c:
        r = c.execute(FOUNDER_Q + " WHERE f.id=?", (fid,)).fetchone()
        if not r:
            return bad("Person not found.", 404)
        p = profile_row(c)
        d = shape(r, p, contacts_map(c).get(fid))
        d["colleagues"] = [x["name"] + " (" + x["role"] + ")" for x in c.execute("SELECT name, role FROM founders WHERE startup_id=? AND id<>?", (r["startup_id"], fid))]
    return jsonify(d)

@app.get("/api/people/<fid>/email-candidates")
def email_candidates(fid):
    with db() as c:
        r = c.execute(FOUNDER_Q + " WHERE f.id=?", (fid,)).fetchone()
    if not r:
        return bad("Person not found.", 404)
    domain = emailfinder.domain_from_url(r["s_website"])
    return jsonify(domain=domain, mx=emailfinder.mx_hosts(domain), candidates=emailfinder.candidates(r["name"], domain),
                   notice="Pattern guesses only. Verify with a mailbox verifier before any real send; a valid mailbox is not consent to be contacted.")

@app.put("/api/people/<fid>/contact")
def set_contact(fid):
    d = get_json()
    email = str(d.get("email", "")).strip()[:254]
    status = str(d.get("status", "")).strip()
    if email and not EMAIL_RE.match(email):
        return bad("Enter a valid email address.")
    if status not in ("not_found", "guessed", "verified_by_me"):
        return bad("Unknown contact status.")
    with db() as c:
        if not c.execute("SELECT 1 FROM founders WHERE id=?", (fid,)).fetchone():
            return bad("Person not found.", 404)
        c.execute("INSERT OR REPLACE INTO contacts(ws, founder_id, email, status, source, updated_at) VALUES(?,?,?,?,?,?)",
                  (g.ws, fid, email, status if email else "not_found", str(d.get("source", ""))[:300], now()))
    return jsonify(success=True)

# ---------- drafting ----------
@app.post("/api/draft")
def draft():
    d = get_json()
    fid = str(d.get("founder_id", ""))
    with db() as c:
        r = c.execute(FOUNDER_Q + " WHERE f.id=?", (fid,)).fetchone()
        if not r:
            return bad("Person not found.", 404)
        p = profile_row(c)
        contact = contacts_map(c).get(fid) or {}
    m = matching.score(p, dict(r))
    out = drafting.build(p, dict(r), m, str(d.get("intent", "internship")).lower())
    if d.get("polish"):
        out = drafting.polish_with_ollama(out, r["name"].split()[0])
    if contact.get("status") == "guessed":
        out["warnings"].append("The recipient is an unverified address guess. Verify it before any real send.")
    out.update(founder_id=fid, recipient_email=contact.get("email", ""), word_count=drafting.word_count(out["body"]), reasons=m["reasons"], score=m["score"])
    return jsonify(out)

# ---------- outreach ----------
def outreach_row(c, oid):
    return c.execute("SELECT o.*, f.name AS founder_name, f.role AS founder_role, s.name AS company FROM outreach o JOIN founders f ON f.id=o.founder_id "
                     "JOIN startups s ON s.id=f.startup_id WHERE o.id=? AND o.ws=?", (oid, g.ws)).fetchone()

@app.get("/api/outreach")
def list_outreach():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT o.*, f.name AS founder_name, f.role AS founder_role, s.name AS company FROM outreach o JOIN founders f ON f.id=o.founder_id "
                                           "JOIN startups s ON s.id=f.startup_id WHERE o.ws=? ORDER BY o.updated_at DESC", (g.ws,))]
        ev = {}
        for e in c.execute("SELECT * FROM events WHERE ws=? ORDER BY id", (g.ws,)):
            ev.setdefault(e["outreach_id"], []).append({"kind": e["kind"], "note": e["note"], "at": e["created_at"]})
    for r in rows:
        r["events"] = ev.get(r["id"], [])
    return jsonify(rows)

@app.post("/api/outreach")
def create_outreach():
    d = get_json()
    fid, subject, body = str(d.get("founder_id", "")), str(d.get("subject", "")).strip()[:240], str(d.get("body", "")).strip()[:8000]
    recipient = str(d.get("recipient_email", "")).strip()[:254]
    attach = 1 if d.get("attach_cv") else 0
    if not (fid and subject and body):
        return bad("Choose a person and write a subject and body.")
    if recipient and not EMAIL_RE.match(recipient):
        return bad("Recipient email format is invalid.")
    with db() as c:
        if not c.execute("SELECT 1 FROM founders WHERE id=?", (fid,)).fetchone():
            return bad("Person not found.", 404)
        oid = str(uuid.uuid4())
        c.execute("INSERT INTO outreach(id,ws,founder_id,subject,body,status,recipient_email,notes,attach_cv,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (oid, g.ws, fid, subject, body, "draft", recipient, str(d.get("notes", ""))[:2000], attach, now(), now()))
        log_event(c, oid, "created", "Draft saved")
    return jsonify(id=oid, status="draft"), 201

@app.patch("/api/outreach/<oid>")
def update_outreach(oid):
    d = get_json()
    changes = {k: str(d[k]).strip() for k in ("subject", "body", "recipient_email", "notes", "status") if k in d}
    if "attach_cv" in d:
        changes["attach_cv"] = "1" if d["attach_cv"] else "0"
    if not changes:
        return bad("No changes supplied.")
    if "status" in changes and changes["status"] not in STATUSES:
        return bad("Unknown status.")
    if changes.get("recipient_email") and not EMAIL_RE.match(changes["recipient_email"]):
        return bad("Recipient email format is invalid.")
    if "subject" in changes and not changes["subject"] or "body" in changes and not changes["body"]:
        return bad("Subject and body cannot be empty.")
    changes["subject"] = changes.get("subject", "")[:240] if "subject" in changes else None
    changes = {k: (v[:8000] if v is not None else None) for k, v in changes.items() if v is not None}
    with db() as c:
        old = outreach_row(c, oid)
        if not old:
            return bad("Outreach item not found.", 404)
        if "attach_cv" in changes:
            changes["attach_cv"] = int(changes["attach_cv"])
        c.execute("UPDATE outreach SET " + ", ".join(f"{k}=?" for k in changes) + ", updated_at=? WHERE id=? AND ws=?", list(changes.values()) + [now(), oid, g.ws])
        if "status" in changes and changes["status"] != old["status"]:
            log_event(c, oid, changes["status"], str(d.get("event_note", "")))
    return jsonify(success=True)

@app.delete("/api/outreach/<oid>")
def delete_outreach(oid):
    with db() as c:
        if not outreach_row(c, oid):
            return bad("Outreach item not found.", 404)
        c.execute("DELETE FROM outreach WHERE id=? AND ws=?", (oid, g.ws))
    return jsonify(success=True)

@app.post("/api/outreach/<oid>/events")
def add_event(oid):
    note = str(get_json().get("note", "")).strip()[:1000]
    if not note:
        return bad("Write a note first.")
    with db() as c:
        if not outreach_row(c, oid):
            return bad("Outreach item not found.", 404)
        log_event(c, oid, "note", note)
        c.execute("UPDATE outreach SET updated_at=? WHERE id=?", (now(), oid))
    return jsonify(success=True), 201

def _message(subject, body, to, sender="", cv=None):
    m = EmailMessage()
    m["Subject"], m["To"] = subject, to
    if sender:
        m["From"] = sender
    m.set_content(body)
    if cv:
        data, name, mime = cv
        main, _, sub = mime.partition("/")
        m.add_attachment(data, maintype=main, subtype=sub or "octet-stream", filename=name)
    return m

@app.get("/api/outreach/<oid>/eml")
def outreach_eml(oid):
    with db() as c:
        r = outreach_row(c, oid)
        cv = stored_cv(c) if r and r["attach_cv"] else None
    if not r:
        return bad("Outreach item not found.", 404)
    m = _message(r["subject"], r["body"], r["recipient_email"], cv=cv)
    m["X-Unsent"] = "1"
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", r["company"]).strip("-") or "draft"
    return Response(m.as_bytes(), mimetype="message/rfc822", headers={"Content-Disposition": f'attachment; filename="foundrflow-{safe}.eml"'})

@app.post("/api/outreach/<oid>/test-send")
def test_send(oid):
    """Sends the draft to the user's OWN profile address only. Real founders are never emailed by this app."""
    host = os.getenv("SMTP_HOST")
    if not host:
        return bad("Test send is not configured on this server. Use 'Download .eml' or 'Open in mail app', or set SMTP_HOST (see README).", 503)
    token = os.getenv("ADMIN_ACTION_TOKEN", "")
    if token and not secrets.compare_digest(request.headers.get("X-Action-Token", ""), token):
        return bad("A valid action token is required.", 403)
    hist = [t for t in _sent_log.get(g.ws, []) if time.time() - t < 3600]
    if len(hist) >= 5:
        return bad("Test-send limit reached (5 per hour).", 429)
    with db() as c:
        r = outreach_row(c, oid)
        p = profile_row(c)
        if not r:
            return bad("Outreach item not found.", 404)
        if not EMAIL_RE.match(p["email"] or ""):
            return bad("Add your own email to your profile first. Test sends go only to you.")
        sender = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or p["email"]
        m = _message("[FoundrFlow test] " + r["subject"], "This is a test send to yourself. The intended recipient was not emailed.\n\n" + r["body"], p["email"], sender, stored_cv(c) if r["attach_cv"] else None)
        try:
            port = int(os.getenv("SMTP_PORT", "587"))
            cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
            with cls(host, port, timeout=20) as s:
                if port != 465 and os.getenv("SMTP_STARTTLS", "true").lower() != "false":
                    s.starttls()
                if os.getenv("SMTP_USER"):
                    s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD", ""))
                s.send_message(m)
        except Exception as e:
            return bad("Mail server error: " + str(e)[:160], 502)
        _sent_log[g.ws] = hist + [time.time()]
        log_event(c, oid, "test_sent", "Test copy sent to your own address")
    return jsonify(success=True, to=p["email"])

# ---------- stats & exports ----------
@app.get("/api/stats")
def stats():
    with db() as c:
        p = profile_row(c)
        by = {r[0]: r[1] for r in c.execute("SELECT status, COUNT(*) FROM outreach WHERE ws=? GROUP BY status", (g.ws,))}
    contacted = sum(by.get(k, 0) for k in ("sent", "replied", "meeting", "no_reply"))
    replied = by.get("replied", 0) + by.get("meeting", 0)
    return jsonify(by_status={s: by.get(s, 0) for s in STATUSES}, total=sum(by.values()), contacted=contacted, replied=replied,
                   reply_rate=round(100 * replied / contacted) if contacted else None, completeness=completeness(p))

@app.get("/api/export.json")
def export_json():
    with db() as c:
        p = profile_row(c)
        out = [dict(r) for r in c.execute("SELECT * FROM outreach WHERE ws=?", (g.ws,))]
        ev = [dict(r) for r in c.execute("SELECT outreach_id, kind, note, created_at FROM events WHERE ws=?", (g.ws,))]
    p.pop("ws", None)
    return Response(json.dumps({"profile": p, "outreach": out, "events": ev}, indent=2), mimetype="application/json",
                    headers={"Content-Disposition": 'attachment; filename="foundrflow-workspace.json"'})

@app.get("/api/export/people.csv")
def export_people():
    with db() as c:
        p = profile_row(c)
        rows = []
        for r in c.execute(FOUNDER_Q):
            d = shape(r, p)
            rows.append({"match_score": d["score"], "founder": d["name"], "role": d["role"], "company": d["startup"]["name"], "sector": d["startup"]["sector"],
                         "hq": d["startup"]["hq"], "website": d["startup"]["website"], "why": " ".join(x["text"] for x in d["reasons"]), "record_confidence": d["confidence"]})
    rows.sort(key=lambda x: -x["match_score"])
    cols = ["match_score", "founder", "role", "company", "sector", "hq", "website", "why", "record_confidence"]
    return Response(to_csv(rows, cols), mimetype="text/csv", headers={"Content-Disposition": 'attachment; filename="foundrflow-people.csv"'})

@app.get("/api/export/outreach.csv")
def export_outreach():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT o.*, f.name AS founder, s.name AS company FROM outreach o JOIN founders f ON f.id=o.founder_id JOIN startups s ON s.id=f.startup_id WHERE o.ws=? ORDER BY o.updated_at DESC", (g.ws,))]
    return Response(to_csv(rows, ["company", "founder", "status", "subject", "recipient_email", "created_at", "updated_at", "notes"]), mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="foundrflow-outreach.csv"'})

@app.errorhandler(413)
def too_large(_):
    return bad("Upload exceeds the 5 MB limit.", 413)

@app.errorhandler(404)
def not_found(_):
    return bad("Not found.", 404) if request.path.startswith("/api/") else Response("Not found", 404)

@app.errorhandler(500)
def server_error(_):
    return bad("Something went wrong on the server.", 500)

init_db()
if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")), debug=False)
