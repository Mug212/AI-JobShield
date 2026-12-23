"""Digital twin: 1000 invented postings with 8 planted scam rings.

All domains end in .example (reserved, can never be registered) and phone numbers start
with 5, which is not a valid Indian mobile prefix, so nothing here points at a real person.
"""
import random
import sys
from datetime import timedelta

from sqlalchemy import delete, select

from .dataset import LEGIT, SCAM, compose
from .db import Alert, Base, Entity, EntityLink, Evidence, Posting, Session, engine, now
from .network import build, neighbours_of
from .scoring import assess, predict

ROLES = ["Data Entry Operator", "Software Trainee", "HR Executive", "Backend Developer", "Customer Support Associate",
         "Digital Marketing Intern", "Data Analyst", "Front Office Assistant", "QA Engineer", "Content Writer", "Accounts Executive"]
RING_NAMES = ["novatek", "skybridge", "primecore", "astrolink", "bluepeak", "zenvolt", "cloudhive", "metrosoft"]
A = ["North", "Silver", "Cedar", "Quartz", "Harbor", "Maple", "Iron", "Coral", "Amber", "Willow", "Copper", "Falcon", "Juniper", "Lotus"]
B = ["field", "stone", "works", "line", "point", "grid", "forge", "leaf", "gate", "bridge", "wave", "mark", "root", "nest"]


def phone(rng):
    return f"+91 5{rng.randint(1000, 9999)} {rng.randint(10000, 99999)}"


def make_postings(total: int = 1000, seed: int = 11) -> list[dict]:
    rng = random.Random(seed)
    rows: list[dict] = []

    def add(company, sentences, contact, label):
        rng.shuffle(sentences)
        rows.append(dict(title=rng.choice(ROLES), company=company, label=label, text=" ".join(sentences + [contact]),
                         at=now() - timedelta(days=rng.randint(0, 83), minutes=rng.randint(0, 1400))))

    for i, name in enumerate(RING_NAMES):
        fake = name.replace("o", "0", 1)
        pool = [f"Call {phone(rng)}.", f"Call {phone(rng)}.", f"Write to hr@{name}-careers.example.", f"Visit {fake}-jobs.example to apply.",
                f"Email {name}.recruit@freemail.example.", f"Payment id {name}hr@examplepay."]
        brands = [f"{name.title()} {s}" for s in ("Solutions", "Global", "Infotech", "Services")] + [f"{rng.choice(A)}{rng.choice(B)}" for _ in range(2)]
        for _ in range(rng.randint(9, 20)):
            quiet = rng.random() < 0.35  # clean wording, only the contact details give it away
            body = compose(LEGIT, "test", rng, 3) if quiet else compose(SCAM, "test", rng, rng.randint(2, 3)) + compose(LEGIT, "test", rng, 1)
            add(rng.choice(brands), body, " ".join(rng.sample(pool, 2)), f"ring:{i}")

    for _ in range(40):  # lone scams with no network to find
        add(f"{rng.choice(A)} Hiring", compose(SCAM, "test", rng, 2) + compose(LEGIT, "test", rng, 1), f"Call {phone(rng)}.", "scam")

    agency = f"Contact TalentHarbor Staffing at desk@talentharbor.example or {phone(rng)}."
    for _ in range(35):  # honest agency: one phone, many employers. Must not be flagged.
        add(f"{rng.choice(A)}{rng.choice(B)}", compose(LEGIT, "test", rng, 4), agency, "legit")

    employers = [f"{a}{b}" for a in A for b in B]
    rng.shuffle(employers)
    while len(rows) < total:
        name = employers[len(rows) % len(employers)]
        add(name, compose(LEGIT, "test", rng, rng.randint(3, 5)), f"Apply at {name.lower()}.example or write to jobs@{name.lower()}.example.", "legit")
    return rows


def store(db, *, user_id, title, company, text, result, entity_cache=None, **extra) -> Posting:
    cache = entity_cache if entity_cache is not None else {}
    post = Posting(user_id=user_id, title=title, company=company, text=text,
                   **{k: result[k] for k in ("text_risk", "risk", "band", "confidence", "model_probability", "unknowns", "actions")}, **extra)
    post.evidence = [Evidence(**e, **({"created_at": extra["created_at"]} if "created_at" in extra else {})) for e in result["evidence"]]
    for key in result["entities"]:
        if key not in cache:
            cache[key] = db.scalar(select(Entity).where(Entity.kind == key[0], Entity.value == key[1])) or Entity(kind=key[0], value=key[1])
        post.links.append(EntityLink(entity=cache[key]))
    db.add(post)
    return post


def seed(db) -> int:
    ids = select(Posting.id).where(Posting.simulated)
    for table in (Evidence, EntityLink, Alert):
        db.execute(delete(table).where(table.posting_id.in_(ids)))
    db.execute(delete(Posting).where(Posting.simulated))
    db.commit()

    rows = make_postings()
    probabilities = predict([r["text"] for r in rows])
    cache: dict = {}
    posts = []
    for r, p in zip(rows, probabilities):
        result = assess(r["title"], r["company"], r["text"], probability=p)
        posts.append((store(db, user_id=None, title=r["title"], company=r["company"], text=r["text"], result=result, entity_cache=cache,
                            simulated=True, sim_label=r["label"], created_at=r["at"]), result["entities"], p))
    db.commit()

    # Second pass: every text score exists now, so network evidence can be added in any order
    risky = {n for n, d in build(db).nodes(data=True) if d["kind"] == "posting"}
    for post, ents, p in posts:
        if f"p{post.id}" not in risky:
            continue
        near = neighbours_of(db, ents, exclude_id=post.id)
        result = assess(post.title, post.company, post.text, near, probability=p)
        if result["risk"] != post.risk or len(result["evidence"]) != len(post.evidence):
            post.risk, post.band, post.actions = result["risk"], result["band"], result["actions"]
            post.evidence.append(Evidence(**result["evidence"][-1], created_at=post.created_at))
    db.commit()
    return len(posts)


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    with Session() as session:
        print(f"Seeded {seed(session)} simulated postings", file=sys.stderr)
