"""Multi-source live job & internship discovery engine for EasyPly Local.

Queries official public ATS & job board JSON/Markdown feeds concurrently with
zero paid API keys and zero scraping workarounds:
  - Greenhouse public boards API
  - Lever public postings API
  - Ashby public job-board API
  - SmartRecruiters public postings API
  - Workable public accounts API
  - Arbeitnow public API (EU & Remote)
  - Remotive public API (Remote tech/AI/data)
  - Jobicy public API (Global & EU remote)
  - The Muse public API (Internships & full-time)
  - SimplifyJobs & European Tech Internships curated GitHub feeds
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

USER_AGENT = "EasyPlyDiscovery/1.0 (+https://easyply.app)"
CACHE_TTL_SECONDS = 600  # 10-minute in-memory cache for fast re-filtering

GREENHOUSE_BOARDS: tuple[tuple[str, str, str], ...] = (
    ("dataiku", "job-boards.greenhouse.io", "Dataiku"),
    ("artefact", "job-boards.greenhouse.io", "Artefact"),
    ("doctolib", "job-boards.greenhouse.io", "Doctolib"),
    ("alan", "job-boards.eu.greenhouse.io", "Alan"),
    ("qonto", "job-boards.eu.greenhouse.io", "Qonto"),
    ("mirakl", "job-boards.greenhouse.io", "Mirakl"),
    ("contentsquare", "job-boards.greenhouse.io", "Contentsquare"),
    ("photoroom", "job-boards.greenhouse.io", "Photoroom"),
    ("algolia", "job-boards.greenhouse.io", "Algolia"),
    ("criteo", "job-boards.greenhouse.io", "Criteo"),
    ("datadog", "job-boards.greenhouse.io", "Datadog"),
    ("ledger", "job-boards.greenhouse.io", "Ledger"),
    ("payfit", "job-boards.greenhouse.io", "PayFit"),
    ("spendesk", "job-boards.greenhouse.io", "Spendesk"),
    ("shifttechnology", "job-boards.greenhouse.io", "Shift Technology"),
    ("stripe", "job-boards.greenhouse.io", "Stripe"),
    ("databricks", "job-boards.greenhouse.io", "Databricks"),
    ("anthropic", "job-boards.greenhouse.io", "Anthropic"),
    ("deepmind", "job-boards.greenhouse.io", "Google DeepMind"),
    ("scaleai", "job-boards.greenhouse.io", "Scale AI"),
    ("wayve", "job-boards.greenhouse.io", "Wayve"),
    ("synthesia", "job-boards.greenhouse.io", "Synthesia"),
    ("wise", "job-boards.greenhouse.io", "Wise"),
    ("adyen", "job-boards.greenhouse.io", "Adyen"),
    ("cloudflare", "job-boards.greenhouse.io", "Cloudflare"),
    ("figma", "job-boards.greenhouse.io", "Figma"),
    ("monzo", "job-boards.greenhouse.io", "Monzo"),
    ("optiver", "job-boards.greenhouse.io", "Optiver"),
    ("janestreet", "job-boards.greenhouse.io", "Jane Street"),
    ("quberesearchandtechnologies", "job-boards.greenhouse.io", "Qube Research & Technologies"),
)

LEVER_BOARDS: tuple[tuple[str, str], ...] = (
    ("mistral", "Mistral AI"),
    ("huggingface", "Hugging Face"),
    ("owkin", "Owkin"),
    ("palantir", "Palantir"),
    ("quantco", "QuantCo"),
    ("blablacar", "BlaBlaCar"),
    ("swile", "Swile"),
    ("brevo", "Brevo"),
    ("theodo", "Theodo"),
    ("revolut", "Revolut"),
    ("spotify", "Spotify"),
)

ASHBY_BOARDS: tuple[tuple[str, str], ...] = (
    ("mistral", "Mistral AI"),
    ("perplexity", "Perplexity"),
    ("elevenlabs", "ElevenLabs"),
    ("cohere", "Cohere"),
    ("poolside", "Poolside"),
    ("linear", "Linear"),
    ("harvey", "Harvey"),
    ("backmarket", "Back Market"),
    ("trainline", "Trainline"),
    ("sierra", "Sierra"),
    ("keyrock", "Keyrock"),
    ("vocca", "Vocca"),
    ("wayve", "Wayve"),
    ("synthesia", "Synthesia"),
)

SMARTRECRUITERS_BOARDS: tuple[tuple[str, str], ...] = (
    ("Airbus", "Airbus"),
    ("Thales", "Thales"),
    ("Ubisoft2", "Ubisoft"),
    ("BlaBlaCar", "BlaBlaCar"),
    ("Natixis", "Natixis"),
    ("SocieteGenerale", "Societe Generale"),
    ("BNPParibas", "BNP Paribas"),
    ("Visa", "Visa"),
    ("SAP", "SAP"),
    ("ServiceNow", "ServiceNow"),
)

WORKABLE_BOARDS: tuple[tuple[str, str], ...] = (
    ("dust", "Dust"),
    ("gladia", "Gladia"),
    ("swile", "Swile"),
    ("backmarket", "Back Market"),
    ("homa-games", "Homa Games"),
    ("luminance-1", "Luminance"),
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

INTERN_RE = re.compile(
    r"\b(intern|internship|stage|stagiaire|alternance|apprentice(?:ship)?|co-?op|"
    r"working student|werkstudent|fin d['’]?[eé]tudes|graduate program|early careers?)\b",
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
    if INTERN_RE.search(title or "") or INTERN_RE.search((desc or "")[:450]):
        return "internship"
    return "full_time"


def infer_language(title: str, desc: str = "") -> str:
    blob = f"{title} {(desc or '')[:500]}".lower()
    fr_hits = sum(
        1
        for marker in ("stage", "stagiaire", "alternance", "h/f", "f/h", "fin d'études", "chez ", "nous ", "vous ", "compétences", "mission")
        if marker in blob
    )
    return "fr" if fr_hits >= 2 else "en"


def infer_tags(title: str, desc: str = "") -> list[str]:
    blob = f"{title} {(desc or '')[:1500]}".lower()
    tags: list[str] = []
    buckets = (
        ("AI / ML", ("machine learning", "deep learning", "llm", "genai", "agentic", "nlp", "computer vision", "ai engineer", "mlops", "pytorch")),
        ("Data", ("data scien", "data engineer", "data analyst", "analytics", "sql", "dbt", "spark", "bi ")),
        ("Software", ("software engineer", "backend", "frontend", "full stack", "fullstack", "developer", "développeur", "platform engineer")),
        ("Quant / FinTech", ("quant", "trading", "derivatives", "fintech", "risk", "pricing", "alpha")),
        ("Product / Design", ("product manager", "product design", "ux", "ui ", "growth")),
        ("Cloud / Security", ("devops", "sre", "kubernetes", "cloud", "cyber", "security")),
    )
    for label, terms in buckets:
        if any(term in blob for term in terms):
            tags.append(label)
    return tags[:3]


def _fetch_json(url: str, timeout: int = 8) -> dict | list | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


def _fetch_text(url: str, timeout: int = 8) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return ""


def _post_json(url: str, body: dict, timeout: int = 8) -> dict | list | None:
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


def _fetch_greenhouse_board(slug: str, host: str, company_name: str) -> list[DiscoveredOffer]:
    data = _fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true", timeout=7)
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    for job in data.get("jobs", [])[:120]:
        title = (job.get("title") or "").strip()
        if not title:
            continue
        loc = ((job.get("location") or {}).get("name") or "").strip()
        desc = strip_html_clean(job.get("content") or "")[:3600]
        url = job.get("absolute_url") or f"https://{host}/{slug}/jobs/{job.get('id')}"
        out.append(
            DiscoveredOffer(
                id=f"gh:{slug}:{job.get('id')}",
                title=title,
                company=company_name,
                location=loc or "Location TBD",
                url=url,
                source="Greenhouse",
                contract_type=infer_contract_type(title, desc),
                description=desc,
                contact_email=extract_verified_contact_email(desc),
                language=infer_language(title, desc),
                tags=infer_tags(title, desc),
            )
        )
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
        desc = strip_html_clean(job.get("descriptionPlain") or job.get("description") or "")[:3600]
        url = job.get("hostedUrl") or job.get("applyUrl") or ""
        if not url:
            continue
        out.append(
            DiscoveredOffer(
                id=f"lever:{slug}:{job.get('id')}",
                title=title,
                company=company_name,
                location=loc or "Location TBD",
                url=url,
                source="Lever",
                contract_type=infer_contract_type(title, desc),
                description=desc,
                contact_email=extract_verified_contact_email(desc),
                language=infer_language(title, desc),
                tags=infer_tags(title, desc),
            )
        )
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
        desc = strip_html_clean(job.get("descriptionPlain") or job.get("descriptionHtml") or "")[:3600]
        url = job.get("jobUrl") or job.get("applyUrl") or f"https://jobs.ashbyhq.com/{slug}/{job.get('id')}"
        out.append(
            DiscoveredOffer(
                id=f"ashby:{slug}:{job.get('id')}",
                title=title,
                company=company_name,
                location=loc or "Location TBD",
                url=url,
                source="Ashby",
                contract_type=infer_contract_type(title, desc),
                description=desc,
                contact_email=extract_verified_contact_email(desc),
                language=infer_language(title, desc),
                tags=infer_tags(title, desc),
            )
        )
    return out


def _fetch_smartrecruiters_board(slug: str, company_name: str) -> list[DiscoveredOffer]:
    data = _fetch_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=80", timeout=7)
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
        exp = (job.get("experienceLevel") or {}).get("label", "")
        desc = " | ".join(x for x in (title, company_name, dept, exp, loc) if x)
        out.append(
            DiscoveredOffer(
                id=f"sr:{slug.lower()}:{jid}",
                title=title,
                company=company_name,
                location=loc or "Location TBD",
                url=f"https://jobs.smartrecruiters.com/{slug}/{jid}",
                source="SmartRecruiters",
                contract_type=infer_contract_type(title, exp),
                description=desc,
                language=infer_language(title, desc),
                tags=infer_tags(title, desc),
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
            DiscoveredOffer(
                id=f"workable:{slug}:{shortcode}",
                title=title,
                company=company_name,
                location=loc or "Location TBD",
                url=f"https://apply.workable.com/{slug}/j/{shortcode}/",
                source="Workable",
                contract_type=infer_contract_type(title, worktype),
                description=desc,
                language=infer_language(title, desc),
                tags=infer_tags(title, desc),
            )
        )
    return out


def _fetch_arbeitnow() -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    for pg in (1, 2):
        data = _fetch_json(f"https://www.arbeitnow.com/api/job-board-api?page={pg}", timeout=8)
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
            desc = strip_html_clean(job.get("description") or "")[:3600]
            out.append(
                DiscoveredOffer(
                    id=f"arbeitnow:{job.get('slug', url)}",
                    title=title,
                    company=(job.get("company_name") or "Company").strip(),
                    location=loc or "Europe",
                    url=url,
                    source="Arbeitnow",
                    contract_type=infer_contract_type(title, desc),
                    description=desc,
                    contact_email=extract_verified_contact_email(desc),
                    language=infer_language(title, desc),
                    tags=infer_tags(title, desc),
                )
            )
    return out


def _fetch_remotive() -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    for cat in ("software-dev", "data"):
        data = _fetch_json(f"https://remotive.com/api/remote-jobs?category={cat}&limit=45", timeout=8)
        if not isinstance(data, dict):
            continue
        for job in data.get("jobs", []):
            title = (job.get("title") or "").strip()
            url = (job.get("url") or "").strip()
            if not title or not url:
                continue
            loc = (job.get("candidate_required_location") or "Remote").strip()
            desc = strip_html_clean(job.get("description") or "")[:3600]
            out.append(
                DiscoveredOffer(
                    id=f"remotive:{job.get('id', url)}",
                    title=title,
                    company=(job.get("company_name") or "Company").strip(),
                    location=f"Remote ({loc})" if "remote" not in loc.lower() else loc,
                    url=url,
                    source="Remotive",
                    contract_type=infer_contract_type(title, desc),
                    description=desc,
                    contact_email=extract_verified_contact_email(desc),
                    language=infer_language(title, desc),
                    tags=infer_tags(title, desc),
                )
            )
    return out


def _fetch_jobicy() -> list[DiscoveredOffer]:
    data = _fetch_json("https://jobicy.com/api/v2/remote-jobs?count=50", timeout=8)
    if not isinstance(data, dict):
        return []
    out: list[DiscoveredOffer] = []
    for job in data.get("jobs", []):
        title = (job.get("jobTitle") or "").strip()
        url = (job.get("url") or "").strip()
        if not title or not url:
            continue
        loc = (job.get("jobGeo") or "Remote").strip()
        desc = strip_html_clean(job.get("jobDescription") or job.get("jobExcerpt") or "")[:3600]
        out.append(
            DiscoveredOffer(
                id=f"jobicy:{job.get('id', url)}",
                title=title,
                company=(job.get("companyName") or "Company").strip(),
                location=f"Remote ({loc})" if "remote" not in loc.lower() else loc,
                url=url,
                source="Jobicy",
                contract_type=infer_contract_type(title, desc),
                description=desc,
                contact_email=extract_verified_contact_email(desc),
                language=infer_language(title, desc),
                tags=infer_tags(title, desc),
            )
        )
    return out


def _fetch_themuse() -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    for level in ("Internship", "Entry Level"):
        qs = urllib.parse.urlencode({"level": level, "page": 1})
        data = _fetch_json(f"https://www.themuse.com/api/public/jobs?{qs}", timeout=8)
        if not isinstance(data, dict):
            continue
        for job in data.get("results", []):
            title = (job.get("name") or "").strip()
            url = ((job.get("refs") or {}).get("landing_page") or "").strip()
            if not title or not url:
                continue
            locs = [l.get("name", "") for l in (job.get("locations") or []) if isinstance(l, dict) and l.get("name")]
            loc = "; ".join(locs[:3]) or "Flexible"
            company = ((job.get("company") or {}).get("name") or "Company").strip()
            desc = strip_html_clean(job.get("contents") or "")[:3600]
            out.append(
                DiscoveredOffer(
                    id=f"muse:{job.get('id', url)}",
                    title=title,
                    company=company,
                    location=loc,
                    url=url,
                    source="The Muse",
                    contract_type="internship" if level == "Internship" else infer_contract_type(title, desc),
                    description=desc,
                    contact_email=extract_verified_contact_email(desc),
                    language=infer_language(title, desc),
                    tags=infer_tags(title, desc),
                )
            )
    return out


def _fetch_simplify_feeds() -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    for feed_url in SIMPLIFY_JSON_URLS:
        data = _fetch_json(feed_url, timeout=9)
        if not isinstance(data, list):
            continue
        active_items = [item for item in data if isinstance(item, dict) and item.get("active") and item.get("is_visible", True)]
        for item in active_items[:250]:
            title = (item.get("title") or "").strip()
            company = (item.get("company_name") or "").strip()
            url = (item.get("url") or "").strip()
            if not title or not company or not url:
                continue
            locs = item.get("locations") or []
            loc = ", ".join(str(x).strip() for x in locs[:3] if str(x).strip()) or "International"
            terms = ", ".join(str(x) for x in (item.get("terms") or []) if x)
            desc = f"{title} at {company}. Locations: {loc}." + (f" Terms: {terms}." if terms else "")
            out.append(
                DiscoveredOffer(
                    id=f"simplify:{item.get('id', url)}",
                    title=title,
                    company=company,
                    location=loc,
                    url=url,
                    source="GitHub Internships",
                    contract_type="internship",
                    description=desc,
                    language="en",
                    tags=infer_tags(title, desc),
                )
            )
    return out


def _fetch_eu_markdown_feeds() -> list[DiscoveredOffer]:
    out: list[DiscoveredOffer] = []
    link_re = re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)")
    href_re = re.compile(r'href="(https?://[^"]+)"')
    for feed_url in EU_INTERNSHIP_MD_URLS:
        raw = _fetch_text(feed_url, timeout=9)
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
            out.append(
                DiscoveredOffer(
                    id=f"eutech:{comp.lower()}:{role.lower()[:32]}:{count}",
                    title=role,
                    company=comp,
                    location=loc or "Europe",
                    url=url,
                    source="EU Tech Internships",
                    contract_type="internship",
                    description=desc,
                    language=infer_language(role, desc),
                    tags=infer_tags(role, desc),
                )
            )
            count += 1
            if count >= 200:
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
    custom_board: str = "",
    force_refresh: bool = False,
) -> tuple[list[DiscoveredOffer], dict[str, int]]:
    """Fetch offers concurrently across all enabled public sources."""
    if force_refresh:
        with _CACHE_LOCK:
            _SOURCE_CACHE.clear()

    tasks: list[tuple[str, Any]] = []
    sf = (sources_filter or "all").strip().lower()

    def want(name: str) -> bool:
        return sf in ("", "all") or sf == name.lower()

    if want("greenhouse"):
        for slug, host, name in GREENHOUSE_BOARDS:
            tasks.append((f"gh:{slug}", lambda s=slug, h=host, n=name: _fetch_greenhouse_board(s, h, n)))
    if want("lever"):
        for slug, name in LEVER_BOARDS:
            tasks.append((f"lever:{slug}", lambda s=slug, n=name: _fetch_lever_board(s, n)))
    if want("ashby"):
        for slug, name in ASHBY_BOARDS:
            tasks.append((f"ashby:{slug}", lambda s=slug, n=name: _fetch_ashby_board(s, n)))
    if want("smartrecruiters"):
        for slug, name in SMARTRECRUITERS_BOARDS:
            tasks.append((f"sr:{slug}", lambda s=slug, n=name: _fetch_smartrecruiters_board(s, n)))
    if want("workable"):
        for slug, name in WORKABLE_BOARDS:
            tasks.append((f"workable:{slug}", lambda s=slug, n=name: _fetch_workable_board(s, n)))
    if want("arbeitnow"):
        tasks.append(("arbeitnow", _fetch_arbeitnow))
    if want("remotive"):
        tasks.append(("remotive", _fetch_remotive))
    if want("jobicy"):
        tasks.append(("jobicy", _fetch_jobicy))
    if want("the muse"):
        tasks.append(("themuse", _fetch_themuse))
    if want("github internships"):
        tasks.append(("simplify", _fetch_simplify_feeds))
    if want("eu tech internships"):
        tasks.append(("eutech", _fetch_eu_markdown_feeds))
    if custom_board.strip():
        cb = custom_board.strip()
        tasks.append((f"custom:{cb}", lambda c=cb: fetch_custom_board(c)))

    raw_offers: list[DiscoveredOffer] = []
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=32)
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

    # Deduplicate by normalized URL and (company, title)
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


def score_offer_against_profile(offer: DiscoveredOffer, profile: dict[str, Any]) -> tuple[int, list[str]]:
    """Compute a fast, honest 0-100 compatibility score against the user's profile."""
    blob = f"{offer.title} {offer.company} {offer.location} {offer.description}".lower()
    raw_skills = [s.strip() for s in (profile.get("skills") or "").split(",") if s.strip()]
    matched: list[str] = []
    for skill in raw_skills:
        sk_low = skill.lower()
        if len(sk_low) <= 2:
            if re.search(rf"(?<![a-z0-9]){re.escape(sk_low)}(?![a-z0-9])", blob):
                matched.append(skill)
        elif sk_low in blob:
            matched.append(skill)

    # Overlap with profile degree, summary, projects
    profile_blob = " ".join(
        str(profile.get(k) or "") for k in ("degree", "profile_summary", "projects", "achievements")
    ).lower()
    title_tokens = {tok for tok in re.findall(r"[a-z0-9+]{3,}", offer.title.lower()) if tok not in {"and", "the", "for", "with", "intern", "internship", "stage", "engineer", "senior", "junior"}}
    title_hits = sum(1 for tok in title_tokens if tok in profile_blob)

    if not raw_skills and not profile_blob.strip():
        return 50, []

    skill_score = min(62, len(matched) * 14)
    title_score = min(26, title_hits * 9)
    direct_bonus = 7 if offer.contact_email else 0
    base = 12 if (matched or title_hits) else 8
    total = max(12, min(98, base + skill_score + title_score + direct_bonus))
    return total, matched[:6]


def search_discovered_offers(
    profile: dict[str, Any],
    saved_jobs: list[dict[str, Any]],
    query: str = "",
    location: str = "",
    contract: str = "all",
    source: str = "all",
    direct_email_only: bool = False,
    hide_saved: bool = False,
    custom_board: str = "",
    force_refresh: bool = False,
    limit: int = 60,
) -> dict[str, Any]:
    all_offers, source_counts = collect_all_offers(
        sources_filter=source,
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

    results: list[dict[str, Any]] = []
    for offer in all_offers:
        if contract_clean in ("internship", "full_time") and offer.contract_type != contract_clean:
            continue
        if direct_email_only and not offer.contact_email:
            continue

        haystack = f"{offer.title} {offer.company} {offer.location} {' '.join(offer.tags)} {offer.description}".lower()
        if q_terms and not all(term in haystack for term in q_terms):
            continue
        if loc_terms:
            loc_blob = f"{offer.location} {offer.description[:400]}".lower()
            if not any(term in loc_blob for term in loc_terms):
                continue

        norm_url = offer.url.split("?")[0].rstrip("/").lower()
        pair = (
            re.sub(r"[^a-z0-9]+", "", offer.company.lower()),
            re.sub(r"[^a-z0-9]+", "", offer.title.lower()),
        )
        already_saved = bool((norm_url and norm_url in saved_urls) or pair in saved_pairs)
        if hide_saved and already_saved:
            continue

        match_score, matched_skills = score_offer_against_profile(offer, profile)
        item = asdict(offer)
        item["match_score"] = match_score
        item["matched_skills"] = matched_skills
        item["already_saved"] = already_saved
        item["description_preview"] = (offer.description[:280] + "...") if len(offer.description) > 280 else offer.description
        results.append(item)

    results.sort(
        key=lambda r: (
            not r["already_saved"],
            r["match_score"],
            bool(r["contact_email"]),
            r["company"].lower(),
        ),
        reverse=True,
    )

    return {
        "offers": results[: max(1, min(limit, 120))],
        "total_matched": len(results),
        "total_scanned": len(all_offers),
        "source_counts": source_counts,
        "available_sources": sorted(source_counts.keys()),
    }
