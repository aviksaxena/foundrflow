import io, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
_db = Path(tempfile.mkdtemp()) / "test.sqlite3"
os.environ["FOUNDRFLOW_DB"] = str(_db)
for k in ("SMTP_HOST", "ADMIN_ACTION_TOKEN", "OLLAMA_MODEL"): os.environ.pop(k, None)
import app as project, cvparse, emailfinder, matching
from fake_smtp import FakeSMTP

PROFILE = {"name": "Test Candidate", "email": "me@example.com", "location": "Chennai", "role": "Full-stack developer",
           "education": "IIT Delhi, B.Tech", "companies": "Acme Labs", "skills": "Python, React, SQL", "interests": "fintech, e-commerce"}

class Base(unittest.TestCase):
    def setUp(self): self.c = project.app.test_client()

class DataAndBoot(Base):
    def test_health_and_seed(self):
        r = self.c.get("/health"); self.assertEqual(r.status_code, 200); self.assertEqual(r.json["founders"], 32)
    def test_index_and_static(self):
        self.assertEqual(self.c.get("/").status_code, 200)
        for f in ("app.js", "styles.css", "theme.js"): self.assertEqual(self.c.get("/static/" + f).status_code, 200)
    def test_theme_support_shipped(self):
        html = self.c.get("/").text; css = self.c.get("/static/styles.css").text
        self.assertIn("theme.js", html); self.assertIn('id="themeBtn"', html)
        self.assertIn(':root[data-theme=dark]', css); self.assertIn("prefers-reduced-motion", css)
    def test_methodology_page_is_rendered_not_raw_markdown(self):
        r = self.c.get("/methodology"); self.assertEqual(r.status_code, 200)
        for h in ("Approach", "Data sourcing", "Email-finding method", "Beyond the product"): self.assertIn(f">{h}</h2>", r.text)
        self.assertNotIn("**", r.text); self.assertNotIn("## ", r.text); self.assertIn("<script src=\"/static/theme.js\">", r.text)
        self.assertEqual(self.c.get("/docs/METHODOLOGY.md").status_code, 200)
    def test_security_headers(self):
        h = self.c.get("/").headers
        self.assertIn("script-src 'self'", h["Content-Security-Policy"]); self.assertEqual(h["X-Frame-Options"], "DENY")
    def test_no_fabricated_emails(self):
        self.assertEqual(self.c.get("/api/people").json["people"][0]["contact"]["email"], "")

class Profile(Base):
    def test_roundtrip_and_validation(self):
        self.assertEqual(self.c.put("/api/profile", json=PROFILE).json["completeness"], 100)
        self.assertEqual(self.c.get("/api/profile").json["name"], "Test Candidate")
        self.assertEqual(self.c.put("/api/profile", json={**PROFILE, "email": "nope"}).status_code, 400)
    def test_workspaces_are_isolated(self):
        a, b = project.app.test_client(), project.app.test_client()
        a.put("/api/profile", json=PROFILE)
        self.assertEqual(b.get("/api/profile").json["name"], "")
    def test_cross_origin_blocked(self):
        r = self.c.put("/api/profile", json=PROFILE, headers={"Origin": "https://evil.example"}); self.assertEqual(r.status_code, 403)
    def test_cv_txt_extraction(self):
        txt = b"Jane Doe\njane@example.com | Pune\nEDUCATION\nNIT Trichy, B.Tech\nSKILLS\nPython, Docker\nEXPERIENCE\nIntern, Zeta  Jun 2025 - Aug 2025\nINTERESTS\nfintech\n"
        r = self.c.post("/api/cv", data={"file": (io.BytesIO(txt), "cv.txt")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 200); x = r.json["extracted"]
        self.assertEqual(x["name"], "Jane Doe"); self.assertIn("Python", x["skills"]); self.assertEqual(x["location"], "Pune"); self.assertEqual(x["companies"], ["Zeta"]); self.assertTrue(x["education"])
    def test_cv_pdf_extraction(self):
        try: from reportlab.pdfgen import canvas
        except ImportError: self.skipTest("reportlab not installed")
        buf = io.BytesIO(); c = canvas.Canvas(buf); y = 800
        for line in ["Rohan Mehta", "rohan@example.com | Bengaluru", "EDUCATION", "IIT Madras, B.Tech Computer Science", "SKILLS", "Python, Flask, PostgreSQL", "EXPERIENCE", "Backend Intern, Razorpay  May 2025 - Jul 2025", "INTERESTS", "fintech"]:
            c.drawString(60, y, line); y -= 22
        c.save(); buf.seek(0)
        r = self.c.post("/api/cv", data={"file": (buf, "cv.pdf")}, content_type="multipart/form-data"); self.assertEqual(r.status_code, 200, r.json)
        x = r.json["extracted"]; self.assertEqual(x["name"], "Rohan Mehta"); self.assertIn("Flask", x["skills"]); self.assertEqual(x["companies"], ["Razorpay"]); self.assertEqual(x["location"], "Bengaluru")
    def test_cv_rejects_bad_files(self):
        for name, data in (("a.exe", b"x" * 100), ("fake.pdf", b"not a pdf" * 20), ("empty.txt", b"hi")):
            r = self.c.post("/api/cv", data={"file": (io.BytesIO(data), name)}, content_type="multipart/form-data"); self.assertIn(r.status_code, (400, 422))

class Matching(Base):
    def test_shared_college_scores_and_explains(self):
        self.c.put("/api/profile", json=PROFILE)
        ppl = self.c.get("/api/people").json["people"]
        meesho = [p for p in ppl if p["startup"]["name"] == "Meesho" and p["name"] == "Sanjeev Barnwal"][0]
        self.assertTrue(any(r["kind"] == "education" for r in meesho["reasons"]))
        self.assertEqual(ppl[0]["startup"]["name"], "Meesho")
        self.assertEqual([p["score"] for p in ppl], sorted((p["score"] for p in ppl), reverse=True))
        self.assertTrue(all(0 <= p["score"] <= 98 for p in ppl))
    def test_no_profile_means_zero_not_fake_matches(self):
        self.assertTrue(all(p["score"] == 0 for p in self.c.get("/api/people").json["people"]))
    def test_filters(self):
        r = self.c.get("/api/people?sector=Space Tech").json["people"]; self.assertTrue(r and all(p["startup"]["sector"] == "Space Tech" for p in r))
        self.assertEqual(self.c.get("/api/people?q=zzzzqq").json["people"], [])
    def test_institution_matching(self):
        self.assertTrue(matching.same_institution("IIT Delhi, B.Tech", "IIT Delhi (B.Tech, Electrical Engineering)"))
        self.assertFalse(matching.same_institution("IIT Bombay", "IIT Delhi"))
    def test_institution_parsing_degree_first_and_college_first(self):
        cases = {"B.Tech in Computer Science Engineering \u2014 SRM IST, KTR": "SRM IST", "IIT Delhi, B.Tech": "IIT Delhi",
                 "SRM Institute of Science and Technology, B.Tech Computer Science": "SRM Institute of Science and Technology",
                 "IIT Delhi (B.Tech, Electrical Engineering)": "IIT Delhi", "B.Tech CS at NIT Trichy": "NIT Trichy"}
        for line, want in cases.items(): self.assertEqual(matching.institution_of(line), want, line)
        self.assertTrue(matching.same_institution("B.Tech \u2014 IIT Delhi", "IIT Delhi (B.Tech, Electrical Engineering)"))
    def test_person_detail_and_404(self):
        self.assertEqual(self.c.get("/api/people/f03").json["startup"]["name"], "Meesho"); self.assertEqual(self.c.get("/api/people/nope").status_code, 404)

class Drafting(Base):
    def setUp(self): super().setUp(); self.c.put("/api/profile", json=PROFILE)
    def test_draft_uses_only_known_facts(self):
        d = self.c.post("/api/draft", json={"founder_id": "f04", "intent": "internship"}).json
        self.assertIn("IIT Delhi", d["body"]); self.assertIn("Hi Sanjeev", d["body"]); self.assertEqual(d["engine"], "template")
        self.assertNotIn("referr", d["body"].lower()); self.assertTrue(d["facts_used"])
    def test_all_intents_and_unverified_warning(self):
        for intent in ("internship", "advice", "networking"):
            d = self.c.post("/api/draft", json={"founder_id": "f01", "intent": intent}).json; self.assertEqual(d["intent"], intent)
        self.assertTrue(any("unverified" in w for w in d["warnings"]))
    def test_degree_first_education_never_leaves_blank_college(self):
        self.c.put("/api/profile", json={**PROFILE, "education": "B.Tech in Computer Science Engineering \u2014 SRM IST, KTR", "skills": "Machine Learning, NLP, Python"})
        d = self.c.post("/api/draft", json={"founder_id": "f29"}).json
        self.assertIn("studying at SRM IST.", d["body"]); self.assertNotIn("at .", d["body"]); self.assertIn("NLP", d["body"])
        self.assertTrue(any(f["claim"] == "You study at SRM IST" for f in d["facts_used"]))
    def test_unparseable_education_degrades_gracefully(self):
        self.c.put("/api/profile", json={**PROFILE, "education": "B.Tech"})
        d = self.c.post("/api/draft", json={"founder_id": "f29"}).json
        self.assertNotIn("studying at", d["body"]); self.assertNotIn("at .", d["body"])
    def test_placeholder_when_name_missing(self):
        c = project.app.test_client(); d = c.post("/api/draft", json={"founder_id": "f01"}).json
        self.assertIn("[Your name]", d["body"]); self.assertTrue(d["warnings"])
    def test_unknown_founder(self): self.assertEqual(self.c.post("/api/draft", json={"founder_id": "x"}).status_code, 404)

class Outreach(Base):
    def setUp(self): super().setUp(); self.c.put("/api/profile", json=PROFILE)
    def _make(self):
        d = self.c.post("/api/draft", json={"founder_id": "f04"}).json
        return self.c.post("/api/outreach", json={"founder_id": "f04", "subject": d["subject"], "body": d["body"]}).json["id"]
    def test_lifecycle_and_events(self):
        oid = self._make()
        for st in ("sent", "replied", "meeting"): self.assertEqual(self.c.patch(f"/api/outreach/{oid}", json={"status": st}).status_code, 200)
        self.assertEqual(self.c.post(f"/api/outreach/{oid}/events", json={"note": "call Friday"}).status_code, 201)
        item = self.c.get("/api/outreach").json[0]
        self.assertEqual([e["kind"] for e in item["events"]], ["created", "sent", "replied", "meeting", "note"])
        s = self.c.get("/api/stats").json; self.assertEqual((s["contacted"], s["replied"], s["reply_rate"]), (1, 1, 100))
        self.assertEqual(self.c.delete(f"/api/outreach/{oid}").status_code, 200); self.assertEqual(self.c.get("/api/outreach").json, [])
    def test_validation(self):
        oid = self._make()
        self.assertEqual(self.c.patch(f"/api/outreach/{oid}", json={"status": "bogus"}).status_code, 400)
        self.assertEqual(self.c.patch(f"/api/outreach/{oid}", json={"recipient_email": "bad"}).status_code, 400)
        self.assertEqual(self.c.patch(f"/api/outreach/{oid}", json={"body": ""}).status_code, 400)
        self.assertEqual(self.c.post("/api/outreach", json={"founder_id": "f04", "subject": "", "body": "x"}).status_code, 400)
        self.assertEqual(self.c.patch("/api/outreach/missing", json={"status": "sent"}).status_code, 404)
    def test_other_workspace_cannot_touch(self):
        oid = self._make(); other = project.app.test_client(); other.get("/api/profile")
        self.assertEqual(other.patch(f"/api/outreach/{oid}", json={"status": "sent"}).status_code, 404)
        self.assertEqual(other.delete(f"/api/outreach/{oid}").status_code, 404)
    def test_eml_and_exports(self):
        oid = self._make(); r = self.c.get(f"/api/outreach/{oid}/eml")
        self.assertEqual(r.mimetype, "message/rfc822"); self.assertIn(b"Subject:", r.data)
        self.assertEqual(self.c.get("/api/export.json").json["profile"]["name"], "Test Candidate")
        self.assertIn("match_score", self.c.get("/api/export/people.csv").text); self.assertIn("company", self.c.get("/api/export/outreach.csv").text)
    def test_csv_injection_neutralised(self):
        self.assertEqual(project.csv_safe("=SUM(A1)"), "'=SUM(A1)")

class Contacts(Base):
    def test_candidates_never_claim_verified(self):
        r = self.c.get("/api/people/f01/email-candidates").json
        self.assertEqual(r["domain"], "razorpay.com"); self.assertTrue(all(x["status"] == "unverified_guess" for x in r["candidates"]))
    def test_contact_save(self):
        self.assertEqual(self.c.put("/api/people/f01/contact", json={"email": "a@b.co", "status": "verified_by_me"}).status_code, 200)
        self.assertEqual(self.c.get("/api/people/f01").json["contact"]["status"], "verified_by_me")
        self.assertEqual(self.c.put("/api/people/f01/contact", json={"email": "bad", "status": "guessed"}).status_code, 400)
    def test_emailfinder_patterns(self):
        e = [x["email"] for x in emailfinder.candidates("Harshil Mathur", "razorpay.com")]
        self.assertIn("harshil.mathur@razorpay.com", e); self.assertIn("hmathur@razorpay.com", e)
        self.assertEqual(emailfinder.domain_from_url("https://www.example.in/path"), "example.in")
    def test_smtp_probe_against_local_server(self):
        s = FakeSMTP(mailboxes={"real@test.example"})
        try:
            r = emailfinder.smtp_probe("real@test.example", "127.0.0.1", port=s.port); self.assertEqual(r["result"], "accepted")
            r = emailfinder.smtp_probe("ghost@test.example", "127.0.0.1", port=s.port); self.assertEqual(r["result"], "rejected")
        finally: s.shutdown()
        c = FakeSMTP(catch_all=True)
        try: self.assertEqual(emailfinder.smtp_probe("x@test.example", "127.0.0.1", port=c.port)["result"], "catch_all")
        finally: c.shutdown()

class TestSend(Base):
    def setUp(self): super().setUp(); self.c.put("/api/profile", json=PROFILE)
    def _oid(self):
        return self.c.post("/api/outreach", json={"founder_id": "f04", "subject": "Hello", "body": "Body text", "recipient_email": "founder@example.org"}).json["id"]
    def test_disabled_by_default(self):
        self.assertEqual(self.c.post(f"/api/outreach/{self._oid()}/test-send", json={}).status_code, 503)
    def test_sends_only_to_self(self):
        smtp = FakeSMTP(mailboxes={"me@example.com"})
        os.environ.update(SMTP_HOST="127.0.0.1", SMTP_PORT=str(smtp.port), SMTP_STARTTLS="false", SMTP_FROM="noreply@test.example")
        try:
            r = self.c.post(f"/api/outreach/{self._oid()}/test-send", json={}); self.assertEqual(r.status_code, 200, r.json)
            self.assertEqual(smtp.messages[0]["to"], ["me@example.com"]); self.assertNotIn("founder@example.org", smtp.messages[0]["data"])
            self.assertIn("[FoundrFlow test]", smtp.messages[0]["data"])
        finally:
            for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_STARTTLS", "SMTP_FROM"): os.environ.pop(k, None); smtp.shutdown()
    def test_token_required_when_configured(self):
        os.environ.update(SMTP_HOST="127.0.0.1", ADMIN_ACTION_TOKEN="s3cret")
        try:
            oid = self._oid(); self.assertEqual(self.c.post(f"/api/outreach/{oid}/test-send", json={}).status_code, 403)
        finally: os.environ.pop("SMTP_HOST"); os.environ.pop("ADMIN_ACTION_TOKEN")
    def test_requires_own_email(self):
        c = project.app.test_client(); c.put("/api/profile", json={"name": "No Email"})
        oid = c.post("/api/outreach", json={"founder_id": "f04", "subject": "s", "body": "b"}).json["id"]
        os.environ["SMTP_HOST"] = "127.0.0.1"
        try: self.assertEqual(c.post(f"/api/outreach/{oid}/test-send", json={}).status_code, 400)
        finally: os.environ.pop("SMTP_HOST")

class CvAttachment(Base):
    TXT = b"Jane Doe\njane@example.com | Pune\nEDUCATION\nNIT Trichy, B.Tech\nSKILLS\nPython, Docker\n"
    def setUp(self): super().setUp(); self.c.put("/api/profile", json=PROFILE)
    def _upload(self, keep):
        return self.c.post("/api/cv", data={"file": (io.BytesIO(self.TXT), "Jane_CV.txt"), "keep": keep}, content_type="multipart/form-data")
    def test_not_stored_unless_asked(self):
        self.assertFalse(self._upload("0").json["kept"]); self.assertFalse(self.c.get("/api/profile").json["has_cv"]); self.assertEqual(self.c.get("/api/cv/file").status_code, 404)
    def test_stored_downloadable_and_not_leaked_in_json(self):
        self.assertTrue(self._upload("1").json["kept"]); p = self.c.get("/api/profile").json
        self.assertTrue(p["has_cv"]); self.assertEqual(p["cv_name"], "Jane_CV.txt"); self.assertNotIn("cv_file", p)
        self.assertEqual(self.c.get("/api/cv/file").data, self.TXT)
        self.assertNotIn("cv_file", self.c.get("/api/export.json").text)
    def test_other_workspace_cannot_download(self):
        self._upload("1"); self.assertEqual(project.app.test_client().get("/api/cv/file").status_code, 404)
    def test_delete(self):
        self._upload("1"); self.assertEqual(self.c.delete("/api/cv").status_code, 200); self.assertFalse(self.c.get("/api/profile").json["has_cv"])
    def test_eml_has_attachment_only_when_flagged(self):
        import email; from email import policy
        self._upload("1")
        on = self.c.post("/api/outreach", json={"founder_id": "f04", "subject": "S", "body": "B", "attach_cv": True}).json["id"]
        off = self.c.post("/api/outreach", json={"founder_id": "f04", "subject": "S", "body": "B"}).json["id"]
        m_on = email.message_from_bytes(self.c.get(f"/api/outreach/{on}/eml").data, policy=policy.default)
        m_off = email.message_from_bytes(self.c.get(f"/api/outreach/{off}/eml").data, policy=policy.default)
        self.assertEqual([a.get_filename() for a in m_on.iter_attachments()], ["Jane_CV.txt"]); self.assertEqual(list(m_off.iter_attachments()), [])
        self.assertIn("Jane Doe", next(m_on.iter_attachments()).get_content())
    def test_flag_can_be_toggled_by_patch(self):
        oid = self.c.post("/api/outreach", json={"founder_id": "f04", "subject": "S", "body": "B"}).json["id"]
        self.c.patch(f"/api/outreach/{oid}", json={"attach_cv": True}); self.assertEqual(self.c.get("/api/outreach").json[0]["attach_cv"], 1)
        self.c.patch(f"/api/outreach/{oid}", json={"attach_cv": False}); self.assertEqual(self.c.get("/api/outreach").json[0]["attach_cv"], 0)
    def test_test_send_attaches_cv(self):
        self._upload("1"); smtp = FakeSMTP(mailboxes={"me@example.com"})
        os.environ.update(SMTP_HOST="127.0.0.1", SMTP_PORT=str(smtp.port), SMTP_STARTTLS="false", SMTP_FROM="noreply@test.example")
        try:
            oid = self.c.post("/api/outreach", json={"founder_id": "f04", "subject": "S", "body": "B", "attach_cv": True}).json["id"]
            self.assertEqual(self.c.post(f"/api/outreach/{oid}/test-send", json={}).status_code, 200)
            self.assertIn('filename="Jane_CV.txt"', smtp.messages[0]["data"]); self.assertEqual(smtp.messages[0]["to"], ["me@example.com"])
        finally:
            for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_STARTTLS", "SMTP_FROM"): os.environ.pop(k, None)
            smtp.shutdown()
    def test_migrates_old_database(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.executescript("CREATE TABLE profile (ws TEXT PRIMARY KEY, updated_at TEXT); CREATE TABLE outreach (id TEXT PRIMARY KEY);")
        project.migrate(con)
        self.assertIn("cv_file", {r[1] for r in con.execute("PRAGMA table_info(profile)")}); self.assertIn("attach_cv", {r[1] for r in con.execute("PRAGMA table_info(outreach)")})

if __name__ == "__main__": unittest.main()
