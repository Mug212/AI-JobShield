"""Deterministic warning signs. Every hit points at the exact characters that caused it."""
import re
from dataclasses import dataclass

from .entities import DOMAIN, EMAIL, FREE_MAIL, NOT_DOMAINS, PLATFORMS, RISKY_TLDS, registrable


@dataclass(frozen=True)
class Rule:
    code: str
    title: str
    weight: float      # 0..1, how strongly this sign alone suggests a scam
    pattern: re.Pattern
    why: str
    negatable: bool = False  # "we never charge a fee" must not fire


def rx(p: str) -> re.Pattern:
    return re.compile(p, re.I)


MONEY = r"(?:₹|rs\.?|inr|\$|usd)\s?[\d,]+"
FEE_WORD = r"(?:fees?|charges?|deposit|payment|amount)"
RULES = [
    Rule("upfront_payment", "Asks you to pay before you start", 0.72, rx(
        rf"(?:registration|training|processing|security|joining|onboarding|application|verification|document(?:ation)?|"
        rf"laptop|kit|refundable|id.?card|uniform|internship|enrol(?:l?ment)?|enroll(?:ment)?|confirmation|"
        rf"certificat(?:e|ion)|offer.?letter|admission|activation|lms)\s+(?:\w+\s+){{0,2}}{FEE_WORD}"
        # "a fee of ₹1,570", "charges: Rs 886" - the amount comes after the fee word
        rf"|(?:fees?|charges?|deposit)\s*(?:\(|of|is|:|=|amounting to)?\s*(?:only\s+)?{MONEY}"
        rf"|(?:pay|deposit|transfer|send)\s+(?:\w+\s+){{0,4}}{MONEY}"
        rf"|{MONEY}\s+(?:\w+\s+){{0,2}}(?:refundable|registration|deposit|fees?)"),
        "Real employers pay you. A fee for training, a laptop or registration is the most common job-scam pattern.", True),
    Rule("sensitive_documents", "Wants bank or identity details early", 0.5, rx(
        r"(?:send|share|provide|submit|upload|forward)[^.\n]{0,50}(?:aadhaa?r|pan card|passport|bank (?:account|details)|"
        r"cvv|otp|debit card|credit card|net ?banking|ssn)"),
        "These details are only needed after a verified offer, through an official HR process.", True),
    Rule("task_scam", "Paid for likes, reviews or prepaid tasks", 0.62, rx(
        r"(?:like|subscribe|rate|review)\w*\s+(?:\w+\s+){0,3}(?:videos?|channels?|hotels?|products?|apps?|maps)"
        r"[^.\n]{0,60}(?:earn|paid|pay|₹|rs)|prepaid tasks?|merchant tasks?|task.based (?:income|earning)"),
        "'Like and earn' tasks usually pay small sums first, then ask for a larger deposit."),
    Rule("no_interview", "Offer without a real selection process", 0.42, rx(
        r"no interview|without (?:any )?interview|direct (?:joining|selection)|instant (?:joining|offer|selection)|"
        r"guaranteed (?:job|placement|selection|income)|100% (?:job|placement|selection)|you (?:have been|are) selected"),
        "Skipping the interview is a sign that the job itself may not exist."),
    Rule("chat_only", "Hiring happens only on a chat app", 0.3, rx(
        r"(?:contact|message|text|apply|reach|join|ping|dm|interview|hr)[^.\n]{0,35}(?:whatsapp|telegram|signal)|"
        r"(?:whatsapp|telegram) (?:only|interview|group|now)|t\.me/|wa\.me/"),
        "Chat accounts are easy to create and drop. Some small firms do use WhatsApp, so this is a weak sign by itself."),
    Rule("daily_income", "Promises unusually easy daily income", 0.42, rx(
        rf"(?:earn|make|salary|income|get)[^.\n]{{0,40}}{MONEY}(?:\s?(?:-|–|to)\s?(?:₹|rs\.?)?\s?[\d,]+)?\s*(?:/|per|a|every)?\s*(?:day|daily|hour)|"
        r"daily (?:payout|payment|income|earning)|easy money|earn from home"),
        "Skilled roles quote monthly or yearly pay. Big daily payouts for simple work are typical bait."),
    Rule("no_skill_high_pay", "No skills or experience needed", 0.18, rx(
        r"no (?:prior )?(?:experience|skills?|qualification)s? (?:is |are )?(?:needed|required|necessary)|anyone can (?:apply|do)|"
        r"simple (?:copy.?paste|typing|data entry)"),
        "Fine for some entry-level jobs. Matters more when combined with high pay."),
    Rule("urgency", "Pushes you to act fast", 0.2, rx(
        r"(?:only|last|few|limited)\s+(?:\d+\s+)?(?:seats?|slots?|vacanc\w+)(?:\s+left)?|act (?:now|fast)|"
        r"within (?:\d+|one|two) hours?|offer expires|today only|hurry"),
        "Pressure stops people from checking. Honest recruiters give you time."),
    Rule("cheque_or_crypto", "Moves money through you", 0.65, rx(
        r"(?:deposit|cash) (?:the |a )?(?:cheque|check)|(?:buy|purchase) (?:\w+ ){0,2}gift cards?|(?:paid|payment) (?:in|via) (?:crypto|usdt|bitcoin)|"
        r"receive (?:funds|payments?) (?:in|into|on) your (?:bank )?account"),
        "This can be a fake-cheque scam or money laundering that uses your account.", True),
]

BRANDS = {
    "tcs": {"tcs.com"}, "tata consultancy": {"tcs.com"}, "infosys": {"infosys.com"}, "wipro": {"wipro.com"},
    "amazon": {"amazon.com", "amazon.jobs", "amazon.in"}, "google": {"google.com"}, "microsoft": {"microsoft.com"},
    "accenture": {"accenture.com"}, "ibm": {"ibm.com"}, "deloitte": {"deloitte.com"}, "cognizant": {"cognizant.com"},
    "capgemini": {"capgemini.com"}, "hcltech": {"hcltech.com", "hcl.com"}, "flipkart": {"flipkart.com", "flipkartcareers.com"},
}
NEGATION = re.compile(r"\b(?:never|no|not|don'?t|doesn'?t|do not|without|won'?t|nahi|zero)\b[^.!?\n]*$", re.I)
NEGATED_AFTER = re.compile(r"^[^.!?\n]{0,25}\b(?:is not|are not|not required|never)\b", re.I)


def claimed_brand(company: str) -> str | None:
    return next((b for b in BRANDS if re.search(rf"\b{b}\b", company, re.I)), None)


def hit(code, title, detail, weight, start=None, end=None) -> dict:
    return dict(source="rule", code=code, title=title, detail=detail, weight=weight, start=start, end=end, status="observed")


def run_rules(text: str, company: str = "") -> list[dict]:
    hits = []
    for rule in RULES:
        for m in rule.pattern.finditer(text):
            if rule.negatable and (NEGATION.search(text[max(0, m.start() - 60):m.start()])
                                   or NEGATED_AFTER.search(text[m.end():m.end() + 40])):
                continue
            hits.append(hit(rule.code, rule.title, rule.why, rule.weight, m.start(), m.end()))
            break  # one piece of evidence per rule: repeating a phrase must not inflate the score

    mails = list(EMAIL.finditer(text))
    free = next((m for m in mails if registrable(m.group().split("@")[1]) in FREE_MAIL), None)
    if free:
        hits.append(hit("free_email", "Recruiter uses a free email account",
                        "Established companies write from their own domain. Very small firms may not, so this is a moderate sign.",
                        0.25, free.start(), free.end()))

    places = [(registrable(m.group().split("@")[1]), m) for m in mails] + [
        (registrable(m.group(1)), m) for m in DOMAIN.finditer(text)]
    risky = next(((d, m) for d, m in places if d.rsplit(".", 1)[-1] in RISKY_TLDS), None)
    if risky:
        hits.append(hit("risky_tld", "Domain ending often seen in throwaway sites",
                        f"'.{risky[0].rsplit('.', 1)[-1]}' names are cheap and quickly replaced. Check the company's main website.",
                        0.15, risky[1].start(), risky[1].end()))

    brand = claimed_brand(company)
    if brand:
        other = next(((d, m) for d, m in places if d not in BRANDS[brand] | PLATFORMS | NOT_DOMAINS), None)
        if other:
            hits.append(hit("brand_mismatch", f"Says {company}, but the contact is not on its domain",
                            f"Found '{other[0]}'. Expected {' or '.join(sorted(BRANDS[brand]))}. Confirm on the official careers page.",
                            0.5, other[1].start(), other[1].end()))
    return hits
