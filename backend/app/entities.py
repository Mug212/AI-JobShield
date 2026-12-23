"""Pull identifiers (emails, phones, domains, UPI ids, Telegram handles) out of free text."""
import re

FREE_MAIL = {"gmail.com", "yahoo.com", "yahoo.in", "outlook.com", "hotmail.com", "rediffmail.com",
             "proton.me", "protonmail.com", "icloud.com", "aol.com", "freemail.example"}
# Shared platforms: thousands of honest people use them, so they must never link two postings.
PLATFORMS = {"t.me", "wa.me", "whatsapp.com", "telegram.org", "telegram.me", "linkedin.com", "google.com", "naukri.com",
             "indeed.com", "internshala.com", "forms.gle", "bit.ly", "tinyurl.com", "youtube.com",
             "facebook.com", "instagram.com", "github.com", "zoom.us", "microsoft.com"}
NOT_DOMAINS = {"asp.net", "vb.net", "ado.net", "socket.io"}
RISKY_TLDS = {"xyz", "top", "online", "site", "click", "icu", "shop", "live", "buzz", "club"}

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
UPI = re.compile(r"(?<![\w.+-])[\w.-]{3,}@[a-z]{3,}\b(?!\.\w|-)", re.I)
PHONE = re.compile(r"(?<![\w@.])(?:\+?\d{1,3}[\s-]?)?(?:\d{5}[\s-]?\d{5}|\(?\d{3}\)?[\s-]\d{3}[\s-]\d{4})(?!\d)")
DOMAIN = re.compile(r"(?<![@\w.-])(?:https?://)?((?:[a-z0-9-]+\.)+(?:com|in|org|net|io|co|ai|dev|app|jobs|info|biz|"
                    r"me|gle|ly|us|uk|example|" + "|".join(RISKY_TLDS) + r"))(?![\w-])", re.I)
TELEGRAM = re.compile(r"(?:t\.me/|telegram[^\n@]{0,25}@)([A-Za-z]\w{3,})", re.I)

FILLER = re.compile(r"careers?|jobs?|hiring|recruitment|recruit|hr|official|india|online|portal|apply")
LOOKALIKE = str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s", "z": "s", "-": ""})


def registrable(host: str) -> str:
    parts = host.lower().strip(".").split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in {"co", "com", "org", "net", "gov", "ac"}:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def skeleton(domain: str) -> str:
    """Collapse look-alike domains: 'n0vatek-careers.example' and 'novatec-jobs.example'-style variants.

    Grouping by skeleton is O(n); comparing every pair of domains would be O(n^2).
    """
    label = registrable(domain).split(".")[0]
    core = FILLER.sub("", label).strip("-") or label
    return core.translate(LOOKALIKE)


def extract(text: str) -> list[tuple[str, str]]:
    found: dict[tuple[str, str], None] = {}  # dict keeps order and removes duplicates
    for m in EMAIL.finditer(text):
        email = m.group().lower().rstrip(".")
        found[("email", email)] = None
        domain = registrable(email.split("@")[1])
        if domain not in FREE_MAIL | PLATFORMS:
            found[("domain", domain)] = None
    for m in UPI.finditer(text):
        found[("upi", m.group().lower())] = None
    for m in PHONE.finditer(text):
        found[("phone", re.sub(r"\D", "", m.group())[-10:])] = None
    for m in DOMAIN.finditer(text):
        domain = registrable(m.group(1))
        if domain not in FREE_MAIL | PLATFORMS | NOT_DOMAINS:
            found[("domain", domain)] = None
    for m in TELEGRAM.finditer(text):
        found[("telegram", m.group(1).lower())] = None
    return list(found)
