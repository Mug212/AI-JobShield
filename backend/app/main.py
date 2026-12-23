"""HTTP API. Also serves the built React app, so one command runs everything."""
import json
import re
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select

from . import career, network, services
from .db import DEMO_MODE, Alert, Base, Entity, EntityLink, Evidence, Interview, Posting, ResumeCheck, Session, User, engine, now
from .entities import extract
from .scoring import METRICS_PATH, assess, bundle
from .seed import seed, store

DEMO = ("demo@jobshield.example", "demo1234")
MAX_UPLOAD = 3 * 1024 * 1024
_sim_cache: dict = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    bundle()  # trains on first start
    with Session() as db:
        if DEMO_MODE:
            if not db.scalar(select(User).where(User.email == DEMO[0])):
                db.add(User(email=DEMO[0], name="Demo user", password_hash=services.hash_password(DEMO[1])))
                db.commit()
            if not db.scalar(select(func.count(Posting.id)).where(Posting.simulated)):
                seed(db)
        _sim_cache.update(network.evaluate_simulation(db))
    yield


app = FastAPI(title="AI JobShield", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def get_db():
    with Session() as db:
        yield db


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)), db=Depends(get_db)) -> User:
    uid = services.read_token(cred.credentials) if cred else None
    user = db.get(User, uid) if uid else None
    if not user:
        raise HTTPException(401, "Please sign in again.")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admins only.")
    return user


def limit(key: str, count: int):
    if not services.allow(key, count):
        raise HTTPException(429, "Too many requests. Wait a minute and try again.")


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=200)

    @field_validator("email")
    @classmethod
    def valid(cls, v):
        v = v.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Enter a valid email address")
        return v


class Register(Login):
    name: str = Field(min_length=1, max_length=100)


class ScanIn(BaseModel):
    title: str = Field("", max_length=200)
    company: str = Field("", max_length=200)
    text: str = Field(min_length=20, max_length=20_000)


class CompanyIn(BaseModel):
    name: str = Field("", max_length=200)
    site: str = Field(min_length=3, max_length=300)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=6000)


class StartIn(BaseModel):
    role: str


def user_out(u: User) -> dict:
    return dict(name=u.name, email=u.email, role=u.role)


# ---------- accounts ----------
@app.post("/api/auth/register", status_code=201)
def register(body: Register, request: Request, db=Depends(get_db)):
    limit(f"auth:{request.client.host}", 10)
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "An account with this email already exists.")
    user = User(email=body.email, name=body.name.strip(), password_hash=services.hash_password(body.password))
    db.add(user)
    db.commit()
    return dict(token=services.make_token(user.id), user=user_out(user))


@app.post("/api/auth/login")
def login(body: Login, request: Request, db=Depends(get_db)):
    limit(f"auth:{request.client.host}", 10)
    user = db.scalar(select(User).where(User.email == body.email))
    if not user or not services.check_password(body.password, user.password_hash):
        raise HTTPException(401, "Email or password is wrong.")
    return dict(token=services.make_token(user.id), user=user_out(user))


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user_out(user)


def remove_postings(db, ids: list[int]):
    if ids:
        for t in (Alert, Evidence, EntityLink):
            db.execute(delete(t).where(t.posting_id.in_(ids)))
        db.execute(delete(Posting).where(Posting.id.in_(ids)))
        # Identifiers nobody uses any more are personal data without a purpose
        db.execute(delete(Entity).where(Entity.id.not_in(select(EntityLink.entity_id))))


@app.delete("/api/me", status_code=204)
def delete_me(user=Depends(current_user), db=Depends(get_db)):
    if user.email == DEMO[0]:
        raise HTTPException(400, "The shared demo account cannot be deleted.")
    remove_postings(db, list(db.scalars(select(Posting.id).where(Posting.user_id == user.id))))
    for t in (ResumeCheck, Interview, Alert):
        db.execute(delete(t).where(t.user_id == user.id))
    db.execute(delete(User).where(User.id == user.id))
    db.commit()


# ---------- scans ----------
def scan_row(p: Posting) -> dict:
    return dict(id=p.id, title=p.title, company=p.company, risk=p.risk, band=p.band, created_at=p.created_at.isoformat(), simulated=p.simulated)


def scan_out(p: Posting) -> dict:
    ev = sorted(p.evidence, key=lambda e: -e.weight)
    return scan_row(p) | dict(
        text=p.text, text_risk=p.text_risk, confidence=p.confidence, model_probability=p.model_probability, unknowns=p.unknowns, actions=p.actions,
        entities=[dict(kind=l.entity.kind, value=l.entity.value) for l in p.links],
        evidence=[dict(source=e.source, code=e.code, title=e.title, detail=e.detail, weight=e.weight, start=e.start, end=e.end,
                       status=e.status, at=e.created_at.isoformat()) for e in ev])


def visible(db, scan_id: int, user: User) -> Posting:
    post = db.get(Posting, scan_id)
    if not post or not (post.simulated or post.user_id == user.id):
        raise HTTPException(404, "Scan not found.")  # same answer for "missing" and "not yours"
    return post


@app.post("/api/scans", status_code=201)
def create_scan(body: ScanIn, user=Depends(current_user), db=Depends(get_db)):
    limit(f"scan:{user.id}", 30)
    text, title = body.text.strip(), body.title.strip() or "Untitled job post"
    result = assess(title, body.company.strip(), text, network.neighbours_of(db, extract(text), text=text))
    post = store(db, user_id=user.id, title=title, company=body.company.strip(), text=text, result=result)
    db.flush()
    lead = next((e for e in result["evidence"] if e["source"] == "network"), None)
    if lead:
        db.add(Alert(user_id=user.id, posting_id=post.id, message=f"{title}: {lead['title'].lower()}."))
    db.commit()
    return scan_out(post) | dict(summary=services.llm_explain(title, post.risk, result["evidence"]))


@app.get("/api/scans")
def list_scans(user=Depends(current_user), db=Depends(get_db)):
    return [scan_row(p) for p in db.scalars(select(Posting).where(Posting.user_id == user.id).order_by(Posting.id.desc()).limit(200))]


@app.get("/api/scans/{scan_id}")
def get_scan(scan_id: int, user=Depends(current_user), db=Depends(get_db)):
    return scan_out(visible(db, scan_id, user))


@app.delete("/api/scans/{scan_id}", status_code=204)
def delete_scan(scan_id: int, user=Depends(current_user), db=Depends(get_db)):
    if visible(db, scan_id, user).user_id != user.id:
        raise HTTPException(403, "Simulated postings cannot be deleted here.")
    remove_postings(db, [scan_id])
    db.commit()


@app.get("/api/scans/{scan_id}/report.pdf")
def scan_pdf(scan_id: int, user=Depends(current_user), db=Depends(get_db)):
    return Response(services.pdf_report(visible(db, scan_id, user)), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="jobshield-report-{scan_id}.pdf"'})


# ---------- dashboard ----------
@app.get("/api/overview")
def overview(user=Depends(current_user), db=Depends(get_db)):
    posts = db.execute(select(Posting.band, Posting.created_at, Posting.user_id)).all()
    weeks = [dict(week=w, high=0, caution=0) for w in range(12)]
    for band, at, _ in posts:
        age = (now() - at).days // 7
        if age < 12 and band != "low":
            weeks[11 - age][band] += 1
    for w in weeks:
        w["week"] = "Now" if w["week"] == 11 else f"-{11 - w['week']}w"
    signs = db.execute(select(Evidence.title, Evidence.code, func.count()).where(Evidence.source == "rule", Evidence.code != "brand_mismatch")
                       .group_by(Evidence.code, Evidence.title).order_by(func.count().desc()).limit(7)).all()
    found = [c for c, _ in network.clusters(network.build(db)) if c["flagged"]]
    alerts = db.scalars(select(Alert).where(Alert.user_id == user.id).order_by(Alert.id.desc()).limit(6))
    return dict(total=len(posts), mine=sum(p.user_id == user.id for p in posts), bands=Counter(p.band for p in posts), weeks=weeks,
                signs=[dict(title=t, count=n) for t, _, n in signs], clusters=found[:5], cluster_count=len(found),
                hidden=sum(c["hidden"] for c in found),
                alerts=[dict(posting_id=a.posting_id, message=a.message, at=a.created_at.isoformat()) for a in alerts])


# ---------- fraud network ----------
def private_labels(db, graph: dict, user: User) -> dict:
    """Other people's scans still strengthen the network, but their titles stay private."""
    mine = set(db.scalars(select(Posting.id).where(Posting.user_id == user.id)))
    for n in graph["nodes"]:
        if n["kind"] == "posting":
            n["open"] = n["simulated"] or int(n["id"][1:]) in mine
            if not n["open"]:
                n["label"], n["company"] = "Posting from another user", ""
    return graph


@app.get("/api/network/clusters")
def list_clusters(user=Depends(current_user), db=Depends(get_db)):
    return [c for c, _ in network.clusters(network.build(db))][:60]


@app.get("/api/network/clusters/{cluster_id}")
def one_cluster(cluster_id: int, user=Depends(current_user), db=Depends(get_db)):
    g = network.build(db)
    for info, comp in network.clusters(g):
        if info["id"] == cluster_id:
            return dict(info=info, graph=private_labels(db, network.draw(g, comp), user))
    raise HTTPException(404, "Cluster not found.")


@app.get("/api/network/investigate")
def investigate(q: str, user=Depends(current_user), db=Depends(get_db)):
    """What-if: start from one identifier and walk outwards."""
    import networkx as nx
    q = q.strip().lower()
    keys = {v for _, v in extract(q)} | {q}
    if len(q) < 4:
        raise HTTPException(422, "Enter at least 4 characters.")
    g = network.build(db)
    start = next((n for n, d in g.nodes(data=True) if d["kind"] != "posting" and d["label"] in keys), None)
    if not start:
        raise HTTPException(404, "No posting uses this identifier. That does not make it safe.")
    reach = nx.single_source_shortest_path_length(g, start, cutoff=4)
    posts = [n for n in reach if g.nodes[n]["kind"] == "posting"]
    steps = [dict(postings=sum(reach[n] <= d for n in posts), high=sum(reach[n] <= d and g.nodes[n]["risk"] >= 60 for n in posts)) for d in (1, 3)]
    return dict(value=g.nodes[start]["label"], kind=g.nodes[start]["kind"], direct=steps[0], extended=steps[1],
                graph=private_labels(db, network.draw(g, set(reach), focus=start), user))


# ---------- company, resume, interview ----------
@app.post("/api/company/check")
def company_check(body: CompanyIn, user=Depends(current_user), db=Depends(get_db)):
    limit(f"company:{user.id}", 15)
    blank = dict(resolves=None, registered=None)
    try:
        domain = services.check_company(body.name, body.site, blank, dict(total=0, risky=0))["domain"]
        return services.check_company(body.name, body.site, services.lookup_live(domain), network.neighbours_of(db, [("domain", domain)]))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/resume/analyze")
def resume(file: UploadFile = File(), job: str = Form("", max_length=20_000), user=Depends(current_user), db=Depends(get_db)):
    limit(f"resume:{user.id}", 15)
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "The file is larger than 3 MB.")
    try:
        result = career.analyse_resume(career.read_resume(file.filename or "", data), job)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.add(ResumeCheck(user_id=user.id, filename=(file.filename or "resume")[:200], skills=result["skills"], match=result["job"] and result["job"]["match"]))
    db.commit()
    return result


@app.get("/api/interviews")
def interviews(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(select(Interview).where(Interview.user_id == user.id, Interview.score.is_not(None)).order_by(Interview.id.desc()).limit(20))
    return dict(roles=list(career.QUESTIONS), history=[dict(id=i.id, role=i.role, score=i.score, at=i.created_at.isoformat()) for i in rows])


@app.post("/api/interviews", status_code=201)
def start_interview(body: StartIn, user=Depends(current_user), db=Depends(get_db)):
    if body.role not in career.QUESTIONS:
        raise HTTPException(422, "Unknown role.")
    item = Interview(user_id=user.id, role=body.role, answers=[])
    db.add(item)
    db.commit()
    return dict(id=item.id, total=len(career.QUESTIONS[body.role]), question=career.QUESTIONS[body.role][0]["q"])


@app.post("/api/interviews/{interview_id}/answer")
def answer(interview_id: int, body: AnswerIn, user=Depends(current_user), db=Depends(get_db)):
    item = db.get(Interview, interview_id)
    if not item or item.user_id != user.id:
        raise HTTPException(404, "Interview not found.")
    questions = career.QUESTIONS[item.role]
    if len(item.answers) >= len(questions):
        raise HTTPException(409, "This interview is finished.")
    result = career.grade(item.role, len(item.answers), body.answer)
    item.answers = [*item.answers, result]
    done = len(item.answers) == len(questions)
    if done:
        item.score = round(sum(a["score"] for a in item.answers) / len(questions))
    db.commit()
    return dict(result=result, done=done, score=item.score, next=None if done else questions[len(item.answers)]["q"])


# ---------- model report and admin ----------
@app.get("/api/model")
def model_report(user=Depends(current_user)):
    return json.loads(METRICS_PATH.read_text()) | dict(simulation=_sim_cache)


@app.get("/api/admin/stats")
def admin_stats(_: User = Depends(admin_user), db=Depends(get_db)):
    count = lambda t: db.scalar(select(func.count(t.id)))
    return dict(users=count(User), postings=count(Posting), entities=count(Entity), interviews=count(Interview), resumes=count(ResumeCheck))


@app.post("/api/admin/reseed")
def reseed(_: User = Depends(admin_user), db=Depends(get_db)):
    n = seed(db)
    _sim_cache.clear()
    _sim_cache.update(network.evaluate_simulation(db))
    return dict(postings=n)


@app.get("/api/health")
def health():
    return dict(ok=True, demo=DEMO_MODE)


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
