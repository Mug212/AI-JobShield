# AI JobShield

**Live demo:** https://ai-jobshield-kzuo.onrender.com (free hosting, so the first visit can take about a minute to wake up. Choose Try the demo account.)

Checks job posts for scam signs, marks the evidence inside the text, and links posts that reuse the same phone, email, website or payment ID.

**Why the network matters:** in a simulation of 1,000 postings with 8 planted scam rings, wording alone caught 69.9% of scams. Adding shared contact details raised that to 93.5%, with no honest post wrongly marked high risk. The data is invented, so this shows the method works. It is not real-world accuracy.

## Run it

You need Python 3.10 or newer. Node.js is not needed, because the web app is already built.

| System | Do this |
| --- | --- |
| Windows | Double-click `START-WINDOWS.bat` |
| Mac or Linux | Run `sh start.sh` |

The first start needs internet to install packages. Then http://127.0.0.1:8000 opens in your browser. Choose **Try the demo account**, or create your own.

If port 8000 is busy, set `PORT=8001` before starting.

## What is inside

| Module | What it does |
| --- | --- |
| Job check | 12 rules, a text model and network evidence, combined into one explained score |
| Fraud network | Groups connected postings, spots look-alike domains, and lets you investigate any identifier |
| Company check | Compares name and domain, looks up DNS and registration date |
| Resume match | Reads PDF, DOCX or TXT, compares it with a job, and plans what to learn |
| Interview practice | 20 questions in 5 roles, scored with a fixed rubric |
| Alerts and reports | Alerts on network matches, weekly trend, PDF report |
| How well it works | Test results, hard cases and every mistake it made on them |

## How a score is made

```
job post
  ├─ rules ........ exact words, position in text, handles "we never charge a fee"
  ├─ text model ... TF-IDF + logistic regression, can add at most half the risk scale
  └─ network ...... other high-risk posts that share an identifier
        ↓
  noisy-OR: 1 - (1-a)(1-b)(1-c)   →   0-100 score, confidence, evidence, unknowns
```

- **Score 60 or more** is high risk, 30 to 59 means be careful.
- **The network uses only the wording score of other posts,** so suspicion cannot feed on itself.
- **Shared contact details are a lead, not proof.** The simulation has an honest staffing agency with one phone number and many employers, and it is correctly not flagged.

## Stack

React, TypeScript, Tailwind and Recharts. FastAPI and SQLAlchemy. scikit-learn and NetworkX. SQLite by default, PostgreSQL through `DATABASE_URL`.

```
backend/app/   entities.py rules.py scoring.py network.py   detection
               career.py services.py seed.py                 resume, interview, accounts, simulator
               main.py db.py                                 API and tables
backend/tests/ 21 tests
frontend/src/  React pages
docs/          model card, design decisions, demo script
```

## Develop

```
pip install -r backend/requirements.txt pytest
cd backend
python -m pytest
python -m uvicorn app.main:app --reload

cd frontend
npm install
npm run dev        # http://localhost:5173
npm run build      # updates the version that run.py serves
```

- **Train on real data:** download the "Real or Fake Job Postings" CSV from Kaggle, check its licence, stop the app, then run `python -m app.scoring --csv path/to/file.csv` in `backend`. Rebuild the demo data afterwards from the admin panel.
- **Make an admin:** register, then run `python -m app.make_admin you@mail.com` in `backend`.
- **Optional AI summary:** set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` for any OpenAI-compatible API. Only the job title and the evidence descriptions are sent, never the full post. It cannot change the score.

## Put it online

`docker compose up --build` starts the app with PostgreSQL. For a public site, set `JWT_SECRET`, a strong `DB_PASSWORD`, and HTTPS. Set `DEMO_MODE=false` if you do not want the shared demo account.

## Limits

- The included model learned from invented English sentences. It has not been tested on real postings.
- Company registration is not automated. The app points to the MCA portal instead.
- Rate limits live in memory, so they reset on restart and work for one server process.
- Interview scoring looks for ideas and structure. It cannot tell if a fluent answer is wrong.
