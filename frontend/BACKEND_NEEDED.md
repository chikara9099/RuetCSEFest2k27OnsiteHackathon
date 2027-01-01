# What the portal needs from the backend

**The routes below now exist** in `backend/app/portal`, with tests in `backend/tests/test_portal.py`. This file stays as the description of each route. The sample backend in `src/lib/mock` is still there for `npm run dev`, and can be deleted when nobody needs it.

What differs from the plan below: gap 3 is solved with a `bank` column on `steps`, gap 1 keeps the simple rule (one sign-up for each bank), and the reason of a decision about another bank's customer is hidden in the steps too.

- **Exact JSON shapes:** [src/lib/types.ts](src/lib/types.ts). Each name in the "Answers" column is a type there.
- **Real data in the sample:** `src/lib/mock/documents.json` is the city's real library. The signs in the sample cases use the names, points and sentences of `backend/app/brain/signals.py`.
- **A working example of every route:** [src/lib/mock/server.ts](src/lib/mock/server.ts).
- **A working example of `view_case`:** [src/lib/mock/view.ts](src/lib/mock/view.ts).

## What we still need, and from whom

On 1 January the pages ran against the real backend with `app.portal.seed`: sign-up, approval, cases for three banks, a correction, notices, suspension and every admin page work. They also followed a live run of `test-4` with the real Brain: every page opened, no bank saw another bank's accounts, and a correction changed the next similar decision.

| Who | Need |
|---|---|
| A | `account` on each step: see `steps[].account` below |
| A | On the server's `.env`: `VITE_MOCK=0`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` with at least 8 characters. Without the last two there is no admin, so nobody can approve a bank |
| All three | Agree on what our own admin may see of a case: see "Decision to confirm" at the end |

## How to switch to the real backend

| Command | Data |
|---|---|
| `npm run dev` | Sample data, with a banner that says so |
| `VITE_MOCK=0 npm run dev` | The real backend at `127.0.0.1:8000`. In PowerShell: `$env:VITE_MOCK='0'; npm run dev` |
| `npm run build` | The real backend |
| The deployed site | The real backend, unless the server's `.env` still has `VITE_MOCK=1` |
| `VITE_MOCK=1 npm run build` | Sample data in a build, for a demo only. Never submit this |

[SAMPLE_DATA.md](SAMPLE_DATA.md) lists every place with sample data, and what to do before we submit.

## Rules for every route

- The session is an `HttpOnly`, `SameSite=Lax` cookie. Nobody signed in: `401`. Signed in but not allowed, or the bank is not approved: `403`.
- **Check the bank's status on every request**, so a suspension works on the next click. `/api/auth/*` must still answer a waiting or suspended officer, because the page shows their status.
- A case that does not concern the bank answers `404`, the same as a case that does not exist.
- An error is `{"detail": "One plain sentence."}`. The page shows that sentence to the reader.
- Times are ISO 8601 with an offset. Amounts are whole Taka.
- A change answers `204` with no body, except sign-in and sign-up, which answer `Me`.

## Routes

### Sign in

| Route | Body | Answers | Notes |
|---|---|---|---|
| `GET /api/auth/me` | | `Me` | Polled every 2 seconds |
| `POST /api/auth/sign-in` | `email, password` | `Me` | The same `401` for a wrong email and a wrong password |
| `POST /api/auth/sign-up` | `bank, name, email, password` | `Me`, `201` | Sets the bank to `WAITING` and signs the person in. At least 10 characters in the password. See gap 1 |
| `POST /api/auth/sign-out` | | `204` | Deletes the session row |

### Bank officer and admin

| Route | Answers | Notes |
|---|---|---|
| `GET /api/runs` | `Run[]` | The run to show first comes first: the newest real run before any test run |
| `GET /api/cases?run_id=` | `CaseRow[]` | A bank gets only cases that concern it |
| `GET /api/cases/{id}` | `CaseDetail` | Built by `view_case` only |
| `GET /api/freezes?run_id=` | `Freeze[]` | A bank gets only freezes on its own accounts |
| `GET /api/documents` | `DocumentRow[]` | A bank gets its own and the City's. No `text` here, because the list would be large |
| `GET /api/documents/{id}` | `BankDocument` | |
| `GET /api/documents/{id}/pdf` | PDF | Only if `has_pdf` |
| `GET /api/files/{id}?case_id=` | PDF | The caller's bank only. `id` is the city's file id, which is unique only inside one run, so find it through the case |

### Bank officer only

| Route | Body | Notes |
|---|---|---|
| `GET /api/notices` | | `Notice[]`, without removed ones |
| `POST /api/notices` | `title, body` | At most 120 and 1,000 characters |
| `PUT /api/notices/{id}` | `title, body` | Replace: sets `removed_at` on the old row and adds a new one, so old answers can still be explained |
| `DELETE /api/notices/{id}` | | Sets `removed_at` |
| `POST /api/decisions/{id}/corrections` | `reason` | At least 10 characters. Only for a decision about the officer's own bank. One for each decision |

### Admin only

| Route | Answers | Notes |
|---|---|---|
| `GET /api/admin/overview?run_id=` | `Overview` | |
| `GET /api/admin/banks?run_id=` | `BankRow[]` | All five banks. `run_id` can be empty, because approving must work before the first run |
| `POST /api/admin/banks/{id}/approve` | `204` | Also opens a suspended bank again. Write it to `audit_log` |
| `POST /api/admin/banks/{id}/suspend` | `204` | Write it to `audit_log` |
| `GET /api/admin/activity?run_id=` | `ActivityItem[]` | From `steps`, newest first, at most 200. Include every failed step. `result` is empty if `has_caller_words` |
| `GET /api/admin/corrections` | `Correction[]` | Every correction by an officer, newest first. Not tied to a run |
| `PUT /api/admin/corrections/{id}/learning` | `204` | Body: `learning`, true or false. The correction stays on record. Written to `audit_log` |
| `GET /api/admin/costs?run_id=` | `Costs` | From `llm_calls` |

## Fields the server must work out

| Field | How |
|---|---|
| `city_now` | The formula on `Run` in `tables.py`. For an ended run, `ends_at` |
| `money` | Sum of `money_nodes.stolen_amount` by state: `victim` gives `stolen`, the others keep their name. `moved_on` is not counted |
| `urgent` | Open cases only. A sentence for each active temporary freeze that ends within 8 city minutes, and one if `free` is above zero |
| `unsure` | All `unsure_about` entries of the decisions this reader may see |
| `viewer` | `caller_bank` if the bank's customer wrote, else `path_bank`, else `admin` |
| `money_map` ids | The `money_nodes` UUIDs, not account ids: two masked accounts can look the same |
| `caller_words_hidden` | True if `has_caller_words` and the reader is not the caller's bank. Then `result` is empty |
| `corrections_used` | The correction's id **and its reason**, because the page shows the sentence |
| `can_correct` | The reader is an officer of the decision's bank, and there is no correction yet |
| `links[].can_open` | False if the other case does not concern this bank. Then `city_case_id` is null |

**`steps[].account` is still missing (A).** The Engine's titles often say only "Decided to hold the money", so an officer can't see which account a step is about. Add `account: str | None` to `StepRow` in `shapes.py`, and `account=step.account_id` in `_step`. `mask` already hides other banks' accounts, and the page shows it as soon as it arrives.

**`decisions[].subject`** is an account, a freeze (`FZ-`) or a message. The page gives each its own title. A decision about a message belongs to the caller's bank.

**`summary` is empty** when no money was traced, such as for a question or a release request. Send it as it is: the page writes a sentence from the status and the outcome.

**Masking.** Another bank's account becomes `••17`. Do this in free text too: step titles, reasons, results and evidence lists also contain account ids.

## Gaps in the tables and contracts

These need a decision by the person named.

1. **Officers are not approved one by one (A, C).** Only the bank has a status. A second person who signs up for an approved bank would get in at once. For today the sample refuses a sign-up for a bank that already has an account (`409`). The full solution is a status on `users`.
2. **Solved: what every bank on the path may read.** The Engine's `summary` names no person and no account, and `view_case` hides the closing report from other banks.
3. **No failure time for a bank (A).** The Banks page counts failed steps through `account_id`. A failure without an account belongs to no bank. A `bank` column on `steps` would fix this.

## Decision to confirm

PLAN.md does not say what our own admin may see of a case. The pages assume: every step, decision and account, but not the caller's name, words or files. Running the service does not need them.
