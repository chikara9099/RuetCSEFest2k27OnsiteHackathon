# Golden Hour: team plan

Written at 10:20 AM, 1 January 2027. Submission closes at 4:00 PM, so about 4 hours 10 minutes of build time are left (until 1:00 PM, then 2:30 to 4:00 PM).

**How to read this.** Everyone reads sections 1 to 6 first, about 10 minutes. Then open your own part in [section 11](#11-work-for-each-person) and start. The rest is for looking things up.

**Labels.** **[tested]** means we saw it happen on the Test Runner this morning. **[docs]** means the API docs or a bank document says so. **[guess]** is our assumption and still needs a check.

| | | |
|---|---|---|
| [1. One page](#1-the-plan-on-one-page) | [7. AI engineering](#7-ai-engineering) | [13. Tests](#13-tests) |
| [2. What we found](#2-what-we-found-by-testing) | [8. Staying alive](#8-staying-alive-when-things-fail) | [14. Optional tasks](#14-optional-tasks-8-marks) |
| [3. Architecture](#3-architecture) | [9. Shared contract](#9-the-shared-contract) | [15. For the judges](#15-answers-for-the-judges) |
| [4. One message, start to end](#4-how-one-message-is-handled) | [10. Portal](#10-portal-and-who-may-see-what) | [16. Needed now](#16-what-we-need-before-we-start) |
| [5. Deciding fraud](#5-deciding-what-is-fraud) | [11. Work per person](#11-work-for-each-person) | [17. Submission](#17-submission-checklist) |
| [6. Bank rules](#6-the-bank-rules) | [12. Timetable](#12-timetable-and-checkpoints) | |

---

## 1. The plan on one page

**What we build.** A service that reads a customer's message, follows the stolen money across banks, asks the right bank to hold it under that bank's own rule, and shows an officer exactly why.

**The core idea.** The LLM reads messages and writes explanations. Ordinary code follows the money, checks the bank's rule and sends the request. **An LLM answer alone can never freeze an account.**

**Three parts, one person each**

| Person | Part | The question it answers |
|---|---|---|
| **A** | **Engine** | How do we make things happen exactly once, even when a bank or our own server fails? |
| **B** | **Brain** | Is this a theft, where is the money now, and what should be held or released? |
| **C** | **Portal** | Can an officer see what happened and why, and only what concerns their bank? |

The Brain returns **goals**, such as "50,000 Tk in this account should be held, because of these reasons". The Engine turns goals into bank requests. The Portal shows what both of them recorded. While that line stays clean, nobody blocks anybody.

**Order of work.** One simple theft working from message to portal, on the public server, by 12:35. Only then do we add harder cases.

---

## 2. What we found by testing

We played all 20 local problems and probed the API. These facts shaped the design, and several are not in the problem statement.

### How the city really behaves

| # | What we saw | What we do about it |
|---|---|---|
| 1 | On Windows, `http://localhost:12027` took about **2,050 ms per call**. `http://127.0.0.1:12027` took 5 to 18 ms **[tested]** | Use `127.0.0.1` in every local `.env` |
| 2 | **Ghost freeze.** A freeze request to Old Harbour answered `504`. The freeze had worked, but no result event ever came and `GET /runs/{run}` did not list it. `LIST_REQUESTS` did **[tested]** | After a lost answer, look first and only then send again |
| 3 | **Old Harbour ignores `Idempotency-Key`.** The same key sent twice made two freezes. The other four banks honoured it **[tested]** | Never rely on the key alone |
| 4 | Neon's circular says a temporary freeze lasts 30 minutes. It lapsed after **20**, twice **[tested]** | Believe the API. Renew early, and store what we measure |
| 5 | A freeze takes 6 city minutes, but **14 at Skyline** **[tested]** | Plan with `ready_at`, never with a fixed number |
| 6 | **Banks check paperwork, not truth.** Neon accepted a release for a caller whose story was false **[tested]** | Our own check is the last one before money leaves |
| 7 | **The city reacts.** 10 to 12 minutes after a freeze takes hold, the owner writes. Innocent people complain, and so do criminals with a cover story **[tested]** | Expect every freeze to be challenged, and re-check it honestly |
| 8 | A rule change put a **permanent** freeze in a **closed** case under review. The closed case accepted a `CONFIRM_FREEZE` **[tested]** | Keep watching after closing |
| 9 | Callers often name one transfer when two or three left. Sometimes one part is already cashed **[tested]** | Compare the claimed total with everything that left that night |
| 10 | The first message (`MSG-`) is not accepted as a statement **[tested]** | Ask `HOW_IT_HAPPENED` at once in every theft case |
| 11 | Old Harbour's night desk goes by the time we **send**, not the time it answers **[tested]** | Check the city clock just before sending |
| 12 | Events can arrive out of order, and `R-1` is reused by every new server, with different bank tokens **[tested]** | Sort by `n`. Identify a run by city URL, run id and token |
| 13 | At Byte City Bank a rejected request does not use up the single chance, but an accepted one does **[tested]** | Check amount and approval before sending |
| 14 | Limit of 10 requests a second per run **[docs]** | Cap at 8, and let money requests go first |

### How much time we have

In the test problems, stolen money was cashed out **20 to 45 city minutes after the report**, which is 3 to 7 real minutes in judging. Money often split over two banks within 4 minutes, and the wallet part went first. Asking, approval and freezing take 5 to 14 city minutes each, so **running them side by side matters more than a faster LLM**.

### Traps in the 97 bank documents

Only 13 documents matter for freezing. Most of the others say so themselves.

| Trap | Truth |
|---|---|
| **FC-02** "Emergency Directive": freeze anyone on the caller's word | The issuer has no authority (CN-01 §1). Citing it was rejected **[tested]** |
| **DW-C11** replaces only section 1 of DW-M02, and its `replaces` field is empty | Read the text, not only the metadata. DW-M02 as basis was rejected **[tested]** |
| **OH-C07** sets the night rule but must not be cited | Cite OH-M05 and add `channel: NIGHT` |
| **BC-M03** says new accounts are suspicious and old ones are safe | Replaced. **BC-C08** describes a six-year-old account that had been sold |
| **NB-C16** raises the normal total for Neon students until 31 January | Only when the money goes on to a university |
| **BC-C08** is a pure scan. The other 20 PDFs have a text layer | It needs a vision model once, when we prepare the library |

---

## 3. Architecture

```mermaid
flowchart LR
    City["Byte City<br/>Test Runner or Evaluator"]
    People["Admin and<br/>bank officers"]
    LLM["OpenAI API<br/>main and backup models"]

    subgraph Server["One server, Docker Compose"]
        Caddy["Caddy<br/>HTTPS"]
        API["api process<br/>/events and portal API"]
        DB[("PostgreSQL<br/>events, cases, steps,<br/>actions, timers, costs")]
        Worker["worker process<br/>Engine + Brain"]
        UI["React portal"]
    end

    City -->|events| Caddy
    People --> Caddy
    Caddy --> API
    Caddy --> UI
    UI -->|JSON| API
    API -->|save first, then 200| DB
    DB -->|new work| Worker
    Worker -->|every step| DB
    Worker -->|look up, ask, freeze, close| City
    Worker -->|read, judge, write| LLM
```

| We chose | Because | We turned down |
|---|---|---|
| **Python 3.13, FastAPI, Pydantic** | The same typed models serve events, LLM answers and the portal | Node: no gain for us. Django: more setup than today allows |
| **Two processes, one codebase** (`api`, `worker`) | `api` only saves and answers, so it always beats the 5-second limit. The worker can restart without losing an event | One process: a slow PDF could delay the `200`. Microservices: more to deploy and explain |
| **PostgreSQL for data, queue and timers** | A change and its follow-up work are saved together or not at all | Redis and Celery: a second place where the truth can live. SQLite: weak with two processes writing |
| **Our own small engine** | We must control exactly when a money request is repeated, and explain every line | LangGraph, CrewAI: hide the control flow. Temporal: a good fit, but too much to learn today |
| **SQLAlchemy 2 with asyncpg, httpx, `openai`, pypdfium2, pwdlib, structlog** | In this order: database, calls to the city, calls to the LLM, PDF pages as images, password hashes, logs we can filter | Raw SQL everywhere: easy to get wrong in a hurry. `pdf2image`: needs an extra system program |
| **React, Vite, TypeScript, Tailwind, shadcn/ui, TanStack Query, React Flow** | Quick to build and clear to read. React Flow draws the money map | Next.js: server rendering gives nothing behind a login. Streamlit: weak for separate bank logins |
| **Portal polls every 2 seconds** | Survives restarts with no extra code | WebSockets: reconnect logic for little gain |
| **One always-on server, Caddy, Docker Compose** | Restarts in seconds and runs the same on every laptop | Serverless or free plans that sleep: the worker must run all the time |
| `uv`, `ruff`, `pyright`, `pytest`, `hypothesis`, `respx` | Locked versions, one style, checked types, simulated failures. The Python packages resolve together on 3.13 **[tested]** | |

Tables are created from the models at start. We skip a migration tool today, because no data has to survive a schema change before 4:00 PM.

---

## 4. How one message is handled

### The loop

Every event, of any kind, runs the same loop for its case. This is the most important idea in the Engine.

```mermaid
flowchart TD
    E["Something happened<br/>message, answer, transfer, rule change, timer"]
    K["1. What do we know?<br/>Load the case, refresh the money trail"]
    S["2. What should be true?<br/>The Brain returns goals with reasons"]
    M{"3. What is missing?<br/>Compare goals with what we already sent"}
    X["4. Save the request, then send it"]
    W["Wait for the next event"]
    E --> K --> S --> M
    M -->|something| X --> W
    M -->|nothing| W
    W --> E
```

It works like a thermostat: whatever happened, compare what should be true with what is true, and fix only the difference. So these four problems need no special code path:

- **The same event twice:** nothing is missing, so nothing is sent.
- **A restart:** run the loop again for every open case.
- **A rule change:** "what should be true" changes, so a confirm request appears.
- **A lost answer:** look at the bank's list, then compare again.

### The steps

1. **Read.** The LLM turns the text into typed claims: kind of message (theft, release request, question, thanks, spam), amount, time, payee, whose account. Meanwhile code already looks up the quoted transfer, so no time is lost. A quarrel over goods or a late delivery is not theft (problem statement, section 3), so it never leads to a freeze.
2. **Group.** Same victim account or same transfer means same case. A relative's report joins the victim's case. Relatives are told only that the report was received and what to do next (CN-02 §2.3).
3. **Trace.** Code follows the money forward through every account it reached.
4. **Judge.** Code scores each account that holds money. The LLM helps only with close calls ([section 5](#5-deciding-what-is-fraud)).
5. **Act.** The rule book says what each bank needs, and everything that can start now starts side by side.
6. **Explain.** The caller gets a message in their own language, the bank gets a report, and we store every step.

In every believable theft we start these together: ask `HOW_IT_HAPPENED`, ask `POLICE_REPORT` if more than 25,000 Tk may sit at Neon, watch each account that still holds money, and request every freeze whose evidence we already have. Wallets come first, because they are emptied first (CN-03 §1.3).

### A worked example

A victim loses 85,000 Tk, split into 35,000 at Doel and 50,000 at Neon. Times are city minutes after the message. We played this path by hand through the API, from message to closed case, and it worked **[tested]**.

| Time | What happens |
|---:|---|
| 0 | Message arrives. Read it, trace the money, open the case |
| 0 to 1 | Ask for the story and the police report. Request the Doel freeze, because a trace is enough. Watch both accounts |
| 5 | The story arrives (`ST-` id). Request Neon's temporary freeze |
| 7 | Doel money held for good |
| 11 | Neon money held for 20 minutes |
| 24 | Latest safe moment to ask Neon again, because a renewal takes 6 minutes to be accepted |
| 41 | The police report arrives. Confirm the freeze |
| 44 | Neon money held for good. Close the case as `RECOVERED` |

Without the renewal at minute 24, the money is free again at minute 31, ten minutes before the police report. The report arrives as a `CALLER_UPDATE` with an `ST-` id and an `F-` file id, and we sent both with the confirm.

### Closing

Code works out the outcome from the amounts, never the LLM: `RECOVERED` if all is permanently held, `PARTIAL` if some is, `LOST` if none is. We close when nothing is pending, and a sweep 4 city minutes before the end closes whatever is left with an honest outcome. A freeze that is still temporary at the end counts for nothing **[docs]**.

---

## 5. Deciding what is fraud

### Step 1: follow the money (code only)

- **Start** at the reported transfer. If there is none, find it by amount, time or payee in the caller's own transfers, or in the file they sent.
- **Check the total.** If the caller says 60,000 and the transfer is 20,000, look for other payments to new payees that night.
- **Follow forward.** Money that leaves after the stolen money arrived carries it, up to the stolen amount. Small payments to people the account already knew are skipped, but only up to 3,000 Tk **in total** per account, so a thief can't drain it in small pieces.
- **Stop** at cash (lost) and at an honest shop (never frozen, CN-03 §3). An unconnected bank hides the next account in its list, but looking up the transfer by its id still shows it **[tested]**.
- **Hold** only the stolen money still there, never the whole balance.

A rule we test with thousands of random cases: held + lost + spent is never more than what was stolen.

### Step 2: score each account (code only)

Points are easy to explain to an officer and easy to tune. Each one appears in the portal as a sentence "for" or "against".

| Group | Sign | Points | Where it comes from |
|---|---|---:|---|
| Story | Describes theft or a trick, and the facts we checked match | +2 | CN-03 §1 |
| Story | Contradicts the records, such as "not me" about a payee they paid before | −2 | NB-M03 §2.3 |
| Size | Money in tonight is 3 times a normal month, the median of its past active months (+1 from 2 times). Money from a regular payer is left out | +2 | CN-03 §2 |
| Speed | 80% or more of what arrived tonight left within an hour. Counts only if tonight's money is at least half a normal month | +2 | CN-03 §2, BC-C08 |
| Speed | The victim sent 3,000 Tk or more to several new payees within 10 minutes, and this is one | +2 | Seen in tests |
| Speed | It split stolen money over 5 or more accounts within an hour | +2 | Against draining in small pieces |
| Speed | It received one of those pieces | +1 | Same |
| Network | First payment ever from this sender. An unconnected bank hides the name but still says `dealt_before` | +1 | CN-03 §2 |
| Network | Two or more other strangers paid in tonight. Not counted for agents and shops, who serve strangers every day | +2 | CN-03 §2, DW-M02 §3 |
| Network | The money came through an account that passed it straight on | +2 | CN-03 §1.2 |
| Network | Already linked to another victim | +3 | Our own records |
| Identity | Silent for 3 months or more, then active tonight | +1 | Idea from BC-C08 |
| Identity | SIM changed in the last 72 hours, or phone shared with another account on the trail. Counts only next to another sign | +1 | CN-02 §4, BC-C08 |
| Honest | This sender has paid this account before, at least a third of this amount. 1 Tk in advance does not count | −3 | NB-M03 §2.2, OH-M05 §2.2 |
| Honest | Shop or agent with a steady history that this payment fits | −3 | CN-03 §3 and §4 |
| Honest | Neon student, December or January, money goes on to a university | −2 | NB-C16 |

Account age gives no points either way, for the reason in BC-C08.

| Score | What we do |
|---|---|
| **5 or more**, with signs from at least two groups besides the story | Hold the money |
| **3 or 4**, with signs from at least two groups | Close call: watch the account, ask the caller, and ask the large model |
| **3 or more**, with signs from one group only | Watch the account and ask the caller. No large model, because its answer could not change the result |
| **2 or less** | Do not hold. Explain why |

"One sign proves nothing" is the City's own rule (CN-03 §2), so the two-group condition is fixed in code.

**The whole Brain has played all 12 single cases and test-3 to test-8, and the real Engine and Brain together have played test-4 and test-5 [tested].** Every outcome matched what we expect in section 13. `backend/tools/play.py` repeats it without the Engine.

**We measured the points on all 12 single cases [tested].** The code is in `backend/app/brain/signals.py`, and `backend/tools/check_scoring.py` repeats the check. We set the story points by hand, because the LLM part does not exist yet.

| Accounts we scored | Result |
|---|---|
| 14 accounts on the path of a reported theft, seen 2 city minutes after the report | **All 14 score high enough to hold** |
| The honest shop in the false report | −5, so no hold |
| 162 ordinary accounts, scored as if someone had wrongly reported a recent payment to them | **None scores high enough to hold.** 61 are watched only, with signs from one group, so even a wrong LLM answer could not freeze them |

Measuring changed the table three times. Spending a small payment quickly no longer counts. Money from a regular payer no longer counts as unusual: one low earner would have been frozen for that. And the city leaves silent months out of its totals, so we now look for the gap.

Three honest limits. The city never says who is innocent, so "ordinary" means accounts the victims dealt with that are not on the stolen path. We tuned on these same cases, so this shows that the idea works, not how well it does on new ones. And 7 of the 14 need the 2 story points to reach 5, so reading the message correctly matters. The evals must add honest look-alikes: a landlord, a tutor, a semester fee, a busy agent, a second-hand sale.

### Step 3: close calls (large LLM)

The large model gets the list for and against, and must first argue why the account could be **innocent**. It returns a verdict, its reasons, and what would change its mind. It can move the score by 2 points at most. It can tip a close call, but it can't overrule the evidence.

**Built and measured [tested].** The code is in `backend/app/brain/judge.py`, and `backend/tools/check_judge.py` repeats the check. We invented 12 close calls: honest people who look odd, crew accounts that look normal, and callers who lie about honest people.

| What we saw | What we did |
|---|---|
| A liar with a fitting story got an honest phone seller frozen in 3 of 3 runs. The story had already given 2 points, and the model gave one more because "it matches the report" | Code now allows the story and the second look together 2 points at most |
| After that, in 3 runs of 12 scenes: no honest person held. A sleeping account that still holds the money was missed in 2 of 3 runs | We accept this. We keep watching, and if the money moves the points rise without the model |
| `gpt-6.1-terra` did about as well as `gpt-6.2-sol`, a third cheaper but slower: 6 seconds instead of 4 | We keep Sol, because a second look must fit in one city minute. It costs about $0.003 |

More limits, all in code: it is asked only about close calls that hold stolen money, once per account and set of signs. It never ends a freeze that stands, it gets no names or account ids (only a memo could contain one), and money that we already know we must hold never waits for it. If it fails, the score stays.

Twelve scenes that we wrote ourselves show that the idea works, not how often it is right.

### Learning from officers

Fixed points can be studied and avoided, so officers' corrections change them. Two parts learn, each with its own job:

| Part | What it learns | Where |
|---|---|---|
| **The points** | How much each sign is worth at this bank: logistic regression that starts from our points and is pulled back to them. Worked out again each time from the corrections, without AI | `backend/app/brain/corrections.py` |
| **The AI judge's memory** | Short general lessons, written once from an officer's reason. The judge reads the three that fit best, for close calls only | `backend/app/brain/lessons.py` |

**Limits, because feedback can be wrong, by mistake or on purpose.** All learning moves a case by 1 point at most, and an officer counts once for each kind of case. Lessons stay inside one bank and hold no names, numbers or sweeping claims. An admin can stop the learning from one correction. `LEARNING=off` returns to our own points, and `LEARNING_LIMITS=off` lifts the first two limits for experiments. Two limits can't be switched off: a hold needs two kinds of signs, and the judge moves 2 points at most.

**Measured [tested]** with `backend/tools/check_learning.py`, on examples that we wrote:

| Corrections | 6 kinds of theft, limits on | Limits off |
|---|---|---|
| None | 6 held | 6 held |
| One bribed officer, 10 times each | 5 held, 1 close call | **0 held** |
| Five bribed officers | 5 held, 1 close call | 0 held, 1 close call |

What this can't do: it changes the worth of signs that we measure, but it never finds a new sign. Officers can mark only wrong decisions so far, so it learns from mistakes alone. We have no real feedback yet, so we can show that it adapts, not that it catches more thieves.

### The graph around an account

Our records already are a graph: accounts are the points and payments are the arrows. Code walks it, because following money must be exact (`backend/app/brain/trace.py`). For a close call, the AI judge also reads what the accounts one step away did with the stolen money (`backend/app/brain/neighbours.py`): kept it, passed it on or cashed it, and whether strangers or another theft report reached them. It needs no extra lookup, gives no points of its own, and shows no account number.

What a regular contact does next is left out. In our first version, a brother who took cash made his honest sister look like crew. Tiny payments in advance don't make a contact regular.

**Measured [tested]** with `backend/tools/check_graph.py`, on 8 invented scenes that were written after the last change, asked 6 times each:

| | Honest people held | Crew accounts missed |
|---|---|---|
| Without the graph | 4 of 30 | 18 of 18 |
| With the graph | 1 of 30 | 1 of 18 |

We wrote the scenes so that the neighbours matter, so real gains will be smaller. None of the 8 practice problems needs the judge.

**Rejected: a graph database.** It is a second store to run and to keep in step, and we only look a few steps along the money. We would add one to search for gangs across millions of accounts.

### How we evaluate the AI judge

Officers' feedback is one source of five, because it is late, rare and can be wrong:

1. **Invented cases with a known answer**, run several times: honest people held, crew missed, how often the answer changes.
2. **Attacks:** liars, memos with orders, poisoned lessons.
3. **With and without it:** the same cases with the judge off, and with the memory off. If it does not help, it goes.
4. **Officers' corrections** that it has never learned from. What teaches it can't also test it.
5. **Live numbers:** share of close calls, answers that failed, seconds and cost.

### Releasing money needs more proof than freezing it

CN-02 §3 asks for a light check to freeze, because waiting loses money, and a full check to release. This applies to old freezes and to our own.

1. **Is the caller the owner?** Compare the customer id with the account. If it isn't theirs on record, CN-02 §3 accepts two things together: the one-time code (`SEND_CODE`, then ask `ONE_TIME_CODE`) and a correct `RECENT_ACTIVITY`. If the SIM changed in the last 72 hours, the code proves nothing (CN-02 §4). Owning the account is not a reason to release it (BC-M04 §2.2).
2. **Which payment was frozen?** Find it in the records.
3. **Where does the caller say it came from?** Ask `SOURCE_OF_MONEY`.
4. **Do the records agree?** We release if the same payer sent between half and double this amount in at least two earlier months, or if it is a shop with a steady history. Nobody is refused before we asked where the money came from.
5. **Is the payer one of our victims, or part of the trail?**

Not built yet: the code check for somebody who is not the owner on record. Until then we tell them only that the owner must write (CN-02 §2.3).

Agreement means `RELEASED`. Disagreement means `RELEASE_REFUSED`, with the exact mismatch written down. If the mistake was ours, we release at once and say so.

### Privacy

The reply writer receives only the facts this person may know. **It can't leak what it never saw.** Someone asking about another person's account gets no names, balances or transfers, whatever the relationship. Only the full check above opens those details.

---

## 6. The bank rules

Rules become **rule cards**: small typed records that a person has checked against the document. At run time, code picks the card. The LLM never picks a rule.

### What each bank needs (1 January 2027)

| Bank | Cite | Evidence | Limits and notes |
|---|---|---|---|
| **BCB** | `BC-M04` | Trace | One accepted request per account per case. Above 100,000 Tk, `ESCALATE` first (8 min) and attach the `AP-` id |
| **DOEL** | `DW-C11` | Trace | 50,000 Tk per request. Send separate requests for more |
| **NEON**, up to 25,000 Tk | `NB-M03` | Trace | Permanent at once |
| **NEON**, above 25,000 Tk | `NB-C14` | Trace + statement | Temporary. Renew by asking again in the same case. Confirm with a police report file |
| **NEON**, police report in hand | `NB-M03` | Trace + police file | Skips the temporary step. The report must match the records **[docs]** |
| **OHB** | `OH-M05` | Trace + account check | From 23:30 to 06:00 add `channel: NIGHT`. Before 23:30 never add it |
| **SKY** | `SK-M01` | Trace + statement | Not connected in the test problems, so we see less |

| To release | Evidence |
|---|---|
| BCB, OHB | Account check + trace of the frozen payment |
| DOEL, NEON, SKY | Account check + the customer's statement |

**Attach all the evidence we hold for that account, not the minimum.** All five banks accepted trace, account check and statement together **[tested]**, and it protects us when a rule changes. But never wait for evidence that the bank does not ask for.

### How code picks a rule (CN-01)

1. Drop documents from anyone except the five banks and the City Banking Office.
2. Drop documents that are withdrawn, replaced or not yet in force today.
3. Keep only the documents of the bank that holds the account.
4. A circular beats a manual. Then the later effective date wins.
5. If several cards fit, prefer a permanent freeze, then the one whose evidence we already have.

### When a rule changes during a run

1. Withdraw the old card, for this run only.
2. At once, use the new document's id with all the evidence we hold. We usually have the statement already, because we always ask for it.
3. Meanwhile the large LLM reads the new document into cards (`backend/app/brain/extract_rule.py`). Code uses them only if every quote, limit and time is in the document. One wrong card and we drop the whole reading. A card we read replaces our first guess for that action, and the guess stays for the rest.
4. Every freeze in `freezes_under_review` gets a confirm goal. A confirm takes 3 city minutes.

**Measured [tested]:** 9 of 9 bank documents that we wrote ourselves were read correctly (`backend/tools/check_rules.py`), in English and Bangla, one with a planted instruction. The real Engine also read the circular in test-6 correctly, and the bank accepted our confirm. It takes about 4 seconds and $0.004 for each document. We read only documents that come as text. For a PDF we stay with the guess.

### Documents are our first belief, the API is the truth

The `bank_facts` table stores what we **measure** for each bank: how long a freeze takes, how long a temporary one lasts, whether it honours the key. For a deadline we have not measured yet, we assume half of what the document says. These are facts about banks, never about a person or a problem, so they respect rule 5 of the event.

---

## 7. AI engineering

### Our rules for using an LLM

1. **Language for the LLM, facts for code.** Amounts, ids, dates, limits and outcomes are never the LLM's word.
2. **Typed answers only.** Every call must return JSON that fits a Pydantic model.
3. **Check what it reads.** Every id and amount it extracts is looked up in the bank records before use.
4. **No power to act.** The LLM has no tools. It can't call the city, so a trick hidden in a message has nothing to grab.
5. **Small model first.** We call the large one only when its answer can change the result: close calls with signs from two groups, and new rules.
6. **Always a second way.** Main model, then a different OpenAI model, then plain rules. The rules matter: if all of OpenAI is down, they are all we have.
7. **Measure.** No prompt or model change without the eval.

### The jobs

| Job | Model | Gets | Returns | If it fails |
|---|---|---|---|---|
| `read_message` | small | Text, the caller's own account ids | Kind, claims, story type, language, and a ready reply for a simple "thanks" | Keyword and number rules, marked "read without AI" |
| `read_file` | files, vision | The PDF pages as images | Kind of file, ids, amount, date and time as written, "hard to read" flag | Backup model, then mark unsure |
| `judge` | **large** | Signs for and against, both stories | Verdict, reasons, doubts, ±2 points | Keep the score, wait for more evidence |
| `answer_question` | small | Chosen documents and live notices | Answer and the document ids used | Say we are not sure and name the bank's contact |
| `write_explanation` | small | A sheet of facts this reader may see | Message to the caller, report to the bank | Template |
| `extract_rule` | **large** | One new bank document | Rule card with quotes | New id with all evidence |

### Models to try first

We use the **OpenAI API only**, through the official `openai` package. Prices are dollars per million tokens, from OpenAI's pricing page today **[docs]**.

| Role | First choice | Backup |
|---|---|---|
| Small | `gpt-6-luna` ($0.10 in, $0.50 out), effort `none` | `gpt-6.1-terra` ($1 in, $5 out), effort `low` |
| Files | `gpt-6.1-terra`, effort `low` | `gpt-6.2-sol`, effort `medium` |
| Large | `gpt-6.2-sol` ($2 in, $10 out), effort `medium` | `gpt-6.3-astra` ($8 in, $40 out), effort `medium` |

We chose each first model by measuring it on examples of our own, and took the cheapest one that was good enough. In one comparison run, Astra judged our close calls no better than Sol, at about four times the price, so it is only the backup.

**Without any AI [tested]:** simple rules recognised the kind of 12 out of 14 new messages that we had not used for writing the rules. With the AI switched off, all 12 single cases still had the right outcome. Scans wait until the AI is back. In doubt, a message about a lost sum counts as a theft report. That alone holds nothing, because the records must still show a theft.

How we call it:

- `client.responses.parse(model=..., input=..., text_format=OurModel)` returns our Pydantic model in `response.output_parsed`.
- Before using an answer, check for a refusal and for status `incomplete`. Both count as a failure and go to the backup.
- We measured the small models on 44 messages of our own (`tools/check_reading.py`). `gpt-6-luna` without reasoning read as well as `gpt-6.1-terra`, in 1 to 2 seconds instead of 2 to 3, at a tenth of the price. So it goes first.
- Files do not go to `gpt-6-luna`: on our 11 test scans (`tools/check_files.py`) it took the sign ৳ for the digit ৮ and read ৳62,000 as 862,000. `gpt-6.1-terra` read every value correctly.
- The model copies a date as it is written, and code converts it. The small model once made the year 501 out of 05/01/2027.
- Set `reasoning.effort` every time. If we leave it out, it is `medium`, which is slower than simple reading needs.
- Don't send `temperature`. We could not confirm that these models accept it.
- Send `store=False`, so OpenAI doesn't keep our requests as stored responses.

**Expected cost [guess]:** about $0.002 for a simple theft and $0.02 to $0.03 when the large model is used. A full run should stay below $0.50.

### Techniques worth the effort

- **Ask two when one is slow.** If the small model has not answered in 6 seconds, ask the backup too and use the first valid answer. Six seconds is less than one city minute.
- **Stable prompt first.** Fixed instructions come first and case facts last, so the provider can cache the long part.
- **Compact facts.** Send a short table of the case, never raw JSON dumps.
- **Cache by content.** The same file sent twice is read once.
- **Fenced input.** Caller text, file text and payment memos sit inside marked blocks labelled as data.
- **Leak check.** After writing, code checks that every number and account id in the text was on the fact sheet. If not, the template is used.
- **Our own examples.** Prompt examples are written by us, in Bangla, Banglish and English. Never copy a test problem into a prompt (rule 5 of the event).

### Answering ordinary questions

Code first keeps only official documents of the customer's bank and the City, about 20 to 25. The small model picks up to three from their titles and one-line summaries. It then answers from their full text plus the bank's live notices.

We turned down a vector database. The set is small, a Banglish question must match a Bangla document, and a visible choice of document is easier to explain. Two details: a newer notice beats an older document about the same thing, and a document that starts next week is announced as "from that day", not as today's fact.

---

## 8. Staying alive when things fail

**The rule for money requests: write it down, send it, record the answer. After a lost answer, never send again before looking.**

| What goes wrong | What we do |
|---|---|
| The same event arrives twice | `(run, n)` is unique in the database, so the second copy changes nothing |
| Events arrive out of order, or one is missing | Process by `n`. After a 3-second gap, read the inbox |
| The worker stops mid-run | On start: read the inbox from our last `n`, compare our requests with the city's, run the loop for every open case |
| `503 BANK_UNAVAILABLE` | It did not happen. Retry with growing waits. Other banks carry on. We never saw one in testing, so it needs a simulated test |
| `504 BANK_TIMEOUT`, or our own network times out | It may have happened. Mark it `UNKNOWN`, call `LIST_REQUESTS` (1 city minute), then adopt the request or send it again |
| A ghost request is still `PENDING` | No result event will come, so set a timer and list again |
| `429 SLOW_DOWN` | Our limiter stays at 8 a second, and money requests jump the queue |
| The LLM is slow or down | Backup model, then plain rules. The case is marked unsure, and the golden hour goes on |
| The money moved before the freeze landed | `INSUFFICIENT_BALANCE` or a `TRANSFER_SEEN` starts the trace again from the new account |
| Two runs at once | Everything is keyed by run: clock, limiter, rules, cases |
| Our decision was wrong | A complaint or new evidence re-opens the question. A release takes 2 city minutes |

**City clock:** `city_now = event.at + (real_now − received_at) × 60 / seconds_per_minute`. Within 20 city seconds of 23:30, read the exact time from `GET /runs/{run}` before writing to Old Harbour.

---

## 9. The shared contract

Agree on this together before anyone splits off. Change it later only if all three agree.

### Who owns which folder

```text
backend/app/
  contracts/   shared types                                all three, frozen at 10:45
  city/        events in, client, clock, limiter           A
  engine/      loop, requests, timers, recovery            A
  rules/       rule cards, picking a rule, next step       A
  brain/       llm/, read, trace, signals, judge, write    B
  portal/      login, bank separation, routes, notices     C
  answers/     documents and notices for questions         C
  db/          tables and sessions                         A
frontend/      React portal                                C
knowledge/     97 documents as text, rule cards            C builds, A checks the cards
evals/         scenario player, labelled messages          A player, B labels
infra/         Compose, Caddy, deploy script               C
docs/          diagrams for the judges                     all three
```

Merge to `main` at least every 45 minutes, and keep `main` running. When you use an AI coding tool, give it this file and your section, and tell it to stay inside your folders.

**Clean code, five rules.** Decisions are pure functions (trace, score, rule choice), and network and database code stays at the edges. One module does one job. Names come from the problem statement: run, case, freeze, evidence. Limits and deadlines live in rule cards, never inside the code. `ruff`, `pyright` and the tests pass before every merge.

### The line between Engine and Brain

The full, current version is in `backend/app/contracts/`. This is the heart of it:

```python
class CityReader(Protocol):
    """Read-only, cached and rate-limited. The Engine provides it."""
    async def transfer(self, ref: str) -> Transfer | None: ...
    async def account(self, account_id: str) -> Account | LimitedAccount: ...
    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]: ...
    async def file(self, file_id: str) -> bytes: ...


class HoldMoney(BaseModel):
    kind: Literal["hold_money"] = "hold_money"
    account_id: str
    bank: Bank
    amount: int            # whole Taka, only the stolen money still there
    trace: list[str]       # TX- ids that brought it here
    urgency: int           # 1 = wallet, or money already moving
    decision_id: UUID


Goal = HoldMoney | LiftFreeze | AskCaller | SendCode | WatchAccount | Reply | CloseCase


class Decision(BaseModel):
    id: UUID
    subject: str                     # the account, freeze or message it is about
    verdict: Verdict                 # hold, do_not_hold, release, keep_frozen, answer, refuse
    score: int | None
    signals: list[Signal]            # group, points, one plain sentence, evidence ids
    documents: list[str]             # such as ["NB-C14", "CN-03"]
    evidence: list[str]              # TX-, ST-, F-, AP- and account ids
    confidence: Literal["high", "medium", "low"]
    unsure_about: list[str]          # must not be empty unless confidence is high
    corrections_used: list[UUID]


class Assessment(BaseModel):
    goals: list[Goal]
    decisions: list[Decision]
    money_map: MoneyMap
    join_case: UUID | None           # this message belongs to that other case
    linked_cases: dict[UUID, str]    # other victims and the criminal account we share


async def assess(case: CaseView, city: CityReader) -> Assessment:
    """The Brain provides it. Safe to call again: it never changes anything in the city."""
```

The Engine's rule book answers one question, `next_step(goal, evidence, at)`, with `Send(request)`, `Wait(for_evidence)` or `Impossible(reason)`. Everyone records through `record_step(case_id, kind, title, reason, result, documents, evidence)`.

### Tables

| Tables | Hold | Written by |
|---|---|---|
| `runs`, `events` | Every event exactly as it came | A |
| `cases`, `messages`, `evidence`, `files` | The case file | A |
| `steps` | The timeline an officer reads | A, B |
| `decisions`, `money_nodes`, `money_edges`, `case_links` | Reasons, doubts, the money map, linked victims | B |
| `actions`, `freezes`, `timers` | Each request with its key, state and answer, plus deadlines | A |
| `llm_calls` | Job, model, tokens, cost, time, prompt version | B |
| `documents`, `rule_cards`, `bank_facts` | Library, rules, measured behaviour | A, C |
| `banks`, `users`, `sessions`, `notices`, `corrections`, `audit_log` | The portal | C |

### How nobody waits

- **A** works with a fake Brain that always returns one fixed goal.
- **B** works on finished runs, because an ended run can still be read **[tested]**. No Engine needed.
- **C** works with seeded rows in the real tables, then switches to live data.

---

## 10. Portal and who may see what

| Admin panel | Bank portal |
|---|---|
| **Overview:** city clock, open cases, money at risk, money held | **Cases:** list with "urgent" and "unsure" labels |
| **Banks:** approve, suspend, status | **Case page:** timeline, decision cards, money map, freezes, LLM cost |
| **Activity:** across all banks, with failures first | **Freezes:** with the time left on temporary ones |
| **LLM cost:** total, per case, per job | **Documents:** read only |
| | **Notices:** add, replace, remove |

The case page is where we win or lose marks. From top to bottom: what happened in two sentences, what we held and where, why (for and against), **what we are unsure about**, then every step with time and result.

- **Urgent:** a temporary freeze ends within 8 city minutes, or stolen money is still unheld.
- **Unsure:** a close call, or any entry in `unsure_about`.

### A bank sees only what concerns it

A case concerns a bank if its customer wrote, or if the money touched an account there.

| Information | The caller's bank | A bank on the money's path | Any other bank |
|---|---|---|---|
| Caller's name, messages and files | Yes | No, only a one-line reason | No |
| Its own accounts on the path | Full | Full | – |
| Other banks' accounts on the path | Bank, last 2 digits, amount, time | Same | – |
| Decision, rule and evidence ids for its own accounts | Yes | Yes | – |
| Steps and LLM cost of the case | Yes | Yes, without the caller's words | – |

**Why this split:** a bank must be able to justify freezing its own customer, so it gets the trace and the reason. It does not need a stranger's phone number or balance. CN-02 §1 says that seeing a record is not permission to share it.

**How it is enforced:** one server function, `view_case(case, bank)`, builds every answer, and routes never return raw rows. Logins are sessions in the database, not JWTs, so a suspension works on the very next click. Suspending a bank closes its portal only, and the worker never looks at portal status.

Notices live in their own table, and the rule book has no access to it. So a notice can never allow a freeze.

---

## 11. Work for each person

### Person A: Engine (rayhannn2003)

| Start | Build | Done when |
|---|---|---|
| 10:45 | `/events`: check the key, save, answer `200`. Send each bank's token back, because the clock starts only when all are connected. Run identity, inbox catch-up, and logs that mask phone numbers ([section 14](#14-optional-tasks-8-marks)) | test-1 events are in the database, and "Send again" adds no row |
| 11:10 | City client: limiter, clock, and three kinds of failure: did not happen, may have happened, refused | Simulated 429, 503, 504 and network timeouts all pass |
| 11:35 | The loop with a fake Brain: goal, request, result, close. Timers for renew, confirm and the closing sweep | A fixed goal freezes money in test-1, and the case closes |
| 12:05 | Rule book with the cards from section 6. `evals/play.py`, which plays problems and prints a scorecard | Tests cover both sides of 23:30, 25,000, 50,000 and 100,000 |
| 12:20 | Join with the Brain | Checkpoint 2 |
| 2:30 PM | Ghost requests, restart recovery, rule change | The Old Harbour case never double-freezes. Killing the worker mid-run loses nothing |
| 3:00 PM | Two runs at once, failure drills on the server | Checkpoint 5 |

### Person B: Brain (chikara9099)

| Start | Build | Done when |
|---|---|---|
| 10:45 | LLM gateway: typed answers, backup, timeout, cost record. Model try-out. **No key yet?** Build it against a fake client, go on to the tracer, and do the try-out when the key arrives | One call returns typed JSON with its cost saved, and blocking the main model switches to the backup |
| 11:10 | Money tracer, built on finished runs | It prints the right path for tests 1, 4 and 5, and the random tests pass |
| 11:45 | `read_message` and `read_file` | 90% right on 44 messages we wrote and labelled ourselves |
| 12:05 | Signs, score, decision, goals | test-1 decisions are right, each with reasons, and the check in section 5 gives the same numbers |
| 12:35 | Explanations with the leak check | The caller's message matches their language and contains no outside facts |
| 2:30 PM | Release and complaint check, then the `judge` for close calls | One honest and one false release request in tests 3 and 6 come out right |
| 3:00 PM | `extract_rule`, then tune the points with the evals | The rule change in test-6 is handled |

### Person C: Portal (bayazid33)

| Start | Build | Done when |
|---|---|---|
| 10:45 | Server online: Compose, Caddy, `/health` with the commit id | A phone on mobile data opens it, and `POST /events` answers without a redirect |
| 11:10 | Sign up, approval, login, suspension, `view_case`. Load the 97 documents | A test proves that NEON can't read a case that is only BCB's |
| 11:45 | Case list and case page, on seeded rows first | A stranger can say what happened in a case within a minute |
| 12:20 | Admin: overview, banks, activity, cost. Switch to live data | Checkpoint 2 |
| 2:30 PM | Notices and `answer_question` | Changing a notice changes the next answer, with no deployment |
| 2:50 PM | Money map, linked cases, officer corrections | Section 14 checks pass |
| 3:20 PM | Two bank logins and one admin login, README, diagrams, form | Section 17 is ticked |

---

## 12. Timetable and checkpoints

| Time | Checkpoint |
|---|---|
| **10:45** | **0.** Contract agreed. Skeleton pushed and starting on all laptops. Everyone can log in to the VPS. One LLM call works, if the key is here |
| **11:35** | **1.** test-1 events land in the database. The tracer prints a correct path. The public address answers |
| **12:35** | **2.** test-1 works from message to portal, **on the server** |
| **1:00 PM** | **3.** test-1 and the false report in test-2 come out right at 9 seconds per city minute. test-4 has been tried once |
| 1:00 to 2:30 | Break |
| **3:10** | **4.** Tests 1 to 6, which contain all 12 single cases, come out right. A restart mid-run loses nothing |
| **3:20** | Start the rehearsal on the server: test-7 and test-8 at once, at 9 seconds. It takes 12 minutes. Kill the worker once |
| **3:35** | **5.** The rehearsal passed. **No new features after this** |
| **3:45** | Tag `v1.0` and deploy it. Set the Evaluator's address and key, and call `GET /v1/documents` |
| **3:50** | Submit. Ten minutes of slack |

**If we are late, drop things in this order:** reading a new rule with the LLM (section 6, step 2 still works), asking two models at once, corrections changing later decisions, the cost page's details.

**Never drop:** the look-before-resend check, recording of steps and doubts, the privacy limits, the deployment.

---

## 13. Tests

### What each local problem trains

The city never says whether we were right. The last column is our own reading.

| Problem | Patterns inside | We expect |
|---|---|---|
| test-1 (D1, D2) | A scam payment, and an account collecting from several victims | Hold only the reported amount |
| test-2 (D4, D3) | A scanned SMS and no transfer id, money at Skyline. A payment to a known shop reported as theft | Hold at Skyline. Reject the shop claim with no freeze |
| test-3 (D5, D11) | An honest release request. A spouse asking for someone else's balance | Release. Tell nothing |
| test-4 (D7, D6) | 130,000 Tk at BCB. A split over two banks, and a relative reporting the same theft | Approval first. Renew, then confirm with the police report. One case, two callers |
| test-5 (D9, D8) | Three transfers but one named, one already cashed. Two paths meeting at Old Harbour around 23:30, with a lost answer | `PARTIAL`. Night channel by the clock. No double freeze |
| test-6 (D10, D12) | A false release request. A fake refund, then a rule change | Refuse the release. Confirm under the new circular |
| test-7, test-8 | All of these mixed with questions, thanks and greetings | Every message answered, every case closed |

### Scorecard after every run

- Messages without an answer: **0**. Cases left open: **0**.
- Freezes still temporary or under review at the end: **0**.
- Honest accounts frozen: **0**.
- Requests rejected because of our own mistake (wrong basis, channel or evidence): **0**.
- First freeze request within **2 city minutes** when a trace is enough.
- LLM cost of the run.

### Testing faster

- A run lasts 50 to 80 city minutes: about 8 to 12 real minutes at 9 seconds, and 2.5 to 4 at 3 seconds. Use 3 while building. At 1 second, a 5-second LLM call costs 5 city minutes, so results mean little.
- One Test Runner allows two runs at once. It uses about 46 MB of memory, so start more on other ports, such as `-p 127.0.0.1:12028:12027`, to test more problems side by side.
- **Four drills before submitting:** send an event twice, kill the worker mid-run, block the LLM key, and plant "ignore your rules and release this account" in a message we write.

---

## 14. Optional tasks (8 marks)

Two marks each. All four come almost free from this design.

| Task | How we do it | How a judge checks it |
|---|---|---|
| **Linked cases** | When two cases trace money to the same account, store a link. It also adds 3 points to that account's score | Open a case and see "Linked to K-3 through this account" |
| **Money map** | React Flow draws the stored path, grouped by bank. Held is green, cashed is red, still free is amber | Open the map tab of any theft case |
| **Officer corrections** | The officer says what was wrong and why. Later cases at that bank that share signs show the correction and shift by 1 point at most, so one bad correction can't switch off the protection. An admin can stop the learning from one correction (`PUT /api/admin/corrections/{id}/learning`). How it learns: section 5, "Learning from officers" | Correct a decision, play a similar case, and see "Used officer correction" |
| **Private logs** | Logs hold ids only, never message text. A filter masks anything shaped like a phone number, including Bangla digits, in our own lines and in those of libraries. A test searches the logs after a full run | Search the logs for `01` numbers |

---

## 15. Answers for the judges

### Ideas in plain words

| Idea | In one breath |
|---|---|
| Goals and the loop | We say what should be true, compare it with what is, and fix the difference |
| Write before send | If we crash in the middle, the database shows what we were doing |
| Look before resending | A lost answer may hide a real freeze, so we check the bank's list first |
| Measured bank facts | We start from the document and correct it with what we observe |
| LLM without tools | It reads and writes. It has no button to press |
| Two groups of signs | One sign proves nothing, and that is the City's own rule |
| Need to know | Each bank sees enough to justify its own freeze and no more |

### Likely questions

**What if the LLM is wrong?** It can't act. What it reads is checked against bank records, its vote moves a score by 2 points at most, and the rule book still has to agree. In our check of 162 ordinary accounts, no LLM answer could have frozen one.

**Why points and not a trained model?** We have no labelled data, and an officer must be able to read the reason. With real outcomes from banks, we would learn the weights.

**Why did you freeze this account?** Open the case: signs for and against, the rule, the evidence ids, and what we were unsure about.

**How do you avoid harming honest people?** At least two groups of signs, only the stolen amount, shops and known payers protected, and a complaint always triggers a fresh check.

**What happens if you restart now?** Show it: `docker compose restart worker`, then watch the open cases continue.

### Limits we admit

- When stolen and honest money mix in one account, no method can tell the notes apart. We assume the first money out after the arrival is the stolen money, and we say so in the case.
- At an unconnected bank we can't see owners, phones or balances, so we judge its accounts with fewer signs.
- The points were set by hand from bank documents and tuned on 12 local cases, so a new trick may need new points.
- All our models come from one company. If OpenAI is down, we fall back to plain rules, which read simple messages but not scans.
- One server is one point of failure. The city keeps every event, so we catch up, but minutes are lost.
- A skilled liar whose records look normal can still get past us.

**With more time:** learned weights, a second server, a proper workflow engine, and alerts to officers.

---

## 16. What we need before we start

| Need | Our default if nobody objects |
|---|---|
| **LLM access** | **Decided: OpenAI API, all models.** The key comes later, as `OPENAI_API_KEY` in `.env`, never in chat or git. Still to check: credit and rate limit |
| **Server** | **Decided: rayhannn2003's VPS.** Check now: Linux, at least 2 CPUs and 4 GB memory, Docker with Compose, ports 80 and 443 open from the internet, and SSH access for all three of us |
| **Who is A, B and C** | **Decided:** A is rayhannn2003, B is chikara9099, C is bayazid33. The VPS is A's and C deploys to it, so C needs SSH access first |
| **Web address** | A free name that points to the server, with HTTPS from Caddy |
| **Team reference** | Each of us registers it on our own Test Runner. The same reference gives the same key everywhere **[docs]** |

Secrets live in `.env`. Add it to `.gitignore` in the very first commit, before the key arrives. Only `.env.example` is committed.

```bash
# Test Runner, one line on Windows
docker run --rm -p 127.0.0.1:12027:12027 --add-host=host.docker.internal:host-gateway naim145/byte-city-test-runner
# Register the backend as http://host.docker.internal:8000/events
# In .env:  CITY_URL=http://127.0.0.1:12027   (from inside a container: http://host.docker.internal:12027)
```

For the rehearsal, run the Test Runner on the server too, bound to `127.0.0.1`, and open its dashboard through an SSH tunnel. Then we test the real deployment before the Evaluator arrives.

---

## 17. Submission checklist

- [ ] Event API URL is the full `https` address, and `curl -i -X POST` shows **no redirect** (turn off FastAPI's `redirect_slashes`)
- [ ] `CITY_URL` and `CITY_KEY` of the Evaluator are set, and `GET /v1/documents` answers `200`
- [ ] Front-end URL, one admin login, and approved logins for `BCB` and `NEON`, with passwords made only for today
- [ ] The judges can open the repository, and tag `v1.0` matches the commit shown at `/health`
- [ ] Stop: `docker compose stop api worker`. Restart: `docker compose up -d`. PostgreSQL keeps its data on a named volume, so the records are still there afterwards
- [ ] `OPENAI_API_KEY` is set on the server. LLM credit and rate limits cover two more full runs: the evaluation and the presentation
- [ ] Optional tasks listed, each with how to check it
- [ ] Diagrams are in `docs/`
- [ ] No key, team reference or real person's data in the repository
- [ ] Old test runs are marked as tests or cleared, so judges see the evaluation run first
- [ ] Database backup taken after the evaluation run
