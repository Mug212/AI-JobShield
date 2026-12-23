"""Passwords, tokens, rate limits, company checks, PDF reports and the optional LLM."""
import base64
import hashlib
import hmac
import os
import re
import secrets
import socket
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import httpx
import jwt
from fpdf import FPDF

from .db import jwt_secret, now
from .entities import FREE_MAIL, PLATFORMS, RISKY_TLDS, registrable, skeleton
from .rules import BRANDS, claimed_brand


# ---------- accounts ----------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = (base64.b64decode(p) for p in stored.split("$"))
    return hmac.compare_digest(hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1), digest)


def make_token(user_id: int) -> str:
    return jwt.encode({"sub": str(user_id), "exp": datetime.now(timezone.utc) + timedelta(hours=12)}, jwt_secret(), algorithm="HS256")


def read_token(token: str) -> int | None:
    try:
        return int(jwt.decode(token, jwt_secret(), algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


_calls: dict[str, deque] = defaultdict(deque)


def allow(key: str, limit: int, seconds: int = 60) -> bool:
    """Sliding window kept in memory. Use Redis instead if you run several server processes."""
    q, t = _calls[key], time.monotonic()
    while q and q[0] < t - seconds:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(t)
    return True


# ---------- company check ----------
def lookup_live(domain: str) -> dict:
    """DNS and registration age. Never opens the site itself, so a hostile page cannot reach this server."""
    out: dict = dict(resolves=None, registered=None)
    try:
        socket.getaddrinfo(domain, 443, proto=socket.IPPROTO_TCP)
        out["resolves"] = True
    except socket.gaierror as exc:
        out["resolves"] = False if exc.errno == socket.EAI_NONAME else None
    except OSError:
        pass
    try:
        r = httpx.get(f"https://rdap.org/domain/{domain}", timeout=6, follow_redirects=True)
        if r.status_code == 200:
            out["registered"] = next((e["eventDate"][:10] for e in r.json().get("events", []) if e.get("eventAction") == "registration"), None)
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    return out


def check_company(name: str, site: str, live: dict, near: dict) -> dict:
    """Each check is good, bad or unknown. Unknown never counts against the company."""
    host = re.sub(r"^https?://", "", site.strip().lower()).split("/")[0].split("@")[-1].split(":")[0]
    domain = registrable(host)
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", domain):
        raise ValueError("Enter a website or email, for example company.com")
    checks = []

    def add(title, state, detail, points=0):
        checks.append(dict(title=title, state=state, detail=detail, points=points))

    if domain in FREE_MAIL | PLATFORMS and domain not in {d for v in BRANDS.values() for d in v}:
        add("Own domain", "bad", f"{domain} is a public service, not this company's own domain.", -30)
    else:
        add("Own domain", "good", f"{domain} is not a free mail or social platform.", 10)

    brand = claimed_brand(name)
    words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) > 2 and w not in {"pvt", "ltd", "limited", "private", "inc", "the", "and"}]
    if brand:
        ok = domain in BRANDS[brand]
        add("Known employer", "good" if ok else "bad", f"Official domain of {name}." if ok else
            f"{name} uses {' or '.join(sorted(BRANDS[brand]))}, not {domain}.", 25 if ok else -45)
    elif words:
        ok = any(skeleton(w + ".x") in skeleton(domain) or w in domain for w in words)
        add("Name matches domain", "good" if ok else "unknown", "The company name appears in the domain." if ok else
            "The name does not appear in the domain. This can be normal, so ask the recruiter why.", 10 if ok else -5)

    if domain.rsplit(".", 1)[-1] in RISKY_TLDS:
        add("Domain ending", "bad", f".{domain.rsplit('.', 1)[-1]} is cheap and common among throwaway sites.", -12)
    if live["resolves"] is None:
        add("Domain is live", "unknown", "Could not be checked from here.")
    else:
        add("Domain is live", "good" if live["resolves"] else "bad", "DNS records exist." if live["resolves"] else "No DNS record was found for this domain.", 8 if live["resolves"] else -25)
    if live["registered"]:
        days = (now() - datetime.fromisoformat(live["registered"])).days
        state, pts = ("bad", -30) if days < 180 else ("good", 20) if days > 730 else ("unknown", 0)
        add("Domain age", state, f"Registered on {live['registered']}, {days // 365} years and {days % 365 // 30} months ago.", pts)
    else:
        add("Domain age", "unknown", "Registration date is not available. Some registries do not publish it.")
    if near["risky"]:
        add("Fraud network", "bad", f"{near['risky']} of {near['total']} earlier postings with this or a look-alike domain are high risk.", -40)
    elif near["total"]:
        add("Fraud network", "good", f"{near['total']} earlier postings, none high risk.", 5)
    else:
        add("Fraud network", "unknown", "This domain has not been seen before.")
    add("Company registration", "unknown", "Not automated. In India, search the exact legal name on the MCA portal, mca.gov.in.")
    score = max(0, min(100, 50 + sum(c["points"] for c in checks)))
    return dict(domain=domain, score=score, checks=checks, verdict="More good signs than bad" if score >= 65 else "Not enough to trust yet" if score >= 40 else "Serious warning signs")


# ---------- optional LLM ----------
def llm_explain(title: str, risk: int, evidence: list[dict]) -> str | None:
    """Rewrites the evidence in plain words. It never sees the raw post and cannot change the score."""
    base, key, model = (os.getenv(k, "") for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"))
    if not (base and model):
        return None
    facts = "\n".join(f"- {e['title']}: {e['detail']}" for e in evidence) or "- no warning signs"
    try:
        r = httpx.post(f"{base.rstrip('/')}/chat/completions", timeout=20, headers={"Authorization": f"Bearer {key}"} if key else {}, json={
            "model": model, "messages": [
                {"role": "system", "content": "Explain a job-post risk check to a job seeker in at most 3 plain sentences. Use only the listed evidence. Never call anyone a criminal."},
                {"role": "user", "content": f"Job: {title}\nRisk: {risk}/100\nEvidence:\n{facts}"}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError, AttributeError):
        return None


# ---------- PDF ----------
def pdf_report(post) -> bytes:
    clean = lambda s: str(s).replace("₹", "Rs ").replace("–", "-").replace("’", "'").encode("latin-1", "replace").decode("latin-1")
    pdf = FPDF()
    pdf.set_auto_page_break(True, 18)
    pdf.add_page()

    def line(text, size=11, style="", gap=1.5, color=(20, 32, 46)):
        pdf.set_font("Helvetica", style, size)
        pdf.set_text_color(*color)
        pdf.multi_cell(0, size * 0.5, clean(text), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(gap)

    line("AI JobShield risk report", 10, color=(90, 104, 120))
    line(post.title, 20, "B")
    line(f"{post.company or 'Company not given'}  |  checked {post.created_at:%d %b %Y, %H:%M} UTC", 11, gap=5)
    line(f"Risk {post.risk}/100 ({post.band})   Confidence {post.confidence}%", 15, "B", 5,
         {"high": (180, 42, 22), "caution": (150, 92, 0), "low": (24, 105, 70)}[post.band])
    line("Evidence", 13, "B")
    for e in sorted(post.evidence, key=lambda e: -e.weight):
        line(e.title, 11, "B", 0.5)
        quote = f' Found: "{post.text[e.start:e.end]}"' if e.start is not None else ""
        line(f"{e.detail}{quote} [{e.source}, {e.status}]", 10, gap=3)
    if not post.evidence:
        line("No warning signs were found.")
    for heading, items in (("What to do", post.actions), ("What we could not check", post.unknowns)):
        if items:
            line(heading, 13, "B")
            for i in items:
                line(f"- {i}", 10.5)
    pdf.ln(4)
    line("This is an automated risk estimate, not a finding of fraud. Verify independently before you act.", 9, "I", color=(90, 104, 120))
    return bytes(pdf.output())
