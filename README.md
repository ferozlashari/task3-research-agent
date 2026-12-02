# Task 3: Tool-Using Research Agent

Full-stack app: **Next.js** frontend + **FastAPI** backend + **LangChain** chat models.

An AI agent that decides by itself which tool to call, and shows its reasoning live:
`Thought → Action → Observation → … → Final Answer`

## Tools
| Tool | What it does |
|------|--------------|
| `web_search` | Real-time DuckDuckGo search (no API key needed) |
| `calculator` | Safe math evaluator (no `eval`, only numbers and math functions) |
| `read_file` | Reads text/CSV/MD/JSON files, only from `backend/workspace/` (path tricks are blocked) |

## How it works
`backend/agent.py` holds the agent loop. The model replies in a fixed Thought/Action/Action Input format, the code runs the tool, feeds back an `Observation`, and repeats (max 6 steps) until the model gives a `Final Answer`. Each step is streamed to the browser as it happens (Server-Sent Events).

## Console version (the task's expected deliverable)
```bash
cd backend
python agent.py "Read sales.csv and tell me which month had the highest revenue"
```

## API
- `POST /api/agent/stream` `{ question, provider }` → events: `thought`, `action`, `observation`, `final`, `error`
- `GET /api/tools`, `GET /api/files`, `POST /api/files`

## Run it (two terminals)

Needs Python 3.10–3.12 and Node.js 18+.

**1. Backend (FastAPI, port 8000)**
```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows   (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           # Mac/Linux: cp .env.example .env  -> then add your API key
uvicorn main:app --reload --port 8000
```

**2. Frontend (Next.js, port 3000)**
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:3000. Interactive API docs: http://localhost:8000/docs

If the page says it cannot reach the backend, check that terminal 1 is running and shows no errors.
