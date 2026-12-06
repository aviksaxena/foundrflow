# FoundrFlow

A cold-emailing tool for people who want to work at Indian startups. Built for the Proofr Founding Full-Stack Intern assignment (reference product: Mapped).

**Flow:** add your background (CV upload or form) → ranked founders with the reason each one is relevant → founder profile → short fact-grounded email you review and edit → tracker for what happened next.

No API keys, no paid services. Python, Flask, SQLite, vanilla JS.

## Run it

```bash
git clone <your-repo-url> && cd FoundrFlow-Submission
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                                           # http://127.0.0.1:5000
```

`./run_local.sh` (macOS/Linux) and `run_local.bat` (Windows) do the same. The database file is created on first run and the startup data is loaded from `data/*.csv`.

## What is in the box

| Assignment screen | Where |
|---|---|
| Add your background | **My background**: CV (PDF/TXT) extraction of education, past companies, skills, interests; review and edit before saving |
| Find the right people | **Find people**: ranked list with role, company and the reason each person matches; filters and search |
| Profile view | Click a person: background, education, previous companies, company, source and confidence of each record |
| Review and send emails | **Write email**: three intents, editable draft, claim-by-claim provenance, copy / open in mail app / download .eml / **test send to yourself** |
| Track outreach | **Tracker**: board by status, event timeline, notes, CSV export |
| Own database of Indian startups | `data/startups.csv` (24) and `data/founders.csv` (32 people) |
| Founder emails: find, verify, cost | **Contact** panel in each profile, `emailfinder.py`, and `docs/METHODOLOGY.md` |

## Interface

Light and dark themes. The first visit follows your device setting; the switch in the sidebar (or top bar on mobile) overrides it and the choice is remembered. The dark palette is tuned separately rather than inverted, and text colours were checked against WCAG AA contrast (4.5:1) in both themes. Press `/` on Find people to jump to search. Motion is reduced automatically if your device asks for it.

## Attaching your CV

On *My background*, leave "Keep a copy of my CV" ticked when you upload it. In *Write email*, tick "Attach my CV". The attachment is included in **Download .eml** and **Send test to myself**. Gmail/Outlook links (`mailto:`) cannot carry attachments, so for those, download your CV from *My background* and attach it yourself. Remove the stored copy any time.

## Safety by design

- The app never emails a founder. "Send test to myself" only sends to the address in your own profile, needs SMTP configured, is rate limited, and can require a token.
- No bulk send, no scraping, no auto follow-ups.
- No founder email is stored as verified unless you enter one yourself. Address *guesses* are labelled as guesses.
- Each browser gets its own private workspace (HttpOnly cookie). Idle workspaces are deleted after 30 days.

## Configuration

Everything is optional; see `.env.example`.

- **Test send to yourself:** set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` (for Gmail use an app password). Without it, use *Download .eml* or *Open in mail app*.
- **Local AI polish:** `ollama pull llama3.2` then `OLLAMA_MODEL=llama3.2 python app.py`. Output is rejected if it drops the greeting or adds placeholders; the template draft is the fallback.
- **MX checks** use `dnspython` (in `requirements.txt`) and need outbound DNS.

## Email finder CLI

```bash
python emailfinder.py "Harshil Mathur" razorpay.com            # patterns + MX check
python emailfinder.py "Harshil Mathur" razorpay.com --probe    # also RCPT-probes the MX (port 25; often blocked)
```

## Tests

```bash
python -W ignore -m unittest discover -s tests -v
```

44 tests cover the API, workspace isolation, CV parsing (TXT and PDF), matching, drafting, outreach lifecycle, exports, CSV-injection protection, the email finder and the SMTP test send (against an in-process fake SMTP server).

## Deploy

**Render:** push to GitHub, create a *Blueprint* from `render.yaml`. Free plans have an ephemeral disk, so workspaces reset on redeploy; attach a disk and set `FOUNDRFLOW_DB` to keep them.

**Docker:**

```bash
docker build -t foundrflow . && docker run -p 5000:5000 -v foundrflow-data:/data foundrflow
```

**Any host with a Procfile (Railway, Heroku-style):** `gunicorn -w 2 -b 0.0.0.0:$PORT app:app`. Check `/health`.

Do not set `SMTP_HOST` on a public deployment unless you also set `ADMIN_ACTION_TOKEN`.

## Layout

```
app.py            Flask API, SQLite, workspaces, exports, test send
matching.py       transparent scoring + reasons
drafting.py       fact-grounded email builder, optional Ollama polish
cvparse.py        CV text -> education, companies, skills, interests
emailfinder.py    address patterns, MX check, optional RCPT probe
app/static/       index.html, styles.css, app.js
data/             startups.csv, founders.csv
docs/             METHODOLOGY.md, FoundrFlow-Methodology.docx
tests/
```

## Known limits

See the *Limitations and trade-offs* section of `docs/METHODOLOGY.md`. In short: the dataset is a small hand-built sample and only Meesho's records are source-checked; matching is keyword-and-theme based, not semantic; SQLite suits a demo, not heavy concurrent use.
