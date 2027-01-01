# Where the sample data is

Use this list to change the sample data, and to remove it before we submit. **Judges must see real data only.**

## 1. Which data the portal shows

One setting decides: `VITE_MOCK`. `1` is sample data, `0` is the real backend. It is built into the page, so a change needs a new build.

| Where | Setting | Now |
|---|---|---|
| The deployed site | `VITE_MOCK` in the server's `.env` | **Check it.** If it is not set, `compose.yml` uses `0` |
| `compose.yml`, service `web` | The default, `${VITE_MOCK:-0}` | 0, real data |
| `.env.example` | `VITE_MOCK=0` | 0, real data |
| `npm run dev` | The environment of your terminal | Sample data, unless it is `0` |
| `npm run build` by hand | The environment of your terminal | Real backend, unless it is `1` |

## 2. Sample data in the frontend

Everything is in `frontend/src/lib/mock/`. No page contains sample cases.

| To change | File | Look for |
|---|---|---|
| Runs, and the time on the city clock | `records.ts` | `RUNS`, `CLOCK_START` |
| Cases: messages, steps, decisions, freezes, money map, links, LLM costs | `records.ts` | `CASES` |
| Sentences and points of the signs | `records.ts` | `SIGNS`. Keep them the same as `backend/app/brain/signals.py` |
| Models and jobs in the cost page | `records.ts` | `read`, `judge` |
| Bank documents | `documents.json` | The city's **real** library, 97 documents. Don't edit it by hand |
| Sign-in accounts and their password | `server.ts` | `FIRST_STATE.users`, `PASSWORD` |
| Which banks are approved, waiting or suspended | `server.ts` | `FIRST_STATE.banks` |
| Notices | `server.ts` | `FIRST_STATE.notices` |
| An officer's correction from an earlier run | `server.ts` | `OLD_CORRECTION` |
| What each bank may see | `view.ts` | Rules, not data. `view_case.py` must do the same |

### The sample cases

| Case | Run | What it shows |
|---|---|---|
| `case-1`, K-1 | R-2 | Open and urgent: money split over two banks, a temporary freeze that ends soon, linked to K-2 |
| `case-2`, K-2 | R-2 | Partly recovered, a caller's file, a message in Bangla |
| `case-3`, K-3 | R-2 | Open, urgent and unsure: a close call that used an officer's correction |
| `case-4`, K-4 | R-2 | Rejected: a quarrel with a shop |
| `case-5`, K-5 | R-2 | Frozen money released |
| `case-6`, no number | R-2 | A question answered from a notice |
| `case-7`, K-1 | R-1, a test run | Fully recovered |

Changes made in the pages, such as a new notice, are saved in that browser only, under `golden-hour-sample` in its local storage. Delete that entry to start again.

## 3. Pages that know about sample mode

They use `usesSampleData` from `src/lib/api.ts`:

| File | What it does in sample mode |
|---|---|
| `src/components/Shell.tsx` | Shows the "Sample data" banner |
| `src/pages/SignIn.tsx` | Shows the sample accounts and password |
| `src/pages/Documents.tsx` | Hides the link to the original PDF |
| `src/components/case/CallerPanel.tsx` | Shows a file's name without a link |

## 4. Sample rows in the backend

`backend/app/portal/seed.py` adds rows to the real tables, for building the portal's routes. Run it **on a laptop only**.

It adds run `R-0` (`city_url` is `seed`, and it is marked as a test), case `K-SAMPLE` and everything in it. It also adds the five banks to `banks`. Those five are real, so keep them.

## Before we submit

- [x] The routes in [BACKEND_NEEDED.md](BACKEND_NEEDED.md) work
- [ ] `VITE_MOCK=0` in the server's `.env`. The defaults in `compose.yml` and `.env.example` are already `0`
- [ ] The site is built and deployed again, and the "Sample data" banner is gone
- [ ] The server's database has no run with `city_url = 'seed'`
- [ ] `src/lib/mock/` is deleted, together with `usesSampleData` and the four uses in part 3
