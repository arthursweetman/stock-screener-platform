# Stock Screener Platform

**A full-stack, serverless stock screening platform on Google Cloud.** Two daily batch jobs refresh fundamentals for every NASDAQ and NYSE ticker and screen them for growth. A secured API serves the current picks to a React dashboard.

<!-- TODO: replace with the live site URL -->
**[Live demo](https://YOUR-SITE.web.app)**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?logo=flask&logoColor=white)
![React](https://img.shields.io/badge/React_19-TypeScript-61DAFB?logo=react&logoColor=black)
![Cloud Run](https://img.shields.io/badge/Cloud_Run-4285F4?logo=googlecloud&logoColor=white)
![Firestore](https://img.shields.io/badge/Firestore-FFCA28?logo=firebase&logoColor=black)
![Firebase Hosting](https://img.shields.io/badge/Firebase_Hosting-App_Check-FFA000?logo=firebase&logoColor=white)

<!-- TODO: add a dashboard screenshot at docs/dashboard.png -->
![Dashboard](docs/dashboard.png)

## Architecture

```mermaid
flowchart LR
    yf[(yfinance)]

    subgraph Batch["Daily batch (Cloud Run Jobs)"]
        updater[Data updater]
        screener[Screener]
    end

    gcs[(Cloud Storage<br/>fundamentals per ticker)]
    fs[(Firestore<br/>current picks + history)]

    subgraph Serve["Serving (Cloud Run services)"]
        api[API · Flask]
        chart[Chart service · Flask]
    end

    hosting[Firebase Hosting<br/>rewrites + App Check]
    web[React dashboard]

    yf --> updater --> gcs --> screener --> fs
    gcs --> api
    fs --> api
    yf --> chart
    api --> hosting
    chart --> hosting
    hosting <--> web
```

## How it works

| Service | Runs as | What it does |
|---|---|---|
| [`data_updater`](services/data_updater) | Cloud Run Job, daily | Pulls the latest quarterly earnings and income statements for every NASDAQ/NYSE ticker and merges them into per-ticker CSVs in Cloud Storage. |
| [`screener`](services/screener) | Cloud Run Job, daily after the update | Scores every ticker on EPS growth, sales growth and relative strength vs. the S&P 500, then writes today's picks and a dated snapshot to Firestore. |
| [`api`](services/api) | Cloud Run service | Read-only Flask API over Cloud Storage and Firestore: current picks, picks history, financial statements and company info. |
| [`chart_service`](services/chart_service) | Cloud Run service | Renders price charts on demand with mplfinance. |
| [`web`](web) | Firebase Hosting | React + TypeScript + Tailwind dashboard for researching the current picks. |

## Engineering highlights

- **Automated data pipeline.** Two scheduled jobs run with no manual steps: ingest, then screen. Firestore keeps both the live picks and a day-by-day history.
- **Locked-down API for a public site.** I set the requirement that anyone can use the dashboard but only the dashboard can call the API, and enforced it with Firebase App Check.
- **Cost guardrails.** Each service is capped at 2 instances, and responses are cached for an hour because the data changes once a day.
- **No secrets in the repo.** Config comes from environment variables, and credentials come from Application Default Credentials and dedicated service accounts.
- **Separate DEV and PROD.** Each has its own Firestore database. DEV runs against a local copy of the data and can replay the screen over past dates.
- **Monorepo of independent services.** Each service has its own Dockerfile and dependencies and deploys on its own.
- **AI-assisted, human-directed.** Started in July 2025 as hand-written Python, grew with Cursor as a pair programmer, then refactored with Claude Code in Dec 2026 under a strict "every change removes more lines than it adds" rule. I set the architecture and requirements; AI helped build them.

<details>
<summary><b>Deploy your own</b></summary>

Requires your own Google Cloud project with a Cloud Storage bucket and Firestore. Set the env vars in each `.env.example` (copy it to `.env`), and sign in with `gcloud auth application-default login`.

```bash
# Backend (Python 3.12), one terminal per service
cd services/api && pip install -r requirements.txt && python app.py            # :8080
cd services/chart_service && pip install -r requirements.txt && python app.py  # :8081
cd services/screener && pip install -r requirements.txt && python lib/run.py   # DEV screen

# Frontend
cd web && npm install && npm run dev                                            # :5173
```

</details>

---

Built by [Arthur Sweetman](https://github.com/arthursweetman). Picks are a research starting point, not investment advice.
