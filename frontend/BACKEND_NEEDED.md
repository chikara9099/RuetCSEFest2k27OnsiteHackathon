# What the portal needs from the backend

**The routes below now exist** in `backend/app/portal`, with tests in `backend/tests/test_portal.py`. This file stays as the description of each route. The sample backend in `src/lib/mock` is still there for `npm run dev`, and can be deleted when nobody needs it.

What differs from the plan below: gap 3 is solved with a `bank` column on `steps`, gap 1 keeps the simple rule (one sign-up for each bank), and the reason of a decision about another bank's customer is hidden in the steps too.

- **Exact JSON shapes:** [src/lib/types.ts](src/lib/types.ts). Each name in the "Answers" column is a type there.
- **Real data in the sample:** `src/lib/mock/documents.json` is the city's real library. The signs in the sample cases use the names, points and sentences of `backend/app/brain/signals.py`.
- **A working example of every route:** [src/lib/mock/server.ts](src/lib/mock/server.ts).
- **A working example of `view_case`:** [src/lib/mock/view.ts](src/lib/mock/view.ts).

## What we need from whom

### A, rayhannn2003 (Engine)

The Engine is on `main` since 12:24. Once it plays a run, check each of these in the database:

| Need | Used for |
|---|---|
| `runs`: `status`, `starts_at`, `ends_at`, `clock_city_at`, `clock_real_at`, `connected_banks`, and `is_test` set on test runs | City clock, run picker, time left on a freeze |
| `cases` and `messages` filled, with `outcome`, `message_to_caller`, `report_to_bank` and `reply` | Case list and case page |
| `freezes` with the current `status`, and `lapses_at` on every temporary one | Freezes page, and the "urgent" label |
| Every request, result and failure through `record_step`, with `account_id` and `failed` | Timeline, activity page, failures for each bank |
| `has_caller_words=True` on every step whose `result` quotes the caller | Without it, another bank could read the caller's words |
| `files.content` saved | Opening a caller's PDF |
| Answers to gaps 1 and 3 below, because they change `tables.py` | Approving officers, failures for each bank |

### B, chikara9099 (Brain)

| Need | Used for |
|---|---|
| `decisions` with `reason`, `score`, `signals`, `documents`, `evidence`, `confidence` and `unsure_about` | "Why we decided this", and the "unsure" label |
| `money_nodes` and `money_edges`, updated as the money moves | Money map, and the held, free and lost amounts |
| `case_links` | Linked cases (2 marks) |
| `llm_calls` with `case_id`, `job`, `model`, `cost_usd`, and `error` on a failed call | LLM cost page |
| A case `summary` of two sentences, without the caller's name or words (gap 2) | Every bank on the path reads it |
| Use of `corrections` in later decisions, with their ids in `corrections_used` | Officer corrections (2 marks) |

### C, bayazid33 (Portal)

- All routes below, sign-in and sessions, and `view_case`.
- **A way to create the first admin.** Nobody can sign up as one, so it needs a command, such as `python -m app.portal.create_admin`.
- `answer_question` with live notices.
- Done: the 97 documents load with `python -m app.answers.load_library`. `documents.text` is Markdown, except for PDFs. `documents.summary` is still empty, and the page works without it.

### All three

Agree on what our own admin may see of a case: see "Decision to confirm" at the end.

## How to switch to the real backend

| Command | Data |
|---|---|
| `npm run dev` | Sample data, with a banner that says so |
| `VITE_MOCK=0 npm run dev` | The real backend at `127.0.0.1:8000`. In PowerShell: `$env:VITE_MOCK='0'; npm run dev` |
| `npm run build` | The real backend. Until the routes exist, the page says that it is not connected yet |
| The deployed site | **Sample data for now**, because `compose.yml` builds it with `VITE_MOCK=1` |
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

**Masking.** Another bank's account becomes `••17`. Do this in free text too: step titles, reasons, results and evidence lists also contain account ids.

## Gaps in the tables and contracts

These need a decision by the person named.

1. **Officers are not approved one by one (A, C).** Only the bank has a status. A second person who signs up for an approved bank would get in at once. For today the sample refuses a sign-up for a bank that already has an account (`409`). The full solution is a status on `users`.
2. **`summary` must be safe for every bank on the path (B).** It is one text for all readers, so it must not contain the caller's name or words. The same is true for `title` and `reason` of a step: only `result` is hidden by `has_caller_words`.
3. **No failure time for a bank (A).** The Banks page counts failed steps through `account_id`. A failure without an account belongs to no bank. A `bank` column on `steps` would fix this.

## Decision to confirm

PLAN.md does not say what our own admin may see of a case. The pages assume: every step, decision and account, but not the caller's name, words or files. Running the service does not need them.
