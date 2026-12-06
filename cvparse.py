"""CV text extraction -> structured profile facts. Heuristic, local, no network or model."""
from __future__ import annotations
import re

SKILLS = [
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "C", "Go", "Rust", "Kotlin", "Swift", "Dart", "PHP", "Ruby", "Scala", "R", "MATLAB", "SQL",
    "React", "Next.js", "Vue", "Angular", "Svelte", "HTML", "CSS", "Tailwind", "Node.js", "Express", "Flask", "Django", "FastAPI", "Spring Boot",
    "Flutter", "React Native", "Android", "iOS",
    "PostgreSQL", "MySQL", "MongoDB", "Redis", "SQLite", "Firebase", "Supabase", "GraphQL", "REST", "gRPC", "Kafka",
    "AWS", "GCP", "Azure", "Docker", "Kubernetes", "Terraform", "Linux", "Git", "CI/CD",
    "Machine Learning", "Deep Learning", "NLP", "Computer Vision", "LLM", "PyTorch", "TensorFlow", "scikit-learn", "Pandas", "NumPy", "OpenCV", "LangChain", "RAG",
    "Data Structures", "Algorithms", "System Design", "Embedded Systems", "IoT", "Arduino", "Raspberry Pi", "Blockchain", "Solidity", "Figma", "UI/UX", "Data Analysis", "Power BI", "Tableau", "Excel",
]
CITIES = ["Bengaluru", "Bangalore", "Mumbai", "Delhi", "New Delhi", "Gurugram", "Gurgaon", "Noida", "Chennai", "Hyderabad", "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Kochi", "Coimbatore"]
INST = re.compile(r"\b(university|college|institute|iit|nit|iiit|bits|srm|vit|school of|academy|polytechnic)\b", re.I)
ROLE = re.compile(r"\b(intern|engineer|developer|analyst|manager|associate|researcher|research|designer|consultant|lead|trainee|assistant|founder|member|volunteer)\b", re.I)
DATE = re.compile(r"((jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*)?(19|20)\d{2}(\s*[-–—to]+\s*((jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*)?((19|20)\d{2}|present|current|ongoing))?", re.I)
HEAD = {
    "education": re.compile(r"^\s*(education|academics?|academic background)\s*:?\s*$", re.I),
    "experience": re.compile(r"^\s*(work experience|professional experience|experience|employment|internships?)\s*:?\s*$", re.I),
    "skills": re.compile(r"^\s*(technical skills|skills|skills & tools|tech stack|core competencies)\s*:?\s*$", re.I),
    "projects": re.compile(r"^\s*(projects?|personal projects|academic projects)\s*:?\s*$", re.I),
    "interests": re.compile(r"^\s*(interests|hobbies|hobbies & interests|areas of interest)\s*:?\s*$", re.I),
    "other": re.compile(r"^\s*(summary|profile|objective|achievements|awards|certifications?|positions of responsibility|extracurriculars?|publications?)\s*:?\s*$", re.I),
}

def _skill_pattern(skill: str) -> re.Pattern:
    esc = re.escape(skill)
    return re.compile(r"(?<![A-Za-z0-9+#.])" + esc + r"(?![A-Za-z0-9+#])", re.I if len(skill) > 2 else 0)

_SKILL_RE = [(s, _skill_pattern(s)) for s in SKILLS]

def sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"top": []}
    cur = "top"
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        hit = next((k for k, rx in HEAD.items() if rx.match(line)), None)
        if hit:
            cur = hit
            out.setdefault(cur, [])
            continue
        out.setdefault(cur, []).append(line)
    return out

def _clean(line: str) -> str:
    line = re.sub(r"^[\s•\-\*▪●◦·]+", "", line)
    line = DATE.sub("", line)
    line = re.sub(r"\b(cgpa|gpa|percentage)\b.*$", "", line, flags=re.I)
    line = re.sub(r"\s{2,}", " ", line)
    return line.strip(" ,|–-—:;()")

def extract_skills(text: str) -> list[str]:
    return [s for s, rx in _SKILL_RE if rx.search(text)]

def extract_education(secs: dict, text: str) -> list[str]:
    pool = secs.get("education") or [l for l in text.splitlines() if INST.search(l)]
    out = []
    for l in pool:
        if INST.search(l) and len(l) < 160:
            c = _clean(l)
            if 4 < len(c) and c.lower() not in (x.lower() for x in out):
                out.append(c)
    return out[:3]

def extract_companies(secs: dict) -> list[str]:
    out = []
    for l in secs.get("experience", []):
        if re.match(r"^[\s•\-\*▪●◦·]", l) or len(l) > 110:
            continue
        if not (ROLE.search(l) or DATE.search(l)):
            continue
        body = _clean(l)
        cand = ""
        m = re.search(r"\b(?:at|@)\s+([A-Z][\w&.\- ]{1,40})", body)
        if m:
            cand = m.group(1)
        else:
            for seg in re.split(r"\s*[|–—,]\s*|\s+-\s+", body):
                seg = seg.strip()
                if seg and not ROLE.search(seg) and not DATE.search(seg) and len(seg) < 45:
                    cand = seg
                    break
        cand = cand.strip(" .,-")
        if cand and cand.lower() not in (x.lower() for x in out):
            out.append(cand)
    return out[:6]

def extract_interests(secs: dict) -> list[str]:
    out = []
    for l in secs.get("interests", []):
        for part in re.split(r"[,;•|]", re.sub(r"^[\s•\-\*]+", "", l)):
            p = part.strip(" .")
            if 1 < len(p) < 40 and p.lower() not in (x.lower() for x in out):
                out.append(p)
    return out[:8]

def extract_all(text: str) -> dict:
    secs = sections(text)
    top = secs.get("top", [])
    name = ""
    for l in top[:4]:
        if "@" in l or re.search(r"\d", l):
            continue
        words = l.split()
        if 2 <= len(words) <= 4 and all(w[:1].isalpha() for w in words) and len(l) < 40:
            name = l.title() if l.isupper() else l
            break
    em = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", text)
    loc = next((c for c in CITIES if re.search(r"\b" + c + r"\b", text, re.I)), "")
    if loc == "Bangalore":
        loc = "Bengaluru"
    skills_text = " ".join(secs.get("skills", [])) or text
    skills = extract_skills(skills_text)
    for s in extract_skills(text):
        if s not in skills:
            skills.append(s)
    return {
        "name": name, "email": em.group(0) if em else "", "location": loc,
        "education": extract_education(secs, text), "companies": extract_companies(secs),
        "skills": skills[:25], "interests": extract_interests(secs),
        "sections_found": [k for k in secs if k != "top"],
    }
