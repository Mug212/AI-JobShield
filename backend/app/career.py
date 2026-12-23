"""Resume matching, skill gaps and the interview simulator."""
import io
import re
import zipfile

from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# skill: (area, study hours, extra spellings)
SKILLS: dict[str, tuple[str, int, list[str]]] = {
    "Python": ("language", 40, []), "JavaScript": ("language", 40, ["js", "es6"]), "TypeScript": ("language", 20, ["ts"]),
    "Java": ("language", 50, []), "C++": ("language", 60, ["cpp"]), "C": ("language", 40, []), "C#": ("language", 50, ["csharp"]),
    "Go": ("language", 35, ["golang"]), "PHP": ("language", 35, []), "SQL": ("data", 25, []), "R": ("language", 35, []),
    "HTML": ("frontend", 10, ["html5"]), "CSS": ("frontend", 20, ["css3"]), "React": ("frontend", 35, ["react.js", "reactjs"]),
    "Next.js": ("frontend", 20, ["nextjs"]), "Angular": ("frontend", 40, []), "Vue": ("frontend", 30, ["vue.js"]),
    "Tailwind CSS": ("frontend", 8, ["tailwind"]), "Redux": ("frontend", 12, []),
    "Node.js": ("backend", 30, ["nodejs", "node js"]), "Express": ("backend", 15, ["express.js", "expressjs"]),
    "FastAPI": ("backend", 15, []), "Flask": ("backend", 15, []), "Django": ("backend", 35, []), "Spring Boot": ("backend", 45, ["spring"]),
    "REST APIs": ("backend", 12, ["rest api", "restful", "rest"]), "GraphQL": ("backend", 15, []), "JWT": ("backend", 5, []),
    "Microservices": ("backend", 25, []), "Redis": ("data", 10, []), "Celery": ("backend", 10, []), "Kafka": ("data", 25, []),
    "PostgreSQL": ("data", 20, ["postgres"]), "MySQL": ("data", 15, []), "MongoDB": ("data", 15, ["mongo"]), "Power BI": ("data", 20, ["powerbi"]),
    "Excel": ("data", 12, []), "Tableau": ("data", 20, []), "Pandas": ("ml", 20, []), "NumPy": ("ml", 12, []),
    "Scikit-learn": ("ml", 25, ["sklearn", "scikit learn"]), "Machine Learning": ("ml", 60, ["ml"]), "Deep Learning": ("ml", 60, []),
    "NLP": ("ml", 40, ["natural language processing"]), "PyTorch": ("ml", 40, []), "TensorFlow": ("ml", 40, []), "OpenCV": ("ml", 20, []),
    "Statistics": ("ml", 30, []), "LLMs": ("ml", 25, ["llm", "large language models", "generative ai"]),
    "Docker": ("devops", 15, []), "Kubernetes": ("devops", 40, ["k8s"]), "AWS": ("devops", 40, ["amazon web services"]),
    "Azure": ("devops", 40, []), "GCP": ("devops", 40, ["google cloud"]), "CI/CD": ("devops", 12, ["github actions", "jenkins"]),
    "Linux": ("devops", 20, []), "Git": ("devops", 8, ["github"]), "Testing": ("practice", 15, ["unit tests", "unit testing", "pytest", "jest"]),
    "Network Security": ("security", 40, ["networking"]), "OWASP": ("security", 15, ["owasp top 10"]), "SIEM": ("security", 30, ["splunk"]),
    "Penetration Testing": ("security", 60, ["pentesting", "vapt"]), "Threat Intelligence": ("security", 25, []),
    "Incident Response": ("security", 25, []), "Data Structures": ("practice", 60, ["dsa", "algorithms"]), "System Design": ("practice", 40, []),
    "Agile": ("practice", 5, ["scrum"]), "Figma": ("frontend", 12, []),
}
PROOF = {
    "language": "Solve 15 small problems with it, then port one of your existing scripts.",
    "frontend": "Rebuild one screen of a site you use and deploy it.",
    "backend": "Add it to a small API with validation, errors and tests.",
    "data": "Load a public dataset and answer five questions with it.",
    "ml": "Train a baseline, report precision and recall, and write down its failures.",
    "devops": "Use it to ship a project you already have.",
    "security": "Do a hands-on lab in a legal practice environment and publish your notes.",
    "practice": "Apply it to one existing repository and show the before and after.",
}
PROFILES = {
    "Full-stack developer": ["JavaScript", "TypeScript", "React", "Node.js", "Express", "MongoDB", "SQL", "REST APIs", "Git", "Docker"],
    "Frontend developer": ["HTML", "CSS", "JavaScript", "TypeScript", "React", "Tailwind CSS", "Git", "Testing"],
    "Python backend developer": ["Python", "FastAPI", "Django", "SQL", "PostgreSQL", "REST APIs", "Redis", "Docker", "Git", "Testing"],
    "Data analyst": ["SQL", "Excel", "Power BI", "Python", "Pandas", "Statistics", "Tableau"],
    "Machine learning engineer": ["Python", "NumPy", "Pandas", "Scikit-learn", "Machine Learning", "PyTorch", "NLP", "Docker", "Statistics"],
    "Security analyst": ["Network Security", "Linux", "SIEM", "OWASP", "Incident Response", "Threat Intelligence", "Python"],
    "DevOps engineer": ["Linux", "Docker", "Kubernetes", "AWS", "CI/CD", "Git", "Python"],
}


def _pattern(name: str, extra: list[str]) -> re.Pattern:
    # Short names like C, R and Go are only accepted in capitals, or "go to the office" would count as a skill
    if len(name) <= 2 and name.isalpha():
        core, flags = rf"{name}(?![+#&/])", 0
        if extra:
            core += "|" + "|".join(map(re.escape, extra))
    else:
        core, flags = "|".join(re.escape(s) for s in [name, *extra]), re.I
    return re.compile(rf"(?<![\w+#.&/-])(?:{core})(?![\w+#])", flags)


PATTERNS = {name: _pattern(name, spec[2]) for name, spec in SKILLS.items()}
PATTERNS["CI/CD"] = re.compile(r"\bci\s?/\s?cd\b|github actions|jenkins", re.I)


def find_skills(text: str) -> list[str]:
    return [s for s, p in PATTERNS.items() if p.search(text)]


def read_resume(filename: str, data: bytes) -> str:
    """Trust the file's first bytes, not its extension."""
    if data.startswith(b"%PDF"):
        try:
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join((page.extract_text() or "") for page in reader.pages[:15])
        except Exception as exc:
            raise ValueError("This PDF could not be read. Try exporting it again.") from exc
    elif data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                info = z.getinfo("word/document.xml")
                if info.file_size > 8_000_000:  # stops zip bombs
                    raise ValueError("This Word file is too large.")
                xml = z.read(info).decode("utf-8", "replace")
        except (KeyError, zipfile.BadZipFile) as exc:
            raise ValueError("This is not a Word (.docx) file.") from exc
        text = re.sub(r"<[^>]+>", "", xml.replace("</w:p>", "\n").replace("<w:tab/>", " ")).replace("&amp;", "&")
    elif filename.lower().endswith((".txt", ".md")) and b"\0" not in data:
        text = data.decode("utf-8", "replace")
    else:
        raise ValueError("Upload a PDF, DOCX or TXT resume.")
    if len(text.split()) < 20:
        raise ValueError("Almost no text was found. A scanned resume needs to be exported as text first.")
    return text


def roadmap(missing: list[str]) -> list[dict]:
    order = ["language", "practice", "data", "frontend", "backend", "ml", "security", "devops"]
    steps, week = [], 1.0
    for s in sorted(missing, key=lambda m: (order.index(SKILLS[m][0]), SKILLS[m][1])):
        area, hours, _ = SKILLS[s]
        end = week + hours / 12  # assumes 12 study hours a week
        steps.append(dict(skill=s, area=area, hours=hours, from_week=int(week), to_week=max(int(week), int(end - 0.01)), proof=PROOF[area]))
        week = end
    return steps


def analyse_resume(text: str, job: str) -> dict:
    have = find_skills(text)
    fits = sorted((dict(role=r, match=round(100 * len(set(n) & set(have)) / len(n)), missing=[s for s in n if s not in have])
                   for r, n in PROFILES.items()), key=lambda f: -f["match"])
    out = dict(skills=have, roles=fits, job=None)
    if job.strip():
        need = find_skills(job)
        matched = [s for s in need if s in have]
        tf = TfidfVectorizer(stop_words="english", sublinear_tf=True).fit_transform([text, job])
        wording = float(cosine_similarity(tf[0], tf[1])[0][0])
        coverage = len(matched) / len(need) if need else None
        # Skill coverage matters most; wording overlap is a small tie-breaker
        match = round(100 * (0.85 * coverage + 0.15 * min(1, wording * 2.5))) if need else None
        missing = [s for s in need if s not in have]
        out["job"] = dict(match=match, needed=need, matched=matched, missing=missing, wording=round(100 * wording))
        out["roadmap"], out["roadmap_for"] = roadmap(missing), "this job"
    else:
        out["roadmap"], out["roadmap_for"] = roadmap(fits[0]["missing"]), fits[0]["role"]
    return out


# ---------- interview simulator ----------
# question, then the ideas a good answer covers. Each idea lists accepted wordings.
Q = dict
QUESTIONS: dict[str, list[dict]] = {
    "Full-stack": [
        Q(q="What happens between typing a URL and seeing the page?", ideas={"DNS lookup": ["dns"], "TCP/TLS connection": ["tcp", "tls", "ssl", "https", "handshake"], "HTTP request and response": ["request", "response"], "Server work": ["server", "backend", "database"], "Browser rendering": ["render", "dom", "css", "parse"]}),
        Q(q="How do you stop one user from reading another user's data in an API?", ideas={"Authentication": ["authenticat", "jwt", "session", "token", "login"], "Ownership check on the server": ["owner", "user id", "userid", "user_id", "belongs", "authoriz", "authoris"], "Not trusting client input": ["client", "never trust", "frontend", "validate"], "Correct status codes": ["403", "404", "401", "forbidden"], "Tests for it": ["test"]}),
        Q(q="A React page re-renders too often and feels slow. How do you fix it?", ideas={"Measure first": ["profiler", "devtools", "measure", "profile"], "State placement": ["state", "lift", "context"], "Memoisation": ["memo", "usecallback", "usememo"], "Stable keys and lists": ["key", "virtual", "pagination", "window"], "Confirm the improvement": ["compare", "before and after", "verify", "again", "result"]}),
        Q(q="When would you choose MongoDB over PostgreSQL, and when not?", ideas={"Data shape": ["schema", "document", "structure", "relational"], "Relations and joins": ["join", "relation", "foreign"], "Transactions": ["transaction", "acid", "consisten"], "Query patterns": ["query", "queries", "access pattern", "index"], "A concrete example": ["for example", "for instance", "e.g", "in my project", "such as"]}),
    ],
    "Python backend": [
        Q(q="When does async help a Python API, and when does it not?", ideas={"I/O-bound work": ["i/o", "io-bound", "io bound", "network", "database"], "CPU-bound limits": ["cpu"], "Event loop": ["event loop", "loop"], "Blocking calls": ["block"], "Workers or processes": ["worker", "process", "thread", "celery", "queue"]}),
        Q(q="An endpoint got slow after launch. Walk me through your investigation.", ideas={"Logs and metrics": ["log", "metric", "monitor", "trace"], "Query analysis": ["query", "explain", "n+1", "sql"], "Indexes": ["index"], "Caching": ["cache", "redis"], "Verify the fix": ["verify", "measure", "benchmark", "compare", "load test"]}),
        Q(q="How do you store passwords safely?", ideas={"Hashing, not encryption": ["hash"], "Slow algorithm": ["bcrypt", "argon", "scrypt", "slow", "pbkdf2"], "Unique salt": ["salt"], "Rate limiting": ["rate limit", "lockout", "brute"], "Never logging them": ["log", "plain text", "plaintext"]}),
        Q(q="What makes an API endpoint idempotent, and why does it matter?", ideas={"Same effect when repeated": ["same result", "same effect", "repeat", "multiple times", "twice"], "Retries": ["retry", "retries", "timeout", "network fail"], "HTTP methods": ["put", "delete", "get", "post"], "Idempotency key": ["key", "unique id", "request id"], "Payment-style example": ["payment", "order", "charge", "example"]}),
    ],
    "Data & ML": [
        Q(q="Your fraud model has 99% accuracy. Why might it still be useless?", ideas={"Class imbalance": ["imbalance", "rare", "majority", "1%"], "Precision and recall": ["precision", "recall"], "Confusion matrix": ["confusion", "false negative", "false positive"], "Cost of mistakes": ["cost", "impact", "loss"], "Better threshold or metric": ["threshold", "pr curve", "f1", "auc"]}),
        Q(q="What is data leakage and how do you prevent it?", ideas={"Definition": ["future", "not available", "test data", "information from"], "Split first": ["split", "before"], "Pipelines": ["pipeline", "fit on train", "fit only"], "Duplicates or groups": ["duplicate", "group", "same user"], "Suspiciously good results": ["too good", "suspicious", "unrealistic", "high score"]}),
        Q(q="How would you explain one prediction to a non-technical user?", ideas={"Top factors": ["feature", "factor", "reason", "shap", "coefficient"], "Plain language": ["plain", "simple", "language", "jargon"], "Uncertainty": ["confidence", "uncertain", "probab"], "What to do next": ["next step", "action", "recommend"], "Limits": ["limit", "not proof", "wrong", "mistake"]}),
        Q(q="How do you know when a deployed model needs retraining?", ideas={"Drift": ["drift", "distribution", "change"], "Monitoring": ["monitor", "track", "dashboard"], "Fresh labels": ["label", "ground truth", "feedback"], "Compare with the old model": ["compare", "shadow", "a/b", "champion"], "Safe rollout": ["rollback", "version", "gradual", "canary"]}),
    ],
    "Cybersecurity": [
        Q(q="A user reports a phishing email. What are your first steps?", ideas={"Preserve evidence": ["preserve", "evidence", "header", "screenshot", "copy"], "Scope": ["who else", "scope", "other users", "how many"], "Contain": ["block", "contain", "quarantine", "isolate"], "Credentials": ["password", "reset", "mfa", "session"], "Communicate and document": ["report", "document", "inform", "awareness", "notify"]}),
        Q(q="Explain SQL injection and the correct fix.", ideas={"Input becomes code": ["input", "concatenat", "query"], "Parameterised queries": ["parameter", "prepared", "bind"], "Least privilege": ["privilege", "permission"], "Validation as a second layer": ["validat", "allowlist", "whitelist"], "Impact": ["data", "bypass", "delete", "leak"]}),
        Q(q="Two scam posts share a phone number. What can and can't you conclude?", ideas={"It is a lead, not proof": ["lead", "not proof", "doesn't prove", "does not prove", "cannot prove"], "Innocent explanations": ["agency", "recycled", "reused", "spoof", "innocent"], "Look for more links": ["domain", "email", "other", "more evidence"], "Confidence": ["confidence", "likelihood", "certain"], "Record the source": ["source", "timestamp", "document", "record"]}),
        Q(q="What is the difference between authentication and authorization?", ideas={"Identity": ["identity", "who you are", "who the user"], "Permissions": ["permission", "allowed", "access", "what you can"], "Order": ["first", "then", "after", "before"], "Example": ["example", "admin", "login", "role"], "Failure case": ["403", "401", "broken", "idor", "vulnerab"]}),
    ],
    "HR & behavioural": [
        Q(q="Tell me about a project you are proud of.", ideas={"The problem": ["problem", "because", "needed", "goal", "issue"], "Your own part": ["i built", "i designed", "i wrote", "my role", "i was responsible", "i created", "i developed"], "A hard decision": ["chose", "decided", "challenge", "difficult", "trade"], "The result": ["result", "users", "improved", "reduced", "launched", "deployed"], "What you learned": ["learn", "next time", "would change", "improve"]}),
        Q(q="Describe a time you disagreed with a teammate.", ideas={"Situation": ["when", "during", "project", "team"], "Listening": ["listen", "understand", "asked", "their view", "his view", "her view"], "Your reasoning": ["because", "evidence", "data", "explained"], "Resolution": ["agreed", "decided", "compromise", "solution"], "Reflection": ["learn", "since then", "now i"]}),
        Q(q="Why should we hire a fresher like you?", ideas={"Relevant proof": ["project", "internship", "built", "github"], "Match with the role": ["your company", "this role", "your team", "job description"], "Learning speed": ["learn", "quick", "picked up"], "Honest gaps": ["gap", "don't know yet", "still learning", "weak"], "Motivation": ["want", "interested", "excited", "care"]}),
        Q(q="Tell me about a mistake you made at work or in a project.", ideas={"Clear mistake": ["mistake", "wrong", "failed", "forgot", "broke"], "Ownership": ["i told", "my fault", "i took", "responsib", "admitted"], "The fix": ["fixed", "solved", "restored", "corrected"], "Impact": ["impact", "users", "delay", "lost", "hours"], "Prevention": ["now i", "since then", "checklist", "test", "prevent"]}),
    ],
}
FILLERS = re.compile(r"\b(?:um+|uh+|basically|actually|like,|you know|sort of|kind of)\b", re.I)


def grade(role: str, index: int, answer: str) -> dict:
    """Transparent rubric: 60 ideas covered, 20 specifics, 20 clarity."""
    item = QUESTIONS[role][index]
    low, words = answer.lower(), len(answer.split())
    covered = [name for name, keys in item["ideas"].items() if any(re.search(rf"(?<!\w){re.escape(k)}", low) for k in keys)]
    missed = [n for n in item["ideas"] if n not in covered]
    content = round(60 * min(1, len(covered) / 4))
    specifics = 10 * bool(re.search(r"\d", answer)) + 10 * bool(
        re.search(r"for example|for instance|such as|in my|when i|i (?:built|used|wrote|fixed|created|designed|chose)", low))
    length = 12 if 60 <= words <= 260 else 7 if 30 <= words < 60 or words > 260 else 2
    clarity = length + (8 if words >= 30 and len(FILLERS.findall(answer)) <= 2 else 0)
    if words < 12:  # keyword lists are not answers
        content, specifics = min(content, 15), 0
    tips = []
    if words < 60:
        tips.append("Too short. Aim for 60 to 200 words: the point, how it works, one example.")
    if words > 260:
        tips.append("Too long for one answer. Cut it to about a minute and a half of speech.")
    if not re.search(r"\d", answer):
        tips.append("Add a number: users, time saved, size of the data or a status code.")
    if specifics < 10 or not re.search(r"for example|in my|when i|i (?:built|used|fixed)", low):
        tips.append("Give one example from your own work.")
    if missed:
        tips.append(f"Cover next: {', '.join(missed[:3]).lower()}.")
    follow = f"Follow-up: how does {missed[0][0].lower() + missed[0][1:]} fit into your answer?" if missed else "Follow-up: what would break first at ten times the scale?"
    return dict(question=item["q"], answer=answer, score=content + specifics + clarity, content=content, specifics=specifics, clarity=clarity,
                covered=covered, missed=missed, tips=tips, follow_up=follow)
