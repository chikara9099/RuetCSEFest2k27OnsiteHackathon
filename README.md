# Golden Hour

A service that reads bank customers' messages, follows stolen money across Byte City's banks, asks the right bank to hold it, and shows an officer why.

Read [PLAN.md](PLAN.md) for the design and [PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md) for the task.

## Who owns what

| Person | Part | Folders |
|---|---|---|
| **A** rayhannn2003 | Engine | `backend/app/`: `city`, `engine`, `rules`, `db`. Also `evals/play.py` |
| **B** chikara9099 | Brain | `backend/app/brain`. Also `evals/messages` |
| **C** bayazid33 | Portal | `backend/app/`: `portal`, `answers`. Also `frontend`, `infra`, `knowledge` |
| All three | Shared types | `backend/app/contracts`: change only if all agree |

Open your folder's `__init__.py` first: it lists what to build. Search for `TODO(A)`, `TODO(B)` or `TODO(C)` to find your starting points.

## Start

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
cp .env.example .env              # then set CITY_KEY and POSTGRES_PASSWORD
docker compose up -d --build      # database, api and worker
curl http://127.0.0.1:8000/health
```

Portal with live reload:

```bash
cd frontend && npm install && npm run dev    # http://localhost:5173
```

Sample rows for building the portal: `docker compose exec api python -m app.portal.seed`

In the Test Runner, register `http://host.docker.internal:8000/events`.

## Before every merge

```bash
cd backend && uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run lint && npm run build
```

## Server

| To | Run |
|---|---|
| Deploy the newest `main` | `./infra/deploy.sh` |
| Stop | `docker compose stop api worker` |
| Restart | `docker compose up -d api worker` |
| Rehearse with a private Test Runner | `docker compose --profile web --profile rehearsal up -d`, with `CITY_URL=http://test-runner:12027` and event URL `http://api:8000/events` |

Before we submit, `/health` must show `"brain": "real"`. The fake Brain freezes money without judging.

**Never run `docker compose down -v` on the server.** It deletes all records.
