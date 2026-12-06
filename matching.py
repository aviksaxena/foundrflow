"""Transparent, deterministic matching between a candidate profile and a founder/startup record.
Every point in the score maps to a human-readable reason; the same facts feed the email draft."""
from __future__ import annotations
import re

THEMES = {
    "frontend": {"react", "next.js", "vue", "angular", "svelte", "html", "css", "tailwind", "javascript", "typescript", "frontend", "figma", "ui/ux", "user experience", "design"},
    "backend": {"python", "java", "go", "rust", "node.js", "express", "flask", "django", "fastapi", "spring boot", "php", "ruby", "sql", "postgresql", "mysql", "mongodb", "redis", "sqlite", "graphql", "rest", "grpc", "kafka", "backend", "apis", "api", "databases", "billing systems", "architecture"},
    "ai": {"machine learning", "deep learning", "nlp", "computer vision", "llm", "pytorch", "tensorflow", "scikit-learn", "langchain", "rag", "ai", "ml", "conversational ai", "speech", "chatbots", "ai research", "language models"},
    "data": {"data analysis", "pandas", "numpy", "power bi", "tableau", "data", "analytics", "product analytics", "geospatial", "optimization", "optimisation", "algorithms", "operations research"},
    "infrastructure": {"aws", "gcp", "azure", "docker", "kubernetes", "terraform", "linux", "ci/cd", "infrastructure", "cloud", "devops"},
    "mobile": {"flutter", "react native", "android", "ios", "kotlin", "swift", "dart", "mobile"},
    "hardware": {"embedded systems", "iot", "arduino", "raspberry pi", "hardware", "embedded", "battery", "electric vehicles", "aerospace", "3d printing", "rockets", "satellites"},
    "blockchain": {"blockchain", "solidity"},
}
ROLE_THEMES = {
    "full-stack": ["frontend", "backend"], "full stack": ["frontend", "backend"], "fullstack": ["frontend", "backend"],
    "frontend": ["frontend"], "front-end": ["frontend"], "backend": ["backend"], "back-end": ["backend"],
    "software": ["backend", "frontend"], "sde": ["backend", "frontend"], "web": ["frontend", "backend"],
    "data": ["data", "ai"], "ml": ["ai"], "machine learning": ["ai"], "ai": ["ai"], "mobile": ["mobile"], "android": ["mobile"],
    "devops": ["infrastructure"], "cloud": ["infrastructure"], "embedded": ["hardware"], "product": ["frontend", "data"], "design": ["frontend"],
}

def split_terms(s: str) -> list[str]:
    return [t.strip().lower() for t in re.split(r"[,\n;/|]+", s or "") if t.strip()]

def themes_of(terms) -> set[str]:
    out = set()
    for t in terms:
        for theme, words in THEMES.items():
            if t in words or any(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t) for w in words if len(w) > 3):
                out.add(theme)
    return out

INST_WORDS = re.compile(r"\b(iit|nit|iiit|bits|srm|vit|manipal|amity|university|college|institute|school|academy|polytechnic|iisc)\b", re.I)
DEGREE_START = re.compile(r"^\s*(b\.?\s?tech|m\.?\s?tech|b\.?\s?e\b|m\.?\s?e\b|b\.?\s?sc|m\.?\s?sc|bca|mca|mba|bachelor|master|diploma|ph\.?d)", re.I)

def institution_of(line: str) -> str:
    """Pull the institution out of an education line in either order:
    'IIT Delhi, B.Tech CS' or 'B.Tech in CS - SRM IST, KTR'. Returns '' if none can be told apart."""
    s = re.sub(r"\(.*?\)", " ", line or "").strip()
    parts = [p.strip(" .") for p in re.split(r"\s[-\u2013\u2014]\s|\s\|\s|,|;|\bfrom\b|\bat\b", s, flags=re.I) if p.strip(" .")]
    for p in parts:
        if INST_WORDS.search(p) and not DEGREE_START.match(p):
            return p
    for p in parts:
        if not DEGREE_START.match(p):
            return p
    return ""

def norm_inst(s: str) -> str:
    s = institution_of(s).lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())

def same_institution(a: str, b: str) -> bool:
    na, nb = norm_inst(a), norm_inst(b)
    if not na or not nb:
        return False
    return na == nb or (len(na) > 3 and na in nb) or (len(nb) > 3 and nb in na)

ACRONYMS = {"ai": "AI", "nlp": "NLP", "llm": "LLM", "apis": "APIs", "api": "API", "saas": "SaaS", "iot": "IoT", "ml": "ML", "crm": "CRM", "ui/ux": "UI/UX", "ui": "UI", "ux": "UX"}

def pretty(s: str) -> str:
    return " ".join(ACRONYMS.get(w.lower(), w) for w in s.split(" "))

def _lines(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[\n;]+", s or "") if x.strip()]

def score(profile: dict, f: dict) -> dict:
    """f = founder row joined with startup columns (s_*). Returns score 0-98, reasons, facts."""
    skills = split_terms(profile.get("skills", ""))
    interests = split_terms(profile.get("interests", ""))
    orig = {t.lower(): t for t in (x.strip() for x in re.split(r"[,\n;/|]+", (profile.get("skills", "") or "") + "," + (profile.get("interests", "") or ""))) if t}
    role = (profile.get("role") or "").lower()
    company_terms = split_terms(f["s_tags"]) + split_terms(f["expertise"]) + [f["s_sector"].lower()]
    company_text = " ".join([f["s_tags"], f["s_description"], f["s_sector"], f["expertise"], f["interests"]]).lower()
    c_themes = themes_of(company_terms) | themes_of(re.findall(r"[a-z+#./]+", company_text))
    reasons, facts, pts = [], {}, 0.0

    direct = [s for s in skills if re.search(r"(?<![a-z0-9])" + re.escape(s) + r"(?![a-z0-9])", company_text)]
    p_themes = themes_of(skills)
    shared_themes = sorted(p_themes & c_themes)
    if skills:
        by_theme = {t: [x for x in skills if t in themes_of([x])] for t in shared_themes}
        named = list(direct)
        for t in shared_themes:
            for x in by_theme[t]:
                if x not in named:
                    named.append(x)
        s = min(40.0, len(direct) * 10 + len(shared_themes) * 12)
        pts += s
        if named:
            focus = pretty(" and ".join(shared_themes[:2]) or f["s_sector"].lower())
            reasons.append({"kind": "skills", "points": round(s), "text": "Your " + ", ".join(orig.get(x, x) for x in named[:3]) + " skills fit " + f["s_name"] + "'s " + focus + " work."})
            facts["skills"] = [orig.get(x, x) for x in named[:3]]
    shared_int = [i for i in interests if i in company_text or i in f["s_sector"].lower()]
    if shared_int:
        s = min(20.0, len(shared_int) * 10)
        pts += s
        reasons.append({"kind": "interests", "points": round(s), "text": "You listed " + ", ".join(orig.get(x, x) for x in shared_int[:3]) + ", which overlaps with what they build."})
        facts["interests"] = [orig.get(x, x) for x in shared_int[:3]]
    for edu in _lines(profile.get("education", "")):
        if same_institution(edu, f["education"]):
            pts += 15
            inst = institution_of(f["education"]) or f["education"].split("(")[0].strip()
            reasons.append({"kind": "education", "points": 15, "text": "You both studied at " + inst + "."})
            facts["college"] = inst
            break
    prev_f = split_terms(f["previous"])
    shared_co = [c for c in _lines(profile.get("companies", "")) if c.lower() in prev_f]
    if shared_co:
        pts += 8
        reasons.append({"kind": "company", "points": 8, "text": "You have both worked at " + shared_co[0] + "."})
        facts["company"] = shared_co[0]
    loc = (profile.get("location") or "").strip().lower()
    loc = {"bangalore": "bengaluru", "gurgaon": "gurugram"}.get(loc, loc)
    if loc and loc == f["s_hq"].lower():
        pts += 7
        reasons.append({"kind": "location", "points": 7, "text": "You are in " + f["s_hq"] + ", where " + f["s_name"] + " is based."})
        facts["city"] = f["s_hq"]
    role_th = set()
    for k, v in ROLE_THEMES.items():
        if k in role:
            role_th |= set(v)
    hit = sorted(role_th & c_themes)
    if hit:
        pts += 10
        reasons.append({"kind": "role", "points": 10, "text": "Your target role (" + profile["role"] + ") matches their " + hit[0] + " focus."})
        facts["role_fit"] = hit[0]
    if not reasons:
        reasons.append({"kind": "adjacent", "points": 0, "text": "No direct overlap found yet. Add skills, interests and education to your profile."})
    return {"score": max(0, min(98, round(pts))), "reasons": reasons, "facts": facts}
