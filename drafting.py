"""Fact-grounded cold-email drafting. Every claim in a draft traces to the user's profile or the startup/founder record."""
from __future__ import annotations
import json, os, re, urllib.request
from matching import _lines, institution_of, pretty

def _lc(s: str) -> str:
    return s[:1].lower() + s[1:] if s and not s[:2].isupper() else s

def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]

def _inst(line: str) -> str:
    return institution_of(line)

def word_count(s: str) -> int:
    return len(re.findall(r"\S+", s))

def build(profile: dict, f: dict, m: dict, intent: str) -> dict:
    facts = m["facts"]
    name = (profile.get("name") or "").strip()
    first = f["name"].split()[0]
    company = f["s_name"]
    used, warnings = [], []
    ME = "Your profile"
    STARTUP = "Startup record" + (" (not source-checked)" if f["s_confidence"] != "source-checked" else "")
    FOUNDER = "Founder record" + (" (not source-checked)" if f["confidence"] != "source-checked" else "")

    my_name = name or "[Your name]"
    if not name:
        warnings.append("Add your name to your profile; the draft currently has a placeholder.")
    # Sentence 1: the strongest true commonality, otherwise a plain introduction.
    if "college" in facts:
        opener = f"I'm {my_name}, and I noticed you also studied at {facts['college']}."
        used.append({"claim": f"You both studied at {facts['college']}", "source": f"{ME} + {FOUNDER}", "needs_check": f["confidence"] != "source-checked"})
    elif "company" in facts:
        opener = f"I'm {my_name}, and I noticed we have both worked at {facts['company']}."
        used.append({"claim": f"You both worked at {facts['company']}", "source": f"{ME} + {FOUNDER}", "needs_check": f["confidence"] != "source-checked"})
    elif "city" in facts:
        opener = f"I'm {my_name}, based in {facts['city']}."
        used.append({"claim": f"You are in {facts['city']}, where {company} is based", "source": f"{ME} + {STARTUP}", "needs_check": False})
    else:
        mine = _lines(profile.get("education", ""))
        school = _inst(mine[0]) if mine else ""
        opener = f"I'm {my_name}, studying at {school}." if school else f"I'm {my_name}."
        if school:
            used.append({"claim": f"You study at {school}", "source": ME, "needs_check": False})

    tags = [t.strip() for t in f["s_tags"].split(",") if t.strip()]
    shared = [t for t in tags if any(t.lower() in x.lower() or x.lower() in t.lower() for x in facts.get("skills", []) + facts.get("interests", []))]
    focus = (shared + [t for t in tags if t not in shared])[:2]
    focus = [pretty(t) for t in focus]
    interest = f"I'm interested in {company} because of its focus on {_join(focus)}." if focus else f"I'm interested in {company}'s work in {f['s_sector'].lower()}."
    used.append({"claim": f"{company} focuses on {_join(focus) or f['s_sector'].lower()}", "source": STARTUP, "needs_check": f["s_confidence"] != "source-checked"})

    skills = facts.get("skills") or [s.strip() for s in (profile.get("skills") or "").split(",") if s.strip()][:3]
    rel = ""
    if skills:
        rel = f"My background in {_join(skills[:3])} is relevant to that work"
        used.append({"claim": f"Your skills: {_join(skills[:3])}", "source": ME, "needs_check": False})
        cos = _lines(profile.get("companies", ""))
        if cos:
            rel += f", and I have previously worked at {cos[0]}"
            used.append({"claim": f"You worked at {cos[0]}", "source": ME, "needs_check": False})
        rel += "."
    else:
        warnings.append("Add skills to your profile so the email can explain why you are relevant.")

    role = (profile.get("role") or "").strip()
    role_lc = role[:1].lower() + role[1:] if role and not role[:2].isupper() else role
    role_phrase = role_lc if role_lc else "engineering"
    asks = {
        "internship": f"I'm looking for {role_phrase} opportunities and would be grateful for a 15-minute call, or a pointer to the right person on your team.",
        "advice": f"Would you be open to sharing a few minutes of advice on getting started in {f['s_sector'].lower()}?",
        "networking": f"I'd love to learn from how you built {company}. Would you be open to a short chat?",
    }
    intent = intent if intent in asks else "internship"
    if intent == "internship" and not role:
        warnings.append("Add a target role to your profile to make the ask specific.")
    paras = [f"Hi {first},", opener + " " + interest, rel, asks[intent], f"Thank you for your time,\n{my_name}"]
    body = "\n\n".join(p for p in paras if p)

    subjects = {
        "internship": f"Exploring {role_lc} opportunities at {company}" if role_lc else f"Interested in {company}",
        "advice": f"Quick question about getting started in {f['s_sector'].lower()}",
        "networking": f"Interested in what you're building at {company}",
    }
    subject = subjects[intent]
    if f["confidence"] != "source-checked":
        warnings.append(f"{first}'s role and background come from an unverified record. Confirm them from {company}'s own site before sending.")
    if word_count(body) > 150:
        warnings.append("Draft is long. Cold emails work best under 120 words.")
    return {"subject": subject, "body": body, "facts_used": used, "warnings": warnings, "intent": intent, "engine": "template"}

def polish_with_ollama(draft: dict, founder_first: str) -> dict:
    model = os.getenv("OLLAMA_MODEL", "").strip()
    if not model:
        return draft
    prompt = ("Tighten this cold email without adding any new facts, names, numbers or claims. Keep the greeting and sign-off. "
              'Reply with JSON only: {"subject": "...", "body": "..."}\n\nSubject: ' + draft["subject"] + "\n\n" + draft["body"])
    try:
        req = urllib.request.Request(os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate"),
                                     data=json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json"}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=40) as r:
            out = json.loads(json.loads(r.read().decode()).get("response", "{}"))
        body, subj = str(out.get("body", "")).strip(), str(out.get("subject", "")).strip()
        if body and subj and founder_first in body and "[" not in body and word_count(body) <= 170:
            return {**draft, "subject": subj[:200], "body": body, "engine": "ollama:" + model}
    except Exception:
        pass
    return draft
