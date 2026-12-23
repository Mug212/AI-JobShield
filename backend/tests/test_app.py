import os
import tempfile

os.environ["JOBSHIELD_DATA"] = tempfile.mkdtemp()  # tests never touch your real database

import pytest
from fastapi.testclient import TestClient

from app import career, services
from app.entities import extract, skeleton
from app.main import app
from app.rules import run_rules

SCAM = ("You are selected without any interview. Pay Rs 1,500 registration fee today. "
        "Contact HR on WhatsApp +91 51234 56789 and send your Aadhaar card. Only 3 seats left.")
JOB = "We need a Python developer with FastAPI, PostgreSQL and Docker. Two technical interviews. 8-12 LPA. Apply at cedarworks.example."


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_limits():
    services._calls.clear()


def sign_up(client, email):
    r = client.post("/api/auth/register", json=dict(email=email, password="longpassword", name="Test"))
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def auth(client):
    return sign_up(client, "a@test.example")


def codes(text, company=""):
    return {h["code"] for h in run_rules(text, company)}


def test_rules_point_at_the_right_words():
    hit = next(h for h in run_rules(SCAM) if h["code"] == "upfront_payment")
    assert "1,500" in SCAM[hit["start"]:hit["end"]] or "fee" in SCAM[hit["start"]:hit["end"]]


@pytest.mark.parametrize("text", ["We never charge a registration fee.", "There is no security deposit for this role.",
                                  "A registration fee is not required.", "Do not pay Rs 500 to anyone in our name."])
def test_negated_fee_is_not_a_warning(text):
    assert "upfront_payment" not in codes(text)


@pytest.mark.parametrize("text", [
    "To confirm your enrolment, an internship fee of Rs. 1570 must be paid within 48 hours.",
    "A one-time enrolment fee of ₹1,570 is applicable to confirm your internship.",
    "A confirmation fee of Rs 886 is required to issue your offer letter.",
    "Certificate charges of INR 499 are payable before the internship starts.",
    "The offer letter fee is Rs 1,200.",
    "Course access requires a fee of ₹2,999 for LMS login.",
])
def test_internship_fee_wording(text):
    assert "upfront_payment" in codes(text)


@pytest.mark.parametrize("text", [
    "We never charge an internship fee of any kind.",
    "There is no enrolment fee. Stipend 15,000 a month.",
    "Internship for final-year students, stipend 15,000 a month. Certificate on completion.",
    "Work with banks on deposit and refund flows.",
])
def test_internship_fee_wording_no_false_alarm(text):
    assert "upfront_payment" not in codes(text)


def test_brand_mismatch():
    assert "brand_mismatch" in codes("Write to jobs@quick-hire.xyz", "Infosys")
    assert "brand_mismatch" not in codes("Write to jobs@infosys.com", "Infosys")


def test_entities():
    found = extract("Mail hr@novatek-jobs.example, pay novahr@examplepay, call +91 51234 56789 or t.me/novahr. Uses ASP.NET and Node.js")
    assert set(found) == {("email", "hr@novatek-jobs.example"), ("domain", "novatek-jobs.example"), ("upi", "novahr@examplepay"),
                          ("phone", "5123456789"), ("telegram", "novahr")}
    assert skeleton("n0vatek-jobs.example") == skeleton("novatek-careers.example")


def test_scam_scores_above_genuine(client, auth):
    bad = client.post("/api/scans", json=dict(title="Clerk", text=SCAM), headers=auth).json()
    good = client.post("/api/scans", json=dict(title="Dev", company="Cedarworks", text=JOB), headers=auth).json()
    assert bad["band"] == "high" and good["band"] == "low"
    assert bad["evidence"] and bad["actions"]
    pdf = client.get(f"/api/scans/{bad['id']}/report.pdf", headers=auth)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_network_catches_clean_wording(client, auth):
    text = JOB.replace("cedarworks.example", "n0vatek-hiring.example")
    r = client.post("/api/scans", json=dict(title="Dev", company="Nova", text=text), headers=auth).json()
    assert r["text_risk"] < 30 and r["risk"] >= 55
    assert any(e["source"] == "network" for e in r["evidence"])
    assert client.get("/api/overview", headers=auth).json()["alerts"]


def test_repeating_a_scan_adds_no_evidence(client, auth):
    text = "Pay Rs 900 registration fee now, no interview. Call +91 57777 66666 on WhatsApp only."
    runs = [client.post("/api/scans", json=dict(text=text), headers=auth).json() for _ in range(4)]
    assert len({r["risk"] for r in runs}) == 1
    assert not any(e["source"] == "network" for r in runs for e in r["evidence"])


def test_simulation_quality(client, auth):
    sim = client.get("/api/model", headers=auth).json()["simulation"]
    assert sim["postings"] == 1000
    assert sim["rings_found"] == sim["rings"] == 8
    assert sim["false_clusters"] == 0
    assert sim["recall_network"] > sim["recall_text"]
    assert sim["false_alarm_network"] <= 0.02


def test_network_endpoints(client, auth):
    cluster = client.get("/api/network/clusters", headers=auth).json()[0]
    assert client.get(f"/api/network/clusters/{cluster['id']}", headers=auth).json()["graph"]["nodes"]
    r = client.get("/api/network/investigate", params=dict(q=cluster["top"][0]["value"]), headers=auth).json()
    assert r["direct"]["postings"] >= 1 and r["extended"]["postings"] >= r["direct"]["postings"]
    assert client.get("/api/network/investigate", params=dict(q="nobody@nowhere.example"), headers=auth).status_code == 404


def test_users_cannot_see_each_other(client, auth):
    mine = client.post("/api/scans", json=dict(title="Secret title", text=SCAM), headers=auth).json()["id"]
    other = sign_up(client, "b@test.example")
    for call in (client.get, client.delete):
        assert call(f"/api/scans/{mine}", headers=other).status_code == 404
    assert client.get(f"/api/scans/{mine}/report.pdf", headers=other).status_code == 404
    graph = client.get("/api/network/investigate", params=dict(q="5123456789"), headers=other).json()["graph"]
    assert "Secret title" not in str(graph)
    assert client.get("/api/admin/stats", headers=other).status_code == 403
    assert client.get("/api/scans").status_code == 401


def test_delete_account_removes_data(client):
    h = sign_up(client, "gone@test.example")
    client.post("/api/scans", json=dict(text="Interview tomorrow, call +91 59999 88888 please and bring resume"), headers=h)
    assert client.delete("/api/me", headers=h).status_code == 204
    assert client.get("/api/me", headers=h).status_code == 401
    again = sign_up(client, "gone2@test.example")
    assert client.get("/api/network/investigate", params=dict(q="5999988888"), headers=again).status_code == 404


def test_login_rate_limit(client):
    results = [client.post("/api/auth/login", json=dict(email="x@test.example", password="wrongpassword")).status_code for _ in range(12)]
    assert results[0] == 401 and results[-1] == 429


def test_resume(client, auth):
    text = b"Full stack developer. Built REST APIs with Python, React, Node.js, MongoDB and Git. Internship project deployed for two hundred users last year in Srinagar."
    r = client.post("/api/resume/analyze", files=dict(file=("cv.txt", text)), data=dict(job=JOB), headers=auth).json()
    assert "Python" in r["job"]["matched"] and {"FastAPI", "Docker"} <= set(r["job"]["missing"])
    assert r["roles"][0]["role"] == "Full-stack developer"
    bad = client.post("/api/resume/analyze", files=dict(file=("cv.pdf", b"MZ\x00\x01binary")), headers=auth)
    assert bad.status_code == 422


def test_short_skill_names_need_context():
    assert career.find_skills("You go to the office, R&D team, vitamin c") == []
    assert set(career.find_skills("C, C++ and Go")) == {"C", "C++", "Go"}


def test_interview(client, auth):
    s = client.post("/api/interviews", json=dict(role="Cybersecurity"), headers=auth).json()
    for i in range(s["total"]):
        r = client.post(f"/api/interviews/{s['id']}/answer", json=dict(answer="I would block it"), headers=auth).json()
    assert r["done"] and r["score"] < 40
    assert client.post(f"/api/interviews/{s['id']}/answer", json=dict(answer="again"), headers=auth).status_code == 409


def test_company_check_logic():
    near = dict(total=0, risky=0)
    good = services.check_company("Infosys", "https://www.infosys.com/careers", dict(resolves=True, registered="1995-01-01"), near)
    fake = services.check_company("Infosys", "infosys-hiring.xyz", dict(resolves=True, registered=None), near)
    assert good["score"] >= 65 > 40 > fake["score"]


def test_llm_is_optional_and_fails_quietly(monkeypatch):
    assert services.llm_explain("Job", 10, []) is None
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LLM_MODEL", "any")
    assert services.llm_explain("Job", 10, []) is None


def test_kaggle_csv_columns(tmp_path):
    from app.scoring import load_csv
    f = tmp_path / "jobs.csv"
    f.write_text("job_id,title,company_profile,description,requirements,benefits,fraudulent\n1,Dev,Acme,Build things,Python,,0\n2,Clerk,,Pay fee,,,1\n")
    assert load_csv(str(f)) == (["Dev Acme Build things Python ", "Clerk  Pay fee  "], [0, 1])
