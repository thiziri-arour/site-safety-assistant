# Site Safety Assistant

A web platform for construction sites: cameras are checked by AI for workers without a helmet, without a high-visibility vest or inside a danger zone. Each problem becomes an incident that the safety team acknowledges, assigns and resolves, with live alerts, a weekly PDF report and an AI assistant that answers questions about the data and the site rules.

**Python** for the AI (YOLOv8, ByteTrack, LLM agent, RAG), **TypeScript + React** for the website.

It brings together my last three projects: [helmet detection](https://github.com/thiziri-arour/helmet-detection) (the YOLOv8 model), [vision tracking](https://github.com/thiziri-arour/vision-tracking-project) (ByteTrack, FastAPI) and [RAG Docs](https://github.com/thiziri-arour/rag-assistant-project) (search in documents).

**Live demo: https://site-safety-assistant-n43k.onrender.com** (click "Try the demo" on the sign in page). It runs on a free server that sleeps when nobody uses it, so the first visit can take about a minute.

![overview](docs/overview.jpg)

## Why these features

I looked at what companies selling AI safety cameras offer (Intenseye, Protex AI, Voxel, viAct, Spot AI) and at what safety managers complain about. The main points:

- **Privacy comes first.** In Europe, filming workers falls under GDPR, so these products blur faces by default and delete footage after a set time.
- **An alert is useless if nobody acts on it.** Detections become incidents with an owner, a status and a history, which is also what an audit asks for.
- **Too many alerts and people stop reading them.** Alerts are limited per area and type, and false alarms are tracked so the team knows if the model can be trusted.
- **Different people need different access.** A site director reads, a safety manager handles incidents, an admin manages the site.

## Features

| | |
|---|---|
| **Detection** | No helmet, no vest, worker inside a danger zone. Each worker is tracked across frames and an incident is raised once per worker, only if the problem lasts. |
| **Incidents** | Open, acknowledged, resolved or false alarm. Assign to a team member, add notes, full timeline, bulk actions, filters, CSV export. False alarms are removed from every KPI. |
| **Live** | New incidents are pushed to the browser (server-sent events). Danger zone entries pop up on every page. Video analysis progress is live too. |
| **Alerts** | Teams / Slack webhook and email for high severity incidents, with a cooldown per area and type. Every alert sent or failed is logged. |
| **Privacy** | Faces pixelated on every snapshot and video before anything is saved (helmet colors stay visible). The original video is deleted after analysis. Images are deleted after N days. Snapshots and videos are served through links that expire. |
| **Areas and zones** | One area per camera. Draw danger zones by clicking on the camera image. |
| **Team and roles** | Viewer, safety manager, admin. Login with tokens, lockout after 5 wrong passwords, audit log of every sign in, export and settings change. |
| **AI assistant** | LLM agent with tool calling: it never guesses numbers, it calls tools on the database (counts, breakdowns, incident status) and searches the site safety rules (RAG). The website shows which tools it used. English and French. |
| **Reports** | Weekly PDF: KPIs, charts, latest incidents with snapshots, actions for next week based on the site rules. |
| **KPIs** | PPE compliance, open high severity incidents, mean time to resolve, false alarm rate, incidents by day, area and hour. |

| Incident | Live feed | Danger zone editor |
|---|---|---|
| ![incident](docs/incident.jpg) | ![live](docs/live.jpg) | ![zones](docs/zones.jpg) |

## Architecture

```mermaid
flowchart LR
    V[Camera video] --> Y[YOLOv8 PPE model<br/>+ ByteTrack]
    Y --> R[PPE rules per worker<br/>+ face pixelation]
    R --> DB[(SQL database<br/>incidents, users, audit)]
    R --> AL[Alerts<br/>Teams, Slack, email]
    DB --> API[FastAPI<br/>auth, roles, SSE]
    RULES[Safety rules<br/>PDF / Markdown] --> RAG[Embeddings + FAISS]
    API --> AG[LLM agent<br/>tool calling]
    AG -->|tools| DB
    AG -->|search| RAG
    API --> WEB[React + TypeScript<br/>website]
    API --> PDF[Weekly PDF report]
```

- `app/` Python API: `vision/` (detection, tracking, PPE rules), `agent/` (LLM tools), `security.py` (passwords, tokens, roles, signed links), `alerts.py`, `privacy.py`, `stats.py` (every number of the website, the report and the assistant comes from here, so they always agree)
- `web/` React 19, TypeScript, Vite, Tailwind, TanStack Query, Recharts
- In production nginx serves the website and forwards `/api` to the API (`docker compose up`)

## Results

### Detecting workers without PPE

My helmet model is weak on its `no_helmet` class (recall 0.075 on the test set), so instead of trusting that class, a worker counts as having no helmet when no helmet box is found on the top part of their person box (same idea for the vest on the torso). Workers too small, cut by the frame edge or with their head outside the box are not judged.

Per worker, on the 141 test images of Construction-PPE (never used in training):

| decision | precision | recall | F1 |
|---|---|---|---|
| no helmet, model's `no_helmet` class | 1.00 | 0.02 | 0.04 |
| **no helmet, my rule** | **0.96** | **0.55** | **0.70** |
| no vest, my rule | 0.84 | 0.55 | 0.67 |

Recall goes from 2% to 55% while keeping 96% precision. Most of the misses are workers the model doesn't detect as a person at all (small or partly hidden). `python eval/eval_ppe_rules.py --dataset <ppe folder>`

On video, an incident is only raised when the problem holds for 70% of the last 15 frames of a tracked worker. A helmet missed on 1 frame out of 4 never raises an alert (tested in `tests/test_rules.py`).

### On the demo data

30 videos (6.6 minutes, 3,960 frames), 146 workers tracked, 64 incidents (38 no vest, 15 danger zone, 11 no helmet), analyzed at 13 to 17 frames per second on a laptop CPU, no GPU.

### Assistant

`python eval/eval_agent.py` asks 8 questions (English and French, relative dates like "this week" or "yesterday") and checks the answer contains the number computed directly from the database. Needs `GROQ_API_KEY`.

## Run it

```bash
# API
python -m venv .venv && .venv\Scripts\activate      # source .venv/bin/activate on Linux/Mac
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
copy .env.example .env                              # add your free Groq key for the assistant
uvicorn app.api:app --reload                        # http://localhost:8000/docs

# website
cd web
npm install
npm run dev                                         # http://localhost:5173
```

With Docker: `docker compose up --build`, then http://localhost:8080.

### Demo data

```bash
python scripts/make_demo_videos.py --dataset ../helmet-detection/data/ppe
python scripts/seed_demo.py --reset
```

The demo videos are made from Construction-PPE test and validation images (never used for training) with a slow camera movement, so the tracker sees moving workers. They're spread over the last 10 days and 3 cameras. **All the incidents come from the real pipeline.** The review history (who acknowledged or resolved what, and the notes) is simulated, since no real team used it.

Demo accounts, password `safety-demo-2026` (change it with `DEMO_PASSWORD`):

| email | role |
|---|---|
| admin@demo.site | admin |
| manager@demo.site | safety manager |
| viewer@demo.site | viewer |

### Online demo

The live version runs with `DEMO_MODE=1` on Render's free plan (`render.yaml`, `deploy/render/Dockerfile`). In this mode:

- visitors sign in as a safety manager with one click and can try the whole incident workflow
- video upload, password changes and the admin account are locked; the admin gets a private random password
- the demo data in `demo/` (made with `scripts/make_demo_bundle.py`) is loaded at each start, and its dates are moved so the newest incidents are from today
- failed logins only lock out the visitor who made them, and the assistant allows 20 questions per hour
- the server is a light build without PyTorch (512 MB of memory): videos are not analyzed online and the rules search uses keywords instead of embeddings

For a real site, leave the demo out and set `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env`: the first admin is created at startup.

## API

Full interactive docs at `/docs`. Main endpoints, all under `/api`:

| | | role |
|---|---|---|
| `POST /auth/login` | email + password, returns a token | |
| `GET /incidents`, `GET /incidents/{id}` | filters, pagination, timeline | viewer |
| `PATCH /incidents/{id}`, `POST /incidents/bulk` | status, assignee, note | manager |
| `GET /incidents/export.csv` | CSV export | viewer |
| `GET /events` | live incidents and video progress (server-sent events) | viewer |
| `POST /runs` | upload a video, analyzed in the background | manager |
| `GET /stats/summary`, `/stats/trend`, `/stats/breakdown` | KPIs and charts | viewer |
| `POST /ask` | question to the assistant, returns the answer and the tool calls | viewer |
| `GET /report` | weekly PDF | viewer |
| `GET/POST/PUT/DELETE /areas` | areas and danger zones | admin to change |
| `GET/POST/PATCH /users` | team | admin to change |
| `GET/PUT /settings` | privacy, retention, alerts | admin |
| `GET /audit`, `GET /alerts` | audit log, alert history | admin, manager |

## Tests

```bash
pytest                 # 28 tests: PPE rules, tracker, face pixelation, stats, agent loop, roles,
                       # incident workflow, lockout, settings, areas, signed links, alert cooldown, demo mode
cd web && npm test     # zone editor, helpers
```

## Limits and next steps

- the model was trained on 1,416 images on CPU, a bigger model (YOLOv8s) or more data would find more small workers
- face pixelation covers the top of each person box, a face detector would be more precise
- real-time camera streams (RTSP) instead of uploaded videos, and a job queue (Redis) to analyze several cameras at once
- single sign-on (Microsoft Entra ID) for companies
- danger zones are fixed polygons, a moving zone under the crane load would need the crane position

The safety rules document in `data/rules/` is a sample written for the demo, not a legal reference.
