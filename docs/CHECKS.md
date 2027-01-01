# How to check it

The front-end address and the logins are in our submission form. How it all works: [README.md](README.md).

## A five-minute tour

| Sign in as | Open | Look for |
|---|---|---|
| Admin | **Overview** | Money stolen and held, urgent and unsure cases, failures, AI cost |
| Admin | **Banks** | Approve or suspend a bank. Its portal opens or closes within seconds, and the cases carry on |
| Admin | **Activity** | Everything across all banks, failures first |
| Admin | **Learning** | What officers corrected, and a button to stop learning from one correction |
| Admin | **LLM cost** | The total, and the cost of each job, model and case |
| Bank officer | **Cases**, then any case | What happened, what we held, why, what we were unsure about, and every step with its time and result |
| Bank officer | **Freezes** | How long each temporary freeze still lasts |
| Bank officer | **Notices** | Add, replace or remove a notice |

**To see that banks are kept apart:** find a case that touched both BCB and Neon, and open it with both logins. Only the caller's bank can read the message. Each bank sees the other's accounts as their last two digits.

**To see a notice at work:** as BCB, add "On Thursday our branches close at 2 PM." The next BCB customer who asks about Thursday's opening hours gets an answer from it. A notice can never allow a freeze.

## Optional tasks

### Linked cases

When money from two victims reached the same account, both cases say so.

**Check:** open either case. Under the amounts it says "Linked to K-… through account …". A bank can open the other case only if it concerns that bank too.

### Money map

**Check:** open any theft case and look at **Where the money went**. Each box is one account with its bank. Green is held, amber is not held yet, and red is cash. **What was frozen** lists the freezes below it.

### Officer corrections

**Check:**

1. Sign in as a bank officer and open a case with a decision about an account at that bank.
2. Choose **Mark as wrong**, write why, and save.
3. Play a similar problem, with the same decision about an account at the same bank and with similar signs.
4. That decision shows "Used officer correction" with your reason.
5. Sign in as the admin and open **Learning**. Choose **Stop learning from it**, and the next decisions no longer use it.

All corrections together move a later score by one point at most, so bad corrections can't switch off the protection. For a close call, the AI judge also reads a short lesson from them, and it can move a score by two points at most.

### Private logs

Our logs hold ids, not what callers write. If a phone number gets in anyway, it is masked before it is written, also in Bangla digits.

**Check:** on the server, this should print nothing:

```bash
docker compose logs --no-color api worker | grep -E '(^|[^0-9A-Za-z-])(\+?88)?01[0-9X]{3}[- ]?[0-9]{6}'
```

The code is in [`logs.py`](../backend/app/logs.py), and its tests are in [`test_logs.py`](../backend/tests/test_logs.py).

## Stop and restart

```bash
docker compose stop api worker     # stop
docker compose up -d api worker    # start again
```

Every record stays in the database. After a start, the service reads the events it missed and continues every open case.

**To see it recover:** run `docker compose restart worker` during a run, then watch the open cases go on. No freeze is asked for twice.

**Never run `docker compose down -v`.** It deletes all records.

## Run the tests

```bash
cd backend && uv run pytest -q
cd frontend && npm run lint && npm run build
```

The tests for the Engine and the portal need the database. Start it with `docker compose up -d db`, or they are skipped.
