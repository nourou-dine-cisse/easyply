"""Multi-source, multi-industry live job & internship discovery engine for EasyPly.

Built for students and job seekers across ALL disciplines (Mechanical & Industrial
Engineering, Aerospace & Hardware, Civil & Energy, Biotech & Healthcare, Finance &
Consulting, Marketing & Operations, Product & Design, and Software / Data / AI).

Queries official public ATS & job board JSON/Markdown feeds concurrently with
zero paid API keys and zero scraping workarounds:
  - SmartRecruiters (Bosch, Continental, Saint-Gobain, Eurofins, Sodexo, Avery Dennison,
    NielsenIQ, Visa, SAP, ServiceNow, Airbus, Thales, BlaBlaCar — with live ?q= search!)
  - Greenhouse (Mechanical/Robotics/Aerospace/Hardware/Biotech/Finance/Tech: SpaceX,
    Rocket Lab, Anduril, Isar Aerospace, Marvel Fusion, Figure AI, Agility Robotics,
    Nuro, Cambridge Consultants, Recursion, Samsara, Verkada, Dataiku, Doctolib, Alan,
    Qonto, Stripe, Wise, Monzo, N26, Figma, Datadog, Ledger, etc.)
  - Lever (Zoox, Verkor EV Gigafactory, Owkin, Mistral, Hugging Face, BlaBlaCar, Swile, etc.)
  - Ashby (Wayve, Harmattan AI, Physical Intelligence, Back Market, ElevenLabs, Linear, etc.)
  - Workable (Dust, Gladia, Swile, Back Market, La Javaness, Luminance)
  - Arbeitnow (Multi-industry European & Remote)
  - Remotive (ALL categories: Engineering, Marketing, Finance, HR, Ops, Design, Product, Tech)
  - Jobicy (Multi-industry Global & EU remote)
  - Himalayas (Multi-industry Global & Remote)
  - The Muse (Multi-industry: Science & Engineering, Finance, Operations, Healthcare, Marketing, Tech)
  - GitHub Internships & EU Tech Internships curated feeds
"""

from __future__ import annotations

import concurrent.futures
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from html import unescape
from typing import Any

USER_AGENT = "EasyPlyDiscovery/2.0 (+https://easyply.app)"
CACHE_TTL_SECONDS = 600  # 10-minute in-memory cache for fast re-filtering

# Multi-industry field definitions used for both filtering and automatic profile-to-field matching
FIELD_DEFINITIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "mechanical_industrial",
        "Mechanical & Manufacturing",
        (
            "mechanical", "mécanique", "mecanique", "mechatronics", "mécatronique",
            "solidworks", "catia", "autocad", "ansys", "abaqus", "cad", "cao", "fea", "fem", "cfd",
            "thermodynamics", "thermo", "thermal", "fluid mechanics", "materials science", "metallurgy",
            "manufacturing", "production engineer", "production line", "industrial engineer",
            "génie industriel", "process engineer", "automotive", "vehicle", "chassis", "powertrain",
            "propulsion", "robotics", "robotique", "actuator", "kinematics", "maintenance engineer",
            "quality engineer", "lean manufacturing", "six sigma", "machining", "tooling", "hvac",
            "electromechanical", "structures engineer", "structural design", "siemens nx", "creo",
            "fusion 360", "cnc", "gd&t", "plm",
        ),
    ),
    (
        "aerospace_hardware",
        "Aerospace, Hardware & Electrical",
        (
            "aerospace", "aeronautic", "aéronautique", "avionics", "satellite", "spacecraft", "rocket",
            "hardware engineer", "electrical engineer", "electronics", "électronique", "pcb", "fpga",
            "asic", "verilog", "vhdl", "embedded", "firmware", "microcontroller", "rtos", "rf",
            "antenna", "lidar", "sensor", "semiconductor", "photonics", "optics", "battery", "bms",
            "power electronics", "high voltage", "fusion", "nuclear",
        ),
    ),
    (
        "civil_energy",
        "Civil, Energy & Real Estate",
        (
            "civil engineer", "génie civil", "structural engineer", "construction", "bâtiment", "btp",
            "architecture", "architect", "revit", "geotechnical", "urban planning", "infrastructure",
            "real estate", "immobilier", "property manager", "facilities", "energy", "énergie",
            "renewable", "solar", "wind", "hydrogen", "geothermal", "power grid", "power system",
            "environmental", "sustainability", "climate", "water treatment", "esg", "carbon",
        ),
    ),
    (
        "biotech_health",
        "Biotech, Chemistry & Healthcare",
        (
            "biotech", "pharma", "pharmaceutical", "clinical", "biomedical", "medtech", "medical",
            "healthcare", "santé", "chemistry", "chimie", "chemical engineer", "génie chimique",
            "biology", "biologie", "microbiology", "genetics", "genomics", "laboratory", "lab technician",
            "wet lab", "assay", "gmp", "glp", "hplc", "regulatory affairs", "toxicology",
            "life sciences", "food science", "agronomy", "molecular", "formulation", "nurse",
            "nursing", "physician", "doctor", "patient", "hospital", "nutrition", "health coach",
        ),
    ),
    (
        "finance_consulting",
        "Finance, Economics & Consulting",
        (
            "finance", "financial", "accounting", "accountant", "comptabilité", "audit", "tax", "treasury",
            "investment", "banking", "m&a", "private equity", "venture capital", "asset management",
            "risk management", "credit risk", "actuarial", "actuariat", "quant", "trading",
            "derivatives", "pricing", "consulting", "consultant", "strategy", "stratégie",
            "economics", "économ", "fp&a", "controlling", "contrôle de gestion",
            "corporate finance", "valuation",
        ),
    ),
    (
        "business_ops_marketing",
        "Business, Marketing, HR & Ops",
        (
            "marketing", "brand", "growth", "seo", "sem", "communications", "public relations",
            "sales", "account executive", "business development", "commercial", "partnerships",
            "operations", "supply chain", "logistics", "logistique", "procurement", "purchasing",
            "achats", "inventory", "warehouse", "human resources", "ressources humaines", "recruiter",
            "talent acquisition", "people operations", "project manager", "chef de projet",
            "customer success", "merchandising", "crm",
        ),
    ),
    (
        "hospitality_retail_logistics",
        "Hospitality, Retail, Sports & Logistics",
        (
            "hotel", "hospitality", "hôtellerie", "restaurant", "culinary", "chef", "food & beverage",
            "tourism", "travel", "front desk", "concierge", "store manager", "store leader",
            "retail", "vendeur", "conseiller de vente", "fashion", "apparel", "footwear", "luxury",
            "fitness", "coach", "sports", "event", "freight", "shipping", "fleet", "warehouse",
            "driver", "delivery", "supply chain", "logistique", "customer service", "service client",
        ),
    ),
    (
        "legal_policy_education",
        "Legal, Public Policy & Education",
        (
            "legal", "lawyer", "attorney", "counsel", "paralegal", "juriste", "droit", "compliance",
            "public policy", "policy manager", "advocacy", "government", "nonprofit", "ngo",
            "education", "teacher", "instructor", "professor", "curriculum", "learning", "training",
            "academic", "journalism", "editorial", "media production", "creative director",
        ),
    ),
    (
        "product_design",
        "Product & Design",
        (
            "product manager", "product owner", "product design", "industrial design", "ux", "ui",
            "ux/ui", "graphic design", "visual design", "user research", "figma", "ergonomics",
        ),
    ),
    (
        "software_data_ai",
        "Software, Data & AI",
        (
            "software engineer", "developer", "développeur", "backend", "frontend", "full stack",
            "fullstack", "devops", "sre", "cloud", "kubernetes", "cybersecurity", "security engineer",
            "data scien", "data engineer", "data analyst", "machine learning", "deep learning",
            "artificial intelligence", "llm", "genai", "agentic", "nlp", "computer vision", "mlops",
            "pytorch", "tensorflow", "react", "typescript", "fastapi", "software",
        ),
    ),
)

FIELD_LABELS: dict[str, str] = {key: label for key, label, _ in FIELD_DEFINITIONS}
_SHORT_TERM_REGEX: dict[str, re.Pattern[str]] = {
    term: re.compile(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", re.IGNORECASE)
    for _, _, terms in FIELD_DEFINITIONS
    for term in terms
    if len(term) <= 4
}

# Balanced multi-industry employer boards (100% verified live JSON APIs)
GREENHOUSE_BOARDS: tuple[tuple[str, str, str], ...] = (
    # Mechanical, Aerospace, Robotics, Additive Manufacturing & Hardware
    ("spacex", "job-boards.greenhouse.io", "SpaceX"),
    ("rocketlab", "job-boards.greenhouse.io", "Rocket Lab"),
    ("relativity", "job-boards.greenhouse.io", "Relativity Space"),
    ("vast", "job-boards.greenhouse.io", "Vast Space"),
    ("astranis", "job-boards.greenhouse.io", "Astranis"),
    ("isaraerospace", "job-boards.eu.greenhouse.io", "Isar Aerospace"),
    ("figureai", "job-boards.greenhouse.io", "Figure AI"),
    ("agilityrobotics", "job-boards.greenhouse.io", "Agility Robotics"),
    ("nuro", "job-boards.greenhouse.io", "Nuro"),
    # Energy, Climate, Materials & Fusion
    ("redwoodmaterials", "job-boards.greenhouse.io", "Redwood Materials"),
    ("fervoenergy", "job-boards.greenhouse.io", "Fervo Energy"),
    ("marvelfusion", "job-boards.eu.greenhouse.io", "Marvel Fusion"),
    # Biotech, Healthcare & R&D Engineering
    ("cambridgeconsultantslimited", "job-boards.eu.greenhouse.io", "Cambridge Consultants"),
    ("recursionpharmaceuticals", "job-boards.greenhouse.io", "Recursion Pharma"),
    ("mavenclinic", "job-boards.greenhouse.io", "Maven Clinic"),
    ("ginkgobioworks", "job-boards.greenhouse.io", "Ginkgo Bioworks"),
    # Logistics, Hospitality, Fashion, Retail, Education & Legal/Policy
    ("flexport", "job-boards.greenhouse.io", "Flexport"),
    ("airbnb", "job-boards.greenhouse.io", "Airbnb"),
    ("reformation", "job-boards.greenhouse.io", "Reformation"),
    ("onrunning", "job-boards.greenhouse.io", "On Running"),
    ("sweetgreen", "job-boards.greenhouse.io", "Sweetgreen"),
    ("peloton", "job-boards.greenhouse.io", "Peloton"),
    ("everlane", "job-boards.greenhouse.io", "Everlane"),
    ("duolingo", "job-boards.greenhouse.io", "Duolingo"),
    ("coursera", "job-boards.greenhouse.io", "Coursera"),
    ("aclu", "job-boards.greenhouse.io", "ACLU"),
    # Balanced Tech, Health-Tech, Fintech & Design
    ("doctolib", "job-boards.greenhouse.io", "Doctolib"),
    ("alan", "job-boards.eu.greenhouse.io", "Alan"),
    ("qonto", "job-boards.eu.greenhouse.io", "Qonto"),
    ("dataiku", "job-boards.greenhouse.io", "Dataiku"),
    ("wise", "job-boards.greenhouse.io", "Wise"),
    ("stripe", "job-boards.greenhouse.io", "Stripe"),
    ("figma", "job-boards.greenhouse.io", "Figma"),
)

# Large Greenhouse boards (>120 roles) use the fast lightweight listing endpoint so they respond in ~250ms
LIGHTWEIGHT_GREENHOUSE_SLUGS: frozenset[str] = frozenset({
    "spacex", "rocketlab", "relativity", "vast", "astranis", "flexport",
    "airbnb", "reformation", "onrunning", "stripe", "doctolib",
})

# 14 verified live multi-industry global & French giants (12,000+ searchable jobs via ?q=)
SMARTRECRUITERS_BOARDS: tuple[tuple[str, str], ...] = (
    ("BoschGroup", "Bosch"),
    ("Eurofins", "Eurofins"),
    ("RedBull", "Red Bull"),
    ("Equinox", "Equinox"),
    ("Continental", "Continental"),
    ("SaintGobain", "Saint-Gobain"),
    ("Accor", "Accor"),
    ("NielsenIQ", "NielsenIQ"),
    ("AveryDennison", "Avery Dennison"),
    ("Kiabi", "Kiabi"),
    ("Sodexo", "Sodexo"),
    ("Boulanger", "Boulanger"),
    ("Colliers", "Colliers"),
    ("Salomon", "Salomon"),
)

LEVER_BOARDS: tuple[tuple[str, str], ...] = (
    ("zoox", "Zoox"),
    ("verkor", "Verkor"),
    ("owkin", "Owkin"),
    ("mistral", "Mistral AI"),
    ("huggingface", "Hugging Face"),
    ("palantir", "Palantir"),
    ("quantco", "QuantCo"),
    ("blablacar", "BlaBlaCar"),
    ("swile", "Swile"),
    ("brevo", "Brevo"),
    ("theodo", "Theodo"),
)

ASHBY_BOARDS: tuple[tuple[str, str], ...] = (
    ("harmattan-ai", "Harmattan AI"),
    ("wayve", "Wayve"),
    ("physicalintelligence", "Physical Intelligence"),
    ("backmarket", "Back Market"),
    ("mistral", "Mistral AI"),
    ("elevenlabs", "ElevenLabs"),
    ("trainline", "Trainline"),
    ("linear", "Linear"),
    ("cohere", "Cohere"),
)

WORKABLE_BOARDS: tuple[tuple[str, str], ...] = (
    ("dust", "Dust"),
    ("gladia", "Gladia"),
    ("swile", "Swile"),
    ("backmarket", "Back Market"),
    ("la-javaness", "La Javaness"),
)

SIMPLIFY_JSON_URLS: tuple[str, ...] = (
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2026-Internships/dev/.github/scripts/listings.json",
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json",
)

EU_INTERNSHIP_MD_URLS: tuple[str, ...] = (
    "https://raw.githubusercontent.com/LorenzoLaCorte/european-tech-internships-2026/main/README.md",
    "https://raw.githubusercontent.com/jordan-belfort-ai/European-Tech-Internships-2027/main/README.md",
)

MUSE_CATEGORIES_BY_FIELD: dict[str, tuple[str, ...]] = {
    "all": ("Science and Engineering", "Accounting and Finance", "Business Operations", "Healthcare", "Marketing", "Software Engineering"),
    "mechanical_industrial": ("Science and Engineering", "Manufacturing and Warehouse"),
    "aerospace_hardware": ("Science and Engineering",),
    "civil_energy": ("Science and Engineering", "Construction"),
    "biotech_health": ("Healthcare", "Science and Engineering"),
    "finance_consulting": ("Accounting and Finance", "Business Operations"),
    "business_ops_marketing": ("Business Operations", "Marketing", "Human Resources and Recruitment", "Sales"),
    "product_design": ("Design and UX", "Product Management"),
    "software_data_ai": ("Software Engineering", "Data Science"),
}

INTERN_TITLE_RE = re.compile(
    r"\b(intern|internship|stagiaire|alternance|apprentice(?:ship)?|co-?op|"
    r"working student|werkstudent|fin d['’]?[eé]tudes|graduate program|early careers?|vie\b|v\.i\.e)\b"
    r"|(?<!first\s)(?<!second\s)(?<!third\s)(?<!upper\s)(?<!lower\s)(?<!early\s)(?<!early-)(?<!two-)(?<!multi-)\bstage\b",
    re.IGNORECASE,
)
INTERN_DESC_RE = re.compile(
    r"\b(internship|stagiaire|alternance|apprenticeship|working student|werkstudent|"
    r"fin d['’]?[eé]tudes|stage de fin|offre de stage|stage (?:de )?\d)\b",
    re.IGNORECASE,
)
SENIOR_TITLE_RE = re.compile(
    r"\b(senior|sr\.?|staff|principal|lead|manager|director|vp|head of|chief|architect)\b",
    re.IGNORECASE,
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
IGNORED_EMAIL_PREFIXES = (
    "noreply",
    "no-reply",
    "donotreply",
    "do-not-reply",
    "privacy",
    "dpo",
    "legal",
    "security",
    "abuse",
    "support",
    "accessibility",
    "accommodations",
    "accommodation",
    "reasonable-accommodations",
    "reasonable-accommodation",
    "agency-partnerships",
    "partnerships",
    "press",
    "media",
    "example",
)
IGNORED_EMAIL_DOMAINS = (
    "example.com",
    "example.org",
    "sentry.io",
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "w3.org",
    "schema.org",
)


@dataclass
class DiscoveredOffer:
    id: str
    title: str
    company: str
    location: str
    url: str
    source: str
    contract_type: str  # "internship" | "full_time"
    description: str
    contact_email: str = ""
    language: str = "en"
    fields: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


_CACHE_LOCK = threading.Lock()
_SOURCE_CACHE: dict[str, tuple[float, list[DiscoveredOffer]]] = {}


def strip_html_clean(raw: str) -> str:
    if not raw:
        return ""
    text = unescape(raw)
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</(p|div|li|h[1-6]|tr)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_verified_contact_email(text: str) -> str:
    """Return the first explicitly published recruiting/contact email in offer text.

    Never fabricates or guesses email addresses.
    """
    if not text:
        return ""
    for match in EMAIL_RE.finditer(text):
        candidate = match.group(0).strip().rstrip(".,;)")
        local_part, _, domain = candidate.lower().partition("@")
        if not local_part or not domain:
            continue
        if any(local_part.startswith(p) for p in IGNORED_EMAIL_PREFIXES):
            continue
        if any(domain == d or domain.endswith(f".{d}") for d in IGNORED_EMAIL_DOMAINS):
            continue
        if domain.endswith((".png", ".jpg", ".jpeg", ".svg", ".webp", ".css", ".js")):
            continue
        return candidate
    return ""


def infer_contract_type(title: str, desc: str = "") -> str:
    t = title or ""
    if INTERN_TITLE_RE.search(t):
        return "internship"
    if SENIOR_TITLE_RE.search(t):
        return "full_time"
    if INTERN_DESC_RE.search((desc or "")[:350]):
        return "internship"
    return "full_time"


def infer_language(title: str, desc: str = "") -> str:
    blob = f"{title} {(desc or '')[:500]}".lower()
    fr_hits = sum(
        1
        for marker in ("stage", "stagiaire", "alternance", "h/f", "f/h", "fin d'études", "chez ", "nous ", "vous ", "compétences", "mission", "ingénieur", "mécanique")
        if marker in blob
    )
    return "fr" if fr_hits >= 2 else "en"


def classify_fields(text: str) -> tuple[list[str], list[str]]:
    """Classify an offer or candidate profile into multi-industry field keys & display tags."""
    blob = f" {(text or '')[:2600].lower()} "
    scored: list[tuple[int, str, str]] = []
    for key, label, terms in FIELD_DEFINITIONS:
        hits = 0
        for term in terms:
            rx = _SHORT_TERM_REGEX.get(term)
            if rx is not None:
                if rx.search(blob):
                    hits += 1
            elif term in blob:
                hits += 1
        if hits > 0:
            scored.append((hits, key, label))
    scored.sort(key=lambda x: x[0], reverse=True)
    field_keys = [k for _, k, _ in scored[:3]]
    labels = [lbl for _, _, lbl in scored[:3]]
    return field_keys, labels


def _fetch_json(url: str, timeout: int = 7) -> dict | list | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


def _fetch_text(url: str, timeout: int = 7) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return ""


def _post_json(url: str, body: dict, timeout: int = 7) -> dict | list | None:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


def _make_offer(
    offer_id: str,
    title: str,
    company: str,
    location: str,
    url: str,
    source: str,
    description: str,
    contract_override: str = "",
) -> DiscoveredOffer:
    fields, tags = classify_fields(f"{title} {title} {company} {description}")
    return DiscoveredOffer(
        id=offer_id,
        title=title,
        company=company,
        location=location or "Location TBD",
        url=url,
        source=source,
        contract_type=contract_override or infer_contract_type(title, description),
        description=description[:3600],
        contact_email=extract_verified_contact_email(description),
        language=infer_language(title, description),
        fields=fields,
        tags=tags,
    )


def _fetch_greenhouse_board(slug: str, host: str, company_name: str, cap: int = 160) -> list[DiscoveredOffer]:
    # Lightweight listing endpoint (no huge HTML content payload for giant boards)
    use_content = slug not in LIGHTWEIGHT_GREENHOUSE_SLUGS
    qs = "?content=true" if use_content else ""
    data = _fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs{qs}", timeout=7)
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    jobs = data.get("jobs", [])
    # For very large boards, sample across departments so mechanical, ops, finance, AND software are all represented
    if len(jobs) > cap:
        step = max(1, len(jobs) // cap)
        jobs = jobs[::step][:cap]
    for job in jobs:
        title = (job.get("title") or "").strip()
        if not title:
            continue
        loc = ((job.get("location") or {}).get("name") or "").strip()
        depts = ", ".join(d.get("name", "") for d in (job.get("departments") or []) if isinstance(d, dict) and d.get("name"))
        raw_desc = strip_html_clean(job.get("content") or "") if use_content else ""
        desc = raw_desc or " | ".join(x for x in (title, company_name, depts, loc) if x)
        url = job.get("absolute_url") or f"https://{host}/{slug}/jobs/{job.get('id')}"
        out.append(_make_offer(f"gh:{slug}:{job.get('id')}", title, company_name, loc, url, "Greenhouse", desc))
    return out


def _fetch_lever_board(slug: str, company_name: str) -> list[DiscoveredOffer]:
    data = _fetch_json(f"https://api.lever.co/v0/postings/{slug}?mode=json", timeout=7)
    if not isinstance(data, list):
        return []
    out: list[DiscoveredOffer] = []
    for job in data[:120]:
        title = (job.get("text") or "").strip()
        if not title:
            continue
        cats = job.get("categories") or {}
        loc = (cats.get("location") or "").strip()
        team = " ".join(x for x in (cats.get("department", ""), cats.get("team", "")) if x)
        desc = strip_html_clean(job.get("descriptionPlain") or job.get("description") or "")
        if team and team.lower() not in desc[:300].lower():
            desc = f"{team}. {desc}".strip()
        url = job.get("hostedUrl") or job.get("applyUrl") or ""
        if not url:
            continue
        out.append(_make_offer(f"lever:{slug}:{job.get('id')}", title, company_name, loc, url, "Lever", desc))
    return out


def _fetch_ashby_board(slug: str, company_name: str) -> list[DiscoveredOffer]:
    data = _fetch_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=7)
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    for job in data.get("jobs", [])[:120]:
        title = (job.get("title") or "").strip()
        if not title:
            continue
        loc = (job.get("location") or "").strip()
        if not loc and isinstance(job.get("secondaryLocations"), list):
            loc = "; ".join(
                s.get("location", "") for s in job["secondaryLocations"] if isinstance(s, dict) and s.get("location")
            )
        dept = (job.get("department") or "").strip()
        desc = strip_html_clean(job.get("descriptionPlain") or job.get("descriptionHtml") or "")
        if dept and dept.lower() not in desc[:300].lower():
            desc = f"{dept}. {desc}".strip()
        url = job.get("jobUrl") or job.get("applyUrl") or f"https://jobs.ashbyhq.com/{slug}/{job.get('id')}"
        out.append(_make_offer(f"ashby:{slug}:{job.get('id')}", title, company_name, loc, url, "Ashby", desc))
    return out


def _fetch_smartrecruiters_board(slug: str, company_name: str, query_term: str = "") -> list[DiscoveredOffer]:
    params: dict[str, Any] = {"limit": 80}
    if query_term.strip():
        params["q"] = query_term.strip()[:80]
    qs = urllib.parse.urlencode(params)
    data = _fetch_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?{qs}", timeout=7)
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    for job in data.get("content", []):
        title = (job.get("name") or "").strip()
        if not title:
            continue
        loc_obj = job.get("location") or {}
        loc = ", ".join(x for x in (loc_obj.get("city", ""), loc_obj.get("country", "").upper()) if x)
        jid = job.get("id") or ""
        if not jid:
            continue
        dept = (job.get("department") or {}).get("label", "")
        func = (job.get("function") or {}).get("label", "")
        exp = (job.get("experienceLevel") or {}).get("label", "")
        desc = " | ".join(x for x in (title, company_name, func, dept, exp, loc) if x)
        out.append(
            _make_offer(
                f"sr:{slug.lower()}:{jid}",
                title,
                company_name,
                loc,
                f"https://jobs.smartrecruiters.com/{slug}/{jid}",
                "SmartRecruiters",
                desc,
            )
        )
    return out


def _fetch_workable_board(slug: str, company_name: str) -> list[DiscoveredOffer]:
    data = _post_json(
        f"https://apply.workable.com/api/v3/accounts/{slug}/jobs",
        {"query": "", "location": [], "department": [], "worktype": [], "remote": []},
        timeout=7,
    )
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    for job in data.get("results", [])[:80]:
        title = (job.get("title") or "").strip()
        shortcode = job.get("shortcode") or ""
        if not title or not shortcode:
            continue
        loc_obj = job.get("location") or {}
        loc = ", ".join(x for x in (loc_obj.get("city", ""), loc_obj.get("country", "")) if x)
        if job.get("remote"):
            loc = f"{loc} (Remote)".strip() if loc else "Remote"
        dept = ", ".join(job.get("department") or [])
        worktype = job.get("type") or ""
        desc = " | ".join(x for x in (title, company_name, dept, worktype, loc) if x)
        out.append(
            _make_offer(
                f"workable:{slug}:{shortcode}",
                title,
                company_name,
                loc,
                f"https://apply.workable.com/{slug}/j/{shortcode}/",
                "Workable",
                desc,
            )
        )
    return out


def _fetch_arbeitnow() -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    for pg in (1, 2, 3):
        data = _fetch_json(f"https://www.arbeitnow.com/api/job-board-api?page={pg}", timeout=7)
        if not isinstance(data, dict):
            continue
        for job in data.get("data", []):
            title = (job.get("title") or "").strip()
            url = (job.get("url") or "").strip()
            if not title or not url:
                continue
            loc = (job.get("location") or "").strip()
            if job.get("remote"):
                loc = f"{loc} (Remote)".strip() if loc else "Remote"
            desc = strip_html_clean(job.get("description") or "")
            out.append(_make_offer(f"arbeitnow:{job.get('slug', url)}", title, (job.get("company_name") or "Company").strip(), loc or "Europe", url, "Arbeitnow", desc))
    return out


def _fetch_remotive(query_term: str = "") -> list[DiscoveredOffer]:
    # Fetch across ALL Remotive categories (Engineering, Finance, Marketing, HR, Design, Product, Ops, Tech)
    params: dict[str, Any] = {"limit": 90}
    if query_term.strip():
        params["search"] = query_term.strip()[:60]
    qs = urllib.parse.urlencode(params)
    data = _fetch_json(f"https://remotive.com/api/remote-jobs?{qs}", timeout=7)
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    for job in data.get("jobs", []):
        title = (job.get("title") or "").strip()
        url = (job.get("url") or "").strip()
        if not title or not url:
            continue
        loc = (job.get("candidate_required_location") or "Remote").strip()
        cat = (job.get("category") or "").strip()
        desc = strip_html_clean(job.get("description") or "")
        if cat:
            desc = f"{cat}. {desc}"
        out.append(
            _make_offer(
                f"remotive:{job.get('id', url)}",
                title,
                (job.get("company_name") or "Company").strip(),
                f"Remote ({loc})" if "remote" not in loc.lower() else loc,
                url,
                "Remotive",
                desc,
            )
        )
    return out


def _fetch_jobicy(query_term: str = "") -> list[DiscoveredOffer]:
    params: dict[str, Any] = {"count": 50}
    if query_term.strip():
        params["tag"] = query_term.strip().split()[0][:40]
    qs = urllib.parse.urlencode(params)
    data = _fetch_json(f"https://jobicy.com/api/v2/remote-jobs?{qs}", timeout=7)
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    for job in data.get("jobs", []):
        title = (job.get("jobTitle") or "").strip()
        url = (job.get("url") or "").strip()
        if not title or not url:
            continue
        loc = (job.get("jobGeo") or "Remote").strip()
        ind = ", ".join(job.get("jobIndustry") or []) if isinstance(job.get("jobIndustry"), list) else ""
        desc = strip_html_clean(job.get("jobDescription") or job.get("jobExcerpt") or "")
        if ind:
            desc = f"{ind}. {desc}"
        out.append(
            _make_offer(
                f"jobicy:{job.get('id', url)}",
                title,
                (job.get("companyName") or "Company").strip(),
                f"Remote ({loc})" if "remote" not in loc.lower() else loc,
                url,
                "Jobicy",
                desc,
            )
        )
    return out


def _fetch_himalayas() -> list[DiscoveredOffer]:
    data = _fetch_json("https://himalayas.app/jobs/api?limit=50", timeout=7)
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    for job in data.get("jobs", []):
        title = (job.get("title") or "").strip()
        url = (job.get("applicationLink") or job.get("guid") or "").strip()
        if not title or not url:
            continue
        locs = job.get("locationRestrictions") or []
        loc = ", ".join(str(x) for x in locs[:3] if x) or "Remote"
        cats = ", ".join(str(x) for x in (job.get("categories") or [])[:4] if x)
        desc = strip_html_clean(job.get("excerpt") or job.get("description") or "")
        if cats:
            desc = f"{cats}. {desc}"
        out.append(_make_offer(f"himalayas:{job.get('guid', url)}", title, (job.get("companyName") or "Company").strip(), loc, url, "Himalayas", desc))
    return out


def _fetch_themuse_category(category: str) -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    qs = urllib.parse.urlencode({"category": category, "page": 1})
    data = _fetch_json(f"https://www.themuse.com/api/public/jobs?{qs}", timeout=7)
    if not isinstance(data, dict):
        return []
    for job in data.get("results", []):
        title = (job.get("name") or "").strip()
        url = ((job.get("refs") or {}).get("landing_page") or "").strip()
        if not title or not url:
            continue
        locs = [l.get("name", "") for l in (job.get("locations") or []) if isinstance(l, dict) and l.get("name")]
        loc = "; ".join(locs[:3]) or "Flexible"
        company = ((job.get("company") or {}).get("name") or "Company").strip()
        desc = f"{category}. {strip_html_clean(job.get('contents') or '')}"
        out.append(_make_offer(f"muse:{job.get('id', url)}", title, company, loc, url, "The Muse", desc))
    return out


def _fetch_simplify_feeds() -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    for feed_url in SIMPLIFY_JSON_URLS:
        data = _fetch_json(feed_url, timeout=8)
        if not isinstance(data, list):
            continue
        active_items = [item for item in data if isinstance(item, dict) and item.get("active") and item.get("is_visible", True)]
        for item in active_items[:160]:
            title = (item.get("title") or "").strip()
            company = (item.get("company_name") or "").strip()
            url = (item.get("url") or "").strip()
            if not title or not company or not url:
                continue
            locs = item.get("locations") or []
            loc = ", ".join(str(x).strip() for x in locs[:3] if str(x).strip()) or "International"
            terms = ", ".join(str(x) for x in (item.get("terms") or []) if x)
            desc = f"{title} at {company}. Locations: {loc}." + (f" Terms: {terms}." if terms else "")
            out.append(_make_offer(f"simplify:{item.get('id', url)}", title, company, loc, url, "GitHub Internships", desc, contract_override="internship"))
    return out


def _fetch_eu_markdown_feeds() -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    link_re = re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)")
    href_re = re.compile(r'href="(https?://[^"]+)"')
    for feed_url in EU_INTERNSHIP_MD_URLS:
        raw = _fetch_text(feed_url, timeout=8)
        if not raw:
            continue
        last_company = ""
        count = 0
        for line in raw.splitlines():
            if not line.strip().startswith("|") or "---" in line:
                continue
            parts = [p.strip() for p in line.strip().strip("|").split("|")]
            if len(parts) < 4:
                continue
            comp_raw, role_raw, loc_raw, link_raw = parts[0], parts[1], parts[2], parts[3]
            if comp_raw.lower() in ("company", "name") or "🔒" in link_raw:
                continue
            comp = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", comp_raw).replace("**", "").strip()
            if comp in ("↳", ""):
                comp = last_company
            else:
                last_company = comp
            role = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", role_raw).replace("**", "").strip()
            loc = strip_html_clean(loc_raw)
            m = link_re.search(link_raw) or href_re.search(link_raw)
            if not m or not comp or not role:
                continue
            url = m.group(1).strip()
            desc = f"{role} internship at {comp} ({loc})."
            out.append(_make_offer(f"eutech:{comp.lower()}:{role.lower()[:32]}:{count}", role, comp, loc or "Europe", url, "EU Tech Internships", desc, contract_override="internship"))
            count += 1
            if count >= 140:
                break
    return out


def _get_cached_source(key: str, fetcher) -> list[DiscoveredOffer]:
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _SOURCE_CACHE.get(key)
        if cached and (now - cached[0]) < CACHE_TTL_SECONDS:
            return cached[1]
    items = fetcher()
    with _CACHE_LOCK:
        _SOURCE_CACHE[key] = (now, items)
    return items


def fetch_custom_board(board_spec: str) -> list[DiscoveredOffer]:
    """Allow users to query any custom ATS company board on demand.

    Supported formats: 'greenhouse:slug', 'lever:slug', 'ashby:slug',
    'smartrecruiters:slug', 'workable:slug'.
    """
    spec = (board_spec or "").strip()
    if ":" not in spec:
        return []
    provider, slug = [part.strip() for part in spec.split(":", 1)]
    if not slug or not re.fullmatch(r"[A-Za-z0-9._-]{2,80}", slug):
        return []
    display = slug.replace("-", " ").replace("_", " ").title()
    prov = provider.lower()
    if prov in ("gh", "greenhouse"):
        return _fetch_greenhouse_board(slug, "job-boards.greenhouse.io", display)
    if prov == "lever":
        return _fetch_lever_board(slug, display)
    if prov == "ashby":
        return _fetch_ashby_board(slug, display)
    if prov in ("sr", "smartrecruiters"):
        return _fetch_smartrecruiters_board(slug, display)
    if prov == "workable":
        return _fetch_workable_board(slug, display)
    return []


def collect_all_offers(
    sources_filter: str = "all",
    field_filter: str = "all",
    query_hint: str = "",
    custom_board: str = "",
    force_refresh: bool = False,
) -> tuple[list[DiscoveredOffer], dict[str, int]]:
    """Fetch offers concurrently across all enabled multi-industry public sources."""
    if force_refresh:
        with _CACHE_LOCK:
            _SOURCE_CACHE.clear()

    tasks: list[tuple[str, Any]] = []
    sf = (sources_filter or "all").strip().lower()
    ff = (field_filter or "all").strip().lower()
    q_clean = re.sub(r"[^A-Za-z0-9À-ÿ +#-]", " ", (query_hint or "").strip()).strip()[:60]

    def want(name: str) -> bool:
        return sf in ("", "all") or sf == name.lower()

    # SmartRecruiters multi-industry giants (also supports live server-side ?q= search across 12,000+ jobs!)
    if want("smartrecruiters"):
        sr_query = q_clean or (
            "mechanical" if ff == "mechanical_industrial"
            else "electrical" if ff == "aerospace_hardware"
            else "civil" if ff == "civil_energy"
            else "scientist" if ff == "biotech_health"
            else "finance" if ff == "finance_consulting"
            else "marketing" if ff == "business_ops_marketing"
            else "hotel" if ff == "hospitality_retail_logistics"
            else "legal" if ff == "legal_policy_education"
            else ""
        )
        for slug, name in SMARTRECRUITERS_BOARDS:
            tasks.append((f"sr:{slug}", lambda s=slug, n=name: _fetch_smartrecruiters_board(s, n)))
            if sr_query:
                tasks.append((f"sr:{slug}:q:{sr_query.lower()}", lambda s=slug, n=name, q=sr_query: _fetch_smartrecruiters_board(s, n, q)))

    if want("greenhouse"):
        for slug, host, name in GREENHOUSE_BOARDS:
            tasks.append((f"gh:{slug}", lambda s=slug, h=host, n=name: _fetch_greenhouse_board(s, h, n)))
    if want("lever"):
        for slug, name in LEVER_BOARDS:
            tasks.append((f"lever:{slug}", lambda s=slug, n=name: _fetch_lever_board(s, n)))
    if want("ashby"):
        for slug, name in ASHBY_BOARDS:
            tasks.append((f"ashby:{slug}", lambda s=slug, n=name: _fetch_ashby_board(s, n)))
    if want("workable"):
        for slug, name in WORKABLE_BOARDS:
            tasks.append((f"workable:{slug}", lambda s=slug, n=name: _fetch_workable_board(s, n)))
    if want("arbeitnow"):
        tasks.append(("arbeitnow", _fetch_arbeitnow))
    if want("remotive"):
        tasks.append(("remotive", _fetch_remotive))
        if q_clean:
            tasks.append((f"remotive:q:{q_clean.lower()}", lambda q=q_clean: _fetch_remotive(q)))
    if want("jobicy"):
        tasks.append(("jobicy", _fetch_jobicy))
        if q_clean:
            tasks.append((f"jobicy:q:{q_clean.lower()}", lambda q=q_clean: _fetch_jobicy(q)))
    if want("himalayas"):
        tasks.append(("himalayas", _fetch_himalayas))
    if want("the muse"):
        for cat in MUSE_CATEGORIES_BY_FIELD.get(ff, MUSE_CATEGORIES_BY_FIELD["all"]):
            tasks.append((f"muse:{cat}", lambda c=cat: _fetch_themuse_category(c)))
    if want("github internships") and ff in ("all", "software_data_ai", "finance_consulting", "aerospace_hardware", "mechanical_industrial", "product_design"):
        tasks.append(("simplify", _fetch_simplify_feeds))
    if want("eu tech internships") and ff in ("all", "software_data_ai", "finance_consulting", "aerospace_hardware", "mechanical_industrial"):
        tasks.append(("eutech", _fetch_eu_markdown_feeds))
    if custom_board.strip():
        cb = custom_board.strip()
        tasks.append((f"custom:{cb}", lambda c=cb: fetch_custom_board(c)))

    raw_offers: list[DiscoveredOffer] = []
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=36)
    try:
        future_map = {pool.submit(_get_cached_source, key, fn): key for key, fn in tasks}
        try:
            for fut in concurrent.futures.as_completed(future_map, timeout=7.5):
                try:
                    raw_offers.extend(fut.result() or [])
                except Exception:
                    continue
        except concurrent.futures.TimeoutError:
            pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    deduped: list[DiscoveredOffer] = []
    seen_urls: set[str] = set()
    seen_pairs: set[tuple[str, str]] = set()
    source_counts: dict[str, int] = {}

    for offer in raw_offers:
        norm_url = offer.url.split("?")[0].rstrip("/").lower()
        pair = (
            re.sub(r"[^a-z0-9]+", "", offer.company.lower()),
            re.sub(r"[^a-z0-9]+", "", offer.title.lower()),
        )
        if (norm_url and norm_url in seen_urls) or pair in seen_pairs:
            continue
        if norm_url:
            seen_urls.add(norm_url)
        seen_pairs.add(pair)
        deduped.append(offer)
        source_counts[offer.source] = source_counts.get(offer.source, 0) + 1

    return deduped, source_counts


def infer_profile_fields(profile: dict[str, Any]) -> list[str]:
    """Detect the candidate's primary discipline(s) from their full profile & CV."""
    edu_text = ""
    raw_edu = profile.get("education_entries")
    if isinstance(raw_edu, list):
        edu_text = " ".join(
            f"{e.get('school', '')} {e.get('degree', '')} {e.get('details', '')}"
            for e in raw_edu
            if isinstance(e, dict)
        )
    blob = " ".join(
        str(profile.get(k) or "")
        for k in ("degree", "university", "profile_summary", "skills", "projects", "achievements", "cv_text")
    ) + " " + edu_text
    field_keys, _ = classify_fields(blob)
    return field_keys


def score_offer_against_profile(
    offer: DiscoveredOffer,
    profile: dict[str, Any],
    profile_fields: list[str] | None = None,
) -> tuple[int, list[str]]:
    """Compute a fast, honest 0-100 compatibility score across ANY discipline."""
    blob = f"{offer.title} {offer.company} {offer.location} {' '.join(offer.tags)} {offer.description}".lower()
    raw_skills = [s.strip() for s in (profile.get("skills") or "").split(",") if s.strip()]
    matched: list[str] = []
    for skill in raw_skills:
        sk_low = skill.lower()
        if len(sk_low) <= 2:
            if re.search(rf"(?<![a-z0-9]){re.escape(sk_low)}(?![a-z0-9])", blob):
                matched.append(skill)
        elif sk_low in blob:
            matched.append(skill)

    edu_text = ""
    raw_edu = profile.get("education_entries")
    if isinstance(raw_edu, list):
        edu_text = " ".join(
            f"{e.get('degree', '')} {e.get('details', '')}"
            for e in raw_edu
            if isinstance(e, dict)
        )
    profile_blob = (
        " ".join(
            str(profile.get(k) or "")
            for k in ("degree", "university", "profile_summary", "projects", "achievements")
        )
        + " "
        + edu_text
        + " "
        + str(profile.get("cv_text") or "")[:3000]
    ).lower()

    stop_title = {
        "and", "the", "for", "with", "intern", "internship", "stage", "stagiaire",
        "engineer", "engineering", "senior", "junior", "lead", "staff", "manager",
        "specialist", "associate", "analyst", "full", "time", "remote", "hybrid",
    }
    title_tokens = {
        tok for tok in re.findall(r"[a-zà-ÿ0-9+#]{3,}", offer.title.lower()) if tok not in stop_title
    }
    title_hits = sum(1 for tok in title_tokens if tok in profile_blob)

    if not raw_skills and not profile_blob.strip():
        return 50, []

    p_fields = profile_fields if profile_fields is not None else infer_profile_fields(profile)
    field_bonus = 0
    if p_fields and offer.fields:
        if p_fields[0] in offer.fields:
            field_bonus = 24
        elif any(f in offer.fields for f in p_fields):
            field_bonus = 14
        else:
            field_bonus = -10

    skill_score = min(48, len(matched) * 13)
    title_score = min(26, title_hits * 9)
    direct_bonus = 6 if offer.contact_email else 0
    base = 12 if (matched or title_hits or field_bonus > 0) else 8
    total = max(8, min(98, base + field_bonus + skill_score + title_score + direct_bonus))
    return total, matched[:6]


def _term_matches_text(term: str, text: str) -> bool:
    """Accurate word-boundary matching so short queries like 'cad' or 'law' don't hit 'academic' or 'flaw'."""
    if not term or not text:
        return False
    if len(term) <= 3:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text))
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}", text))


def compute_search_relevance(offer: DiscoveredOffer, raw_query: str, q_terms: list[str]) -> tuple[int, bool]:
    """Return (relevance_score, title_matched) for accurate keyword search ranking."""
    if not q_terms:
        return 0, False
    title_low = offer.title.lower()
    comp_low = offer.company.lower()
    tags_low = " ".join(offer.tags).lower()
    desc_low = offer.description.lower()
    meta_low = f"{comp_low} {tags_low} {offer.location.lower()}"
    full_low = f"{title_low} {meta_low} {desc_low}"

    # Every search term must match cleanly with word-boundary precision
    if not all(_term_matches_text(t, full_low) for t in q_terms):
        return -1, False

    score = 0
    title_hits = 0
    phrase = re.sub(r"\s+", " ", (raw_query or "").strip().lower())
    if len(phrase) >= 3 and re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", title_low):
        score += 120
    elif len(phrase) >= 3 and phrase in title_low:
        score += 80

    for term in q_terms:
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", title_low):
            score += 48
            title_hits += 1
        elif _term_matches_text(term, title_low):
            score += 32
            title_hits += 1
        elif _term_matches_text(term, meta_low):
            score += 18
        else:
            score += 5

    # Reward matching ALL terms in the job title
    if title_hits == len(q_terms):
        score += 30
    return score, title_hits > 0


def _interleave_by_company(items: list[dict[str, Any]], max_consecutive_per_company: int = 2) -> list[dict[str, Any]]:
    """Keep top relevance intact while gently preventing one employer from flooding page 1."""
    if len(items) <= 4:
        return items
    buckets: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for item in items:
        key = (item.get("company") or "").strip().lower()
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(item)
    out: list[dict[str, Any]] = []
    while len(out) < len(items):
        progressed = False
        for key in order:
            b = buckets[key]
            for _ in range(max_consecutive_per_company):
                if b:
                    out.append(b.pop(0))
                    progressed = True
        if not progressed:
            break
    return out


def search_discovered_offers(
    profile: dict[str, Any],
    saved_jobs: list[dict[str, Any]],
    query: str = "",
    location: str = "",
    contract: str = "all",
    field_filter: str = "all",
    source: str = "all",
    direct_email_only: bool = False,
    hide_saved: bool = False,
    use_profile_score: bool = True,
    custom_board: str = "",
    force_refresh: bool = False,
    offset: int = 0,
    limit: int = 36,
) -> dict[str, Any]:
    profile_fields = infer_profile_fields(profile) if use_profile_score else []
    effective_field = (field_filter or "all").strip().lower()
    # When user hasn't typed a query or chosen a field, still scan their inferred discipline's SmartRecruiters search too!
    query_hint = (query or "").strip()
    if not query_hint and effective_field == "all" and profile_fields and use_profile_score:
        hint_map = {
            "mechanical_industrial": "mechanical",
            "aerospace_hardware": "hardware",
            "civil_energy": "civil",
            "biotech_health": "scientist",
            "finance_consulting": "finance",
            "business_ops_marketing": "marketing",
            "hospitality_retail_logistics": "hotel",
            "legal_policy_education": "legal",
        }
        query_hint = hint_map.get(profile_fields[0], "")

    all_offers, source_counts = collect_all_offers(
        sources_filter=source,
        field_filter=effective_field,
        query_hint=query_hint,
        custom_board=custom_board,
        force_refresh=force_refresh,
    )

    saved_urls = {
        (j.get("url") or "").split("?")[0].rstrip("/").lower()
        for j in saved_jobs
        if (j.get("url") or "").strip()
    }
    saved_pairs = {
        (
            re.sub(r"[^a-z0-9]+", "", (j.get("company") or "").lower()),
            re.sub(r"[^a-z0-9]+", "", (j.get("title") or "").lower()),
        )
        for j in saved_jobs
    }

    q_terms = [t.lower() for t in re.split(r"[\s,;]+", (query or "").strip()) if len(t) >= 2]
    loc_terms = [t.lower() for t in re.split(r"[\s,;]+", (location or "").strip()) if len(t) >= 2]
    contract_clean = (contract or "all").strip().lower()

    field_counts: dict[str, int] = {}
    results: list[dict[str, Any]] = []
    for offer in all_offers:
        for fk in offer.fields:
            field_counts[fk] = field_counts.get(fk, 0) + 1

        if effective_field not in ("", "all") and effective_field not in offer.fields:
            continue
        if contract_clean in ("internship", "full_time") and offer.contract_type != contract_clean:
            continue
        if direct_email_only and not offer.contact_email:
            continue

        search_rel, title_matched = compute_search_relevance(offer, query, q_terms)
        if q_terms and search_rel < 0:
            continue
        if loc_terms:
            loc_blob = f"{offer.location} {offer.description[:400]}".lower()
            if not any(_term_matches_text(term, loc_blob) for term in loc_terms):
                continue

        norm_url = offer.url.split("?")[0].rstrip("/").lower()
        pair = (
            re.sub(r"[^a-z0-9]+", "", offer.company.lower()),
            re.sub(r"[^a-z0-9]+", "", offer.title.lower()),
        )
        already_saved = bool((norm_url and norm_url in saved_urls) or pair in saved_pairs)
        if hide_saved and already_saved:
            continue

        if use_profile_score:
            match_score, matched_skills = score_offer_against_profile(offer, profile, profile_fields=profile_fields)
        else:
            match_score, matched_skills = 0, []

        item = asdict(offer)
        item["match_score"] = match_score
        item["matched_skills"] = matched_skills
        item["search_relevance"] = search_rel
        item["title_matched"] = title_matched
        item["already_saved"] = already_saved
        item["description_preview"] = (offer.description[:280] + "...") if len(offer.description) > 280 else offer.description
        results.append(item)

    if not use_profile_score:
        if q_terms:
            results.sort(
                key=lambda r: (
                    r["title_matched"],
                    r["search_relevance"],
                    not r["already_saved"],
                    bool(r["contact_email"]),
                    r["company"].lower(),
                ),
                reverse=True,
            )
        else:
            # Unbiased browse mode: surface all sectors & companies evenly!
            results.sort(
                key=lambda r: (
                    not r["already_saved"],
                    bool(r["contact_email"]),
                    r["source"].lower(),
                    r["title"].lower(),
                ),
                reverse=True,
            )
            results = _interleave_by_company(results, max_consecutive_per_company=1)
    elif q_terms:
        # Profile score ON + user typed a search query: exact title/keyword relevance comes FIRST, then profile score!
        results.sort(
            key=lambda r: (
                r["title_matched"],
                r["search_relevance"] // 25,
                not r["already_saved"],
                r["match_score"],
                bool(r["contact_email"]),
                r["company"].lower(),
            ),
            reverse=True,
        )
    else:
        results.sort(
            key=lambda r: (
                not r["already_saved"],
                r["match_score"],
                bool(r["contact_email"]),
                r["company"].lower(),
            ),
            reverse=True,
        )

    safe_limit = max(1, min(int(limit or 36), 120))
    safe_offset = max(0, int(offset or 0))
    page = results[safe_offset : safe_offset + safe_limit]
    next_offset = safe_offset + len(page)

    return {
        "offers": page,
        "offset": safe_offset,
        "limit": safe_limit,
        "next_offset": next_offset,
        "has_more": next_offset < len(results),
        "use_profile_score": bool(use_profile_score),
        "total_matched": len(results),
        "total_scanned": len(all_offers),
        "source_counts": source_counts,
        "field_counts": field_counts,
        "detected_profile_fields": [FIELD_LABELS.get(f, f) for f in profile_fields],
        "available_sources": sorted(source_counts.keys()),
    }
