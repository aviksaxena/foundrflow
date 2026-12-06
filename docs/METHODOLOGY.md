# FoundrFlow: methodology

Proofr Founding Full-Stack Intern assignment. Reference product: Mapped. This document uses the headings requested in the brief, in order.

## Approach

**The problem as I understood it.** Cold outreach to founders fails for two reasons: people write to the wrong person, and the email says nothing true or specific. Mapped fixes both for investment banking: it extracts the user's background, ranks people by what they share with the user, and writes a personalised email the user reviews and sends. The brief asks for the same loop for a different pool: founders of Indian startups.

**What I built.** A working loop in five screens, mirroring Mapped's:

1. **My background**: upload a CV (PDF or TXT) or type details. The server extracts education, past companies, skills and interests. Nothing is saved until the user reviews it.
2. **Find people**: founders ranked by what they have in common with the user, each with the reason in plain words.
3. **Profile view**: a person's background, education, previous companies, their startup, and whether each record has been checked against a source.
4. **Write email**: a short draft built only from matched facts, editable, with every claim listed next to where it came from. The user can copy it, open it in their mail app, download an .eml, or test-send it to themselves.
5. **Tracker**: a board of drafts, sent, replied, meeting booked and no reply, with a timeline and notes per item.

**From a minimal brief to a product.** The brief gives screens and one constraint (no API keys, build frugally). I made four decisions early. First, matching must be explainable, because a score nobody can explain is not trustworthy and I have to defend it in a walkthrough. Second, an email may only state facts that exist in the user's profile or the founder record; anything else is invention. Third, the app never emails a real founder, which is also the assignment's rule, so "send" is a test send to the user's own inbox and the real send happens from the user's own mail app. Fourth, data honesty is a feature: every record carries a confidence label, and I would rather show "needs checking" than pretend.

## Data sourcing

**Pool.** 24 startups and 32 founders in `data/startups.csv` and `data/founders.csv`.

**How I chose them.** I picked Indian-headquartered product companies a software student would plausibly want to work at, using four filters: (1) real engineering or product work, not services; (2) a spread of stages from bootstrapped and growth to listed companies; (3) sectors that map onto common student stacks (fintech, developer tools, SaaS, AI, e-commerce, climate and space hardware); (4) founders with a public presence, so there is something true to say in an email. Cities covered: Bengaluru, Mumbai and Chennai.

**How the facts were gathered, and how far they are checked.** This matters, so plainly:

- Company descriptions, sectors, tags and founder names/roles were compiled from public knowledge of these companies, then entered by hand. Each record carries `confidence = compiled`, which the UI shows as **Needs checking**.
- Meesho and its two co-founders are the one set I checked against published sources during this build (news coverage of the December 2025 listing and founder profiles). Those three records carry `confidence = source-checked`, a source URL and the check date (2026-12-05).
- Funding rounds are deliberately not stored. They go stale quickly and I could not check them. Stage is a coarse band (Bootstrapped, Growth, Late stage, Public).
- Education and previous employers are filled in only where I was confident, and left blank otherwise. A blank is never matched on, so the app cannot claim a shared college it does not know about.

**What a production pipeline would do.** Pull candidates from sources that permit it (accelerator portfolios, company about pages, press), store the source URL and fetch date on every field, re-check on a schedule, and require a human approval before a record can be used for outreach. I did not scrape anything: the brief says to respect each site's terms and I had no network access while building.

## Email-finding method

**Principle.** An email address is an inference until a mailbox confirms it. The app therefore never stores a guessed address as verified.

**Method, cheapest first:**

1. **Published addresses.** Check the company's contact, press and careers pages and the founder's own site for a business address. This is free and the most trustworthy.
2. **Pattern candidates.** Take the company domain (from its website) and generate the common formats: first.last, first, flast, firstlast, first_last, f.last, last, first.l. Implemented in `emailfinder.py` and exposed in each person's Contact panel as *Generate address guesses*. They are labelled `unverified_guess`.
3. **Domain check.** Look up MX records to confirm the domain can receive mail (implemented; needs outbound DNS, so it reports "not checked" if DNS is unavailable).
4. **Mailbox check.** Either an SMTP `RCPT TO` probe against the MX (implemented as an opt-in CLI flag; it also probes a random address to detect catch-all servers, and many networks block port 25), or a paid verifier API.
5. **Human decision.** The user records an address as *Verified by you* only after confirming it. Catch-all, unknown and risky results stay unverified.

**What I have and have not tested.** The pattern generator, the probe logic and the catch-all detection are unit-tested against an in-process fake SMTP server. I have not run MX lookups or probes against live company domains, because the build environment had no network. I am not claiming a hit rate for the method.

**Cost per 1,000 founders.** The honest answer is a formula plus a pilot, not one number:

`cost per 1,000 = (discovery cost + verification cost + review time × hourly rate + data licensing) per 1,000 approved records`

- **Free route (what this build supports):** discovery from published pages and patterns, MX check and optional own-server probing. Cash cost is zero. The real cost is time and risk: reviewing about 1,000 records at an assumed 2 minutes each is roughly 33 hours, and an unverified result stays unverified.
- **Paid verification:** published list prices recorded in an earlier version of this document put mailbox verification at roughly US$5 to US$11 per 1,000 at 10,000-credit packs. I have not re-verified those prices, and small packs, subscriptions and tax change the effective cost. Verification excludes discovery.
- **Paid discovery:** contact-data providers add a per-contact cost I have not quoted, because I could not check current India coverage or pricing. They also need a lawful-basis and terms check.
- **Pilot before committing:** run 100 companies through the pipeline, record source coverage, valid, unknown and catch-all rates, review minutes and any spend, then extrapolate. Do not present the verifier-only price as the cost of finding 1,000 founders.

Verification is not consent. Respect opt-outs and keep suppression lists before any real outreach.

## Matching and personalisation

**Ranking.** A deterministic score from 0 to 98. Points are added only when the user's profile and the founder record both contain the fact:

- Skills fit, up to 40: the user's skills against the startup's tags and each skill's theme (backend, frontend, ai, data, infrastructure, mobile, hardware).
- Shared interests, up to 20.
- Same college, 15. Compared after normalising degree words, so "IIT Delhi, B.Tech" matches "IIT Delhi (B.Tech, Electrical Engineering)".
- Target role, up to 10: the role mapped to themes, for example "full-stack" to frontend and backend.
- Shared past company, 8.
- Same city, 7.

Each point has a sentence attached ("You both studied at IIT Delhi."), shown in the list and the profile. With an empty profile every score is 0 rather than a made-up ranking.

**Keeping each email true and personal.** The draft is a template filled with matched facts:

- Sentence one uses the strongest real commonality (shared college, then shared company, then city), otherwise a plain introduction.
- Sentence two says why the startup interests the user, using its tags.
- Paragraph two names the user's skills that actually matched and, if the user listed one, a past company.
- The ask depends on intent: opportunity, advice, or an intro chat.

It never claims a referral, a past conversation, an achievement, or following the company. The Write email screen lists every claim with its source, flags claims that rest on an unchecked record, warns about placeholders, a missing name, a long draft, or an unverified recipient. An optional local model can tighten wording; its output is discarded if it drops the greeting or adds placeholders.

## Tools and AI used

- **AI coding assistant (Claude)** was used to audit the original build, fix it, redesign the interface, write the tests and draft this document. I reviewed the code and the claims in this document.
- **No AI model is required at run time.** Matching and drafting are deterministic. An optional local Ollama model can polish a draft; it is off by default and never called unless `OLLAMA_MODEL` is set.
- **Free and open-source libraries:** Flask, gunicorn, pypdf (CV text extraction), dnspython (MX lookups), SQLite and the Python standard library (smtplib, csv). Fonts load from Google Fonts with system fallbacks.
- **Testing:** Python unittest, headless Chromium through Playwright for end-to-end checks, reportlab to generate a PDF test fixture.

## Tech stack and architecture

**Stack:** Flask API, SQLite, vanilla HTML/CSS/JS with hash routing. No build step.

**Parts:**

- `app.py`: API, workspaces, validation, exports, test send.
- `cvparse.py`: section detection plus dictionaries and heuristics for education, companies, skills, interests.
- `matching.py`: scoring and reasons.
- `drafting.py`: draft builder and optional polish.
- `emailfinder.py`: patterns, MX lookups, optional probe.
- SQLite tables: `startups`, `founders` (loaded from CSV at start, so the dataset is plain data in git), and per-workspace `profile`, `contacts`, `outreach`, `events`.

**Why:** the brief rewards frugality and a working loop. Flask and SQLite run anywhere for free, need no services, and are easy to explain line by line. Vanilla JS avoids a build pipeline for six screens. Keeping the dataset in CSV makes it reviewable and diffable.

**Security choices:** each browser gets a random HttpOnly workspace cookie, so visitors to a public deployment never see each other's data; cross-origin writes are rejected; a Content-Security-Policy restricts scripts to the app itself; all dynamic text is escaped before rendering; uploads are size- and type-checked; CSV exports neutralise formula injection; the test send is limited to the user's own address, rate limited, and optionally token-protected. No secrets live in the repository.

## Costs

**To run today:** zero. Free Render or any small container host is enough; there are no paid APIs. Optional SMTP can use a free mailbox for test sends.

**At scale, in outline:** the compute is small, but the costs that grow are data and email. Expect Postgres hosting, a managed transactional email provider with a verified sending domain, a verification or enrichment provider billed per record, and human review time, which dominates at 1,000 records as the section above shows. I have not priced these because I could not verify current rates.

## Limitations and trade-offs

- **Data is a small hand-built sample.** Only Meesho's three records are source-checked. The other 29 records are labelled "Needs checking". Founder education and previous employers are blank where I was not confident, so shared-college matches are rare.
- **No founder emails are supplied.** The pipeline is implemented and tested against a fake server but not run against live domains.
- **Matching is keyword and theme based.** It will miss synonyms and can score false positives. Semantic retrieval is the next step.
- **CV parsing is heuristic.** It handles common layouts. Scanned PDFs need OCR, which is not included, and the user reviews everything before saving.
- **SQLite and in-memory rate limiting** suit a demo. Multiple server instances would need Postgres and shared rate limiting.
- **No reply tracking.** Statuses are set by the user, because tracking replies would mean reading the user's inbox.
- **Test send needs SMTP credentials** the user supplies; without them the app offers .eml download and open-in-mail-app instead.
- **Cut for time or safety:** accounts and login, bulk or scheduled sending, scraping, automatic follow-ups, and funding data.

## Beyond the product

**Where I would take it.** Mapped helps one user write to bankers. The more valuable thing for Proofr's side of the market is the reverse: a candidate community and companies that want to hire from it. I would make FoundrFlow two-sided: candidates opt in with verified profiles, and founders opt in to receive intros. That removes the weakest part of cold email (guessing addresses and hoping for consent) and turns outreach into warm, permissioned introductions.

**What I would add:**

1. A verified data pipeline: source snapshots, freshness checks, human approval, and cost-and-coverage dashboards per record.
2. Semantic matching with local sentence embeddings plus the same transparent reasons.
3. Response learning: log outcomes (reply, meeting) and measure which commonalities and ask types actually get replies, then re-weight the score using real results instead of guesses.
4. Warm paths: show a shared connection through a mutual contact, only when a person has opted in to be named.
5. Suppression lists, unsubscribe, bounce handling and sender authentication (SPF, DKIM, DMARC) before any real sending.
6. Follow-up suggestions the user approves one at a time, never automatic.

**How I would engineer it to scale.** Postgres with row-level tenant isolation; a job queue for enrichment and verification with per-record cost tracking; object storage with encryption for CVs; a managed email provider with per-domain throttling; observability on match quality and reply rate; and an evaluation set of hand-labelled good and bad matches so every change to the ranking can be measured.

**If I owned the direction.** I would measure one number: replies that turn into conversations per 100 emails sent, and refuse to ship features that raise volume without raising that number. Quality of the first email and permission from the recipient are the product; speed of sending is a commodity.
