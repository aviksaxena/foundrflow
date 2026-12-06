# Submission notes (for the Tally form)

## Database and founder-email note (paste into the form)

24 Indian startups and 32 founders, hand-compiled in `data/startups.csv` and `data/founders.csv` from public knowledge of companies a software student would want to work at (product engineering, spread of stages, fintech / dev tools / SaaS / AI / e-commerce / climate and space hardware). Only Meesho's records are source-checked so far (marked `source-checked` with URL and date); the rest are marked `compiled` and shown as "Needs checking" in the app.

Founder emails: no addresses are supplied or invented. The method is (1) published business addresses on company pages, (2) pattern candidates from the company domain, (3) MX check, (4) mailbox check by SMTP RCPT probe or a paid verifier, (5) human confirmation. Patterns, MX lookup and probe logic are implemented (`emailfinder.py`) and tested against a fake server, but not run against live domains. Cost per 1,000 is a formula plus a 100-company pilot; the free route costs about 33 hours of review at an assumed 2 minutes per record, and published verifier prices are roughly US$5 to US$11 per 1,000 (not re-verified). Details: `docs/METHODOLOGY.md`.

## Things only you can do before 7 Dec, 6 PM IST

1. Create a public GitHub repo and push this folder (`.env`, `*.db` are git-ignored).
2. Deploy (Render Blueprint from `render.yaml`, or Docker) and open `<url>/health`. Put the hosted link in the form.
3. Upload `docs/FoundrFlow-Methodology.docx` to Google Drive, open with Google Docs, set sharing to "Anyone with the link", paste the link. Edit the "Tools and AI used" section so it matches how you actually worked.
4. Optionally verify more founder records from primary sources, then change `confidence` to `source-checked` and add the URL and date in `data/founders.csv`.
5. Fill in the Tally form (hours spent, about you, links).
6. Be ready to explain the code in a walkthrough.
