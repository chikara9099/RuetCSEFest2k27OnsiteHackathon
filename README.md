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

### First VPS deployment and CI/CD

1. Point your domain at the VPS and allow inbound ports 80 and 443. Install Docker Engine with the Compose plugin and Git. Clone this repository on the VPS as the SSH deployment user. That user must be able to run `docker compose` without `sudo`.
2. On the VPS, copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`, `CITY_URL`, `CITY_KEY`, `OPENAI_API_KEY`, `BRAIN=real`, and `SITE_ADDRESS`. For a domain, use `SITE_ADDRESS=example.org, http://` (replace `example.org`). Keep `.env` on the VPS; it is ignored by Git. If the Evaluator details have not arrived, use the Test Runner values until they do.
3. On the VPS, run `./infra/deploy.sh`. Check `https://example.org/health` and the portal at `https://example.org/`. The health response should show the deployed commit and `"brain":"real"` before submission.
4. Create a dedicated SSH key for GitHub Actions. Add its public key to the deployment user's `~/.ssh/authorized_keys`. Add the private key to the GitHub repository secret `VPS_SSH_KEY`. Record the VPS SSH host key in another secret, `VPS_KNOWN_HOSTS`, after verifying its fingerprint on the VPS; do not accept an unverified key from the network.
5. Add repository secrets `VPS_HOST` and `VPS_USER`, and repository variable `VPS_PATH` (the absolute path to the cloned repository on the VPS). GitHub Actions runs backend checks, frontend checks, and Docker builds on pull requests and pushes. After a successful check on `main`, it connects by SSH and deploys that exact commit. The workflow can also be started manually from GitHub Actions.

On a VPS where Nginx already owns 80 and 443, keep Nginx and the existing TLS certificate. Set `SITE_ADDRESS=http://`, `WEB_HTTP_BIND=127.0.0.1:3110:80`, and `WEB_HTTPS_BIND=127.0.0.1:3111:443` in `.env`, then proxy only the chosen domain to `http://127.0.0.1:3110`. The deploy script checks the published web port automatically. Choose unused loopback ports before starting the stack.

The VPS needs access to GitHub to fetch the repository and to package registries to build the images. For a private repository, give the VPS a read-only GitHub deploy key and set the VPS clone's `origin` to `git@github.com:chikara9099/RuetCSEFest2k27OnsiteHackathon.git`. Keep the VPS SSH key used by GitHub Actions separate from the GitHub deploy key used by the VPS. See [GitHub Actions secrets](https://docs.github.com/en/actions/concepts/security/secrets) for where to set the four secrets.

Before we submit, `/health` must show `"brain": "real"`. The fake Brain freezes money without judging.

**Never run `docker compose down -v` on the server.** It deletes all records.
