# How CiverBank works

CiverBank reads a bank customer's message, follows the stolen money across banks, and asks the right bank to hold it under that bank's own rule. Then it shows an officer exactly why.

**The main idea:** AI reads messages and weighs close calls. Ordinary code follows the money, checks the bank's rule and sends the request. **An AI answer alone can never freeze an account.**

| Diagram | The question it answers |
|---|---|
| [1. The system](#1-the-system) | What runs where? |
| [2. The loop of one case](#2-the-loop-of-one-case) | What happens when something changes? |
| [3. From a message to a freeze](#3-from-a-message-to-a-freeze) | Who decides: AI or code? |
| [4. When a bank does not answer](#4-when-a-bank-does-not-answer) | How do we avoid freezing twice? |
| [5. When an AI model does not answer](#5-when-an-ai-model-does-not-answer) | What if the AI is slow or down? |
| [6. Who sees what](#6-who-sees-what) | What may each bank see of a shared case? |
| [7. Learning from officers](#7-learning-from-officers) | How does a correction change later decisions? |
| [8. The graph around an account](#8-the-graph-around-an-account) | How are accounts, payments and cases connected? |
| [9. How we test the AI](#9-how-we-test-the-ai) | How do we know that it helps? |

To try each part yourself, open [CHECKS.md](CHECKS.md). The full reasoning, with every option we turned down, is in [PLAN.md](../PLAN.md).

---

## 1. The system

```mermaid
flowchart TB
    City["Byte City<br/>banks and customers"]
    People["Admin and<br/>bank officers"]
    AI["OpenAI API<br/>main and backup models"]

    subgraph Server["One server, Docker Compose behind nginx"]
        Nginx["nginx<br/>HTTPS"]
        Caddy["Caddy<br/>sends each request on"]
        UI["React portal"]
        API["api process<br/>saves events, serves the portal"]
        DB[("PostgreSQL<br/>events, cases, steps,<br/>requests, timers, costs")]
        Worker["worker process<br/>handles the cases"]
    end

    City -->|events| Nginx
    People --> Nginx
    Nginx --> Caddy
    Caddy --> UI
    Caddy --> API
    API <-->|save first, then answer 200| DB
    DB <-->|new work, every step| Worker
    Worker -->|look up, ask, freeze, close| City
    Worker -->|read, weigh| AI
```

**Why two processes?** The city needs an answer within 5 seconds. The `api` process only saves the event, so a slow PDF or AI call can never delay it. The `worker` can stop at any moment without losing an event.

**Why no separate queue?** PostgreSQL holds the data, the waiting work and the timers. A change and the work that follows from it are saved together, or not at all.

---

## 2. The loop of one case

```mermaid
flowchart TD
    E["Something happened<br/>message, answer, transfer, new rule, timer"]
    K["1. What do we know?<br/>Load the case and follow the money again"]
    S["2. What should be true?<br/>Goals, each with its reasons"]
    M{"3. What is missing?<br/>Compare with what we already asked for"}
    X["4. Write the request down, then send it"]
    W["Wait for the next event"]
    E --> K --> S --> M
    M -->|something| X --> W
    M -->|nothing| W
    W --> E
```

It works like a thermostat: compare what should be true with what is true, and fix only the difference. One loop therefore covers four problems that would each need special code:

- **The same event arrives twice:** nothing is missing, so nothing is sent.
- **The worker restarts:** the loop runs again for every open case.
- **A bank changes its rule:** what should be true changes, so a new request appears.
- **An answer gets lost:** we look at the bank's own list, then compare again.

---

## 3. From a message to a freeze

The two **AI** steps are marked. Everything else is ordinary code.

```mermaid
flowchart TD
    Msg["Customer's message, and any PDF"]
    Read["<b>AI:</b> read it<br/>kind, amount, time, story"]:::ai
    Check["Check every claim<br/>against the bank records"]
    Trace["Follow the money<br/>through every account it reached"]
    Score["Score each account<br/>signs for theft and for an honest owner"]
    Level{"How strong<br/>are the signs?"}
    Judge["<b>AI:</b> second look<br/>moves the score by 2 points at most"]:::ai
    Again{"5 points<br/>or more?"}
    Watch["Do not hold<br/>keep watching if it is suspicious"]
    Rule["Pick the bank's rule<br/>and the proof it needs"]
    Hold["Ask the bank to hold<br/>only the stolen amount"]

    Msg --> Read --> Check --> Trace --> Score --> Level
    Level -->|"5 or more, two kinds of sign"| Rule
    Level -->|"3 or 4, two kinds of sign"| Judge
    Level -->|"less, or one kind of sign"| Watch
    Judge --> Again
    Again -->|yes| Rule
    Again -->|no| Watch
    Rule --> Hold

    classDef ai fill:#dbe8ff,stroke:#0b57d0,color:#10182a
```

- **The story is not proof.** What the caller says never counts as one of the two kinds of sign.
- **A wrong number is not theft.** If nobody took the money or tricked the caller, their story adds no points against the receiver.
- **A vague message about a payment is not brushed off.** "Taka nai" with a payment attached is handled as a possible theft, and we ask the caller what happened.
- **The second look sees the neighbours.** For a close call, the AI also reads what the accounts one step before and after did with the stolen money. This gives no points of its own.
- **Honest people are protected.** A steady shop, or a sender who paid the account before, takes 3 points away.
- **The AI can't press a button.** It has no tools, so an order hidden in a message or a PDF has nothing to control.
- **Rules are cards that code picks.** Each [rule card](../knowledge/rules) quotes the bank's document, and the service refuses to load a card whose quote is not there. If a bank changes its rule during a run, AI reads the new document, and code checks what it read before we use it.

---

## 4. When a bank does not answer

A missing answer is dangerous: the freeze may have happened. So we never send it again before looking.

```mermaid
sequenceDiagram
    participant W as Worker
    participant D as PostgreSQL
    participant B as Bank

    W->>D: Write the freeze request down
    W->>B: Ask for the freeze
    B--xW: No answer
    W->>D: Mark it UNKNOWN
    W->>B: Ask for the list of our requests
    B-->>W: The list
    alt The request is on the list
        W->>D: Adopt it, and wait for its result
    else It is not there
        W->>B: Ask for the freeze again
    end
```

| What goes wrong | What we do |
|---|---|
| The same event comes twice | The database accepts each event number once per run |
| An event is missing | After 3 seconds we read the city's inbox |
| The worker stops | At the next start we read what we missed, look up any freeze that was being sent, and continue every open case |
| A bank is down | The request did not happen, so we try again with growing waits. Other banks carry on |
| A temporary freeze is about to end | A timer renews it, or makes it permanent when the proof is there |
| The money moves before the freeze | We follow it from the new account |
| The run is about to end | 4 city minutes before the end, every open case gets an honest outcome |
| Our own decision was wrong | A complaint or new evidence starts a fresh check, and we can release the money |

---

## 5. When an AI model does not answer

```mermaid
flowchart LR
    Job["A reading job"] --> Main["Main model"]
    Main -->|good answer| Use["Check it, then use it"]
    Main -->|"fails, or takes 6 seconds"| Backup["Ask the backup model too"]
    Backup -->|first good answer| Use
    Backup -->|both fail| Plain["Simple rules in code<br/>marked as unsure"]
```

| Work | Main model | Backup |
|---|---|---|
| Reading messages, answering questions | `gpt-6-luna` | `gpt-6.1-terra` |
| Reading scanned files | `gpt-6.1-terra` | `gpt-6.2-sol` |
| Close calls and new bank rules | `gpt-6.2-sol` | `gpt-6.3-astra` |

- **The cheapest model that reads well goes first.** We measured this on messages and scans that we made ourselves. The results are in [PLAN.md, section 7](../PLAN.md#7-ai-engineering).
- **The large model works only when its answer can change the result.** It gets 12 seconds instead of 6. If it fails, the score stays as it is.
- **Scans need AI.** The simple rules can read a message, but not a picture.
- **Every call is saved with its cost**, and the same input is never paid for twice.

---

## 6. Who sees what

A case can cross several banks. Each bank sees enough to justify holding its own customer's money, and no more.

```mermaid
flowchart TD
    Ask["A bank officer opens a case"] --> In{"Signed in, and<br/>bank approved?"}
    In -->|no| Stop["No access"]
    In -->|yes| Mine{"Did our customer write?"}
    Mine -->|yes| Caller["The caller's name, words and files,<br/>every step, our own decisions"]
    Mine -->|no| Path{"Did the money touch<br/>an account here?"}
    Path -->|yes| Own["The money's path and our own decisions,<br/>without the caller's name or words"]
    Path -->|no| None["The case does not exist for us"]
```

| | The caller's bank | A bank on the money's path | Any other bank | Our admin |
|---|---|---|---|---|
| Caller's name, words and files | Yes | No | No | No |
| Its own accounts | In full | In full | – | In full |
| Other banks' accounts | Last 2 digits | Last 2 digits | – | In full |
| Reasons for a decision | Its own | Its own | – | All |

**The server enforces this, not the page.** One function, [`view_case`](../backend/app/portal/view_case.py), builds every answer. The bank's status is read on every request, so a suspension works on the next click.

---

## 7. Learning from officers

```mermaid
flowchart TD
    Wrong["An officer marks a decision as wrong<br/>and says why"] --> Saved[("The correction,<br/>kept as it is")]
    Saved --> Points["How much is each sign worth<br/>at this bank? Code works it out"]
    Saved --> Lesson["<b>AI:</b> one short, general lesson"]
    Points -->|"1 point at most"| Later["A later decision<br/>at the same bank"]
    Lesson --> Judge["<b>AI:</b> second look<br/>reads the lessons for close calls only"]
    Judge -->|"2 points at most"| Later
    Admin["An admin can stop the learning<br/>from one correction"] -.-> Saved
```

Feedback can be wrong, by mistake or on purpose, so code sets limits:

- **Small steps.** All corrections together move a score by 1 point at most. The second look, which reads the lessons, can move a close call by 2. A hold still needs two kinds of sign.
- **One voice each.** An officer counts once for each kind of case, so fifty corrections weigh as much as one.
- **Inside one bank.** One bank's officers can't change how another bank's customers are treated.
- **Lessons stay general.** A lesson with a number or a sweeping claim, or with what looks like a name, is thrown away.
- **Visible.** A decision that used a correction shows it, with the officer's reason.

It learns from mistakes only, because officers can't yet mark a decision as right. It changes what our signs are worth, but it never finds a new sign.

---

## 8. The graph around an account

Our records already form a graph: accounts are the points, and payments are the arrows.

```mermaid
erDiagram
    CASE ||--|{ MESSAGE : "starts with"
    CASE ||--o{ DECISION : "explains"
    CASE ||--o{ FREEZE : "asks for"
    CASE }o--o{ CASE : "linked by a shared account"
    ACCOUNT ||--o{ PAYMENT : "sends or receives"
    PAYMENT }o--o{ CASE : "reported, or on the path"
    FREEZE }o--|| ACCOUNT : "locks an amount in"
    DECISION }o--|| BANK : "follows a rule of"
    ACCOUNT }o--|| BANK : "belongs to"
```

Code follows the arrows, because following money must be exact. For a close call, the second look also sees what the accounts one step away did with the stolen money.

```mermaid
flowchart LR
    V["Victim"] -->|stolen money| A["The account<br/>we must judge"]
    A --> C["Neighbour"]
    S["3 strangers"] -->|first payments tonight| C
    C -->|3 minutes later| Cash["Cash"]
    F["Regular contact"] <-->|"similar sums in earlier months"| A
    F -.->|"left out: what it does next<br/>says nothing about this account"| X["Cash"]
```

- **It gives no points of its own.** It only informs the second look, which moves a score by 2 points at most.
- **The AI sees "person 3", never an account number.**
- **Regular contacts are left out.** In our first version, a brother who took cash made an honest person look like a criminal. Tiny payments sent in advance don't make a contact regular.
- **No graph database.** We look only a few steps along the money, which PostgreSQL does well. A second database would be one more thing that can fail.

The code is in [`trace.py`](../backend/app/brain/trace.py) and [`neighbours.py`](../backend/app/brain/neighbours.py).

---

## 9. How we test the AI

Officers' feedback comes late and can be wrong, so it is not our only test. What teaches the system must not also test it.

```mermaid
flowchart LR
    Cases["Invented cases<br/>with a known answer"] --> Ask
    Attacks["Attacks: lies, orders in memos,<br/>false lessons"] --> Ask
    Ask["Ask several times,<br/>with and without the new part"] --> Count["Count honest people held<br/>and criminals missed"]
    Count --> Keep{"Fewer missed, and<br/>no more honest people held?"}
    Keep -->|yes| Use["Keep it"]
    Keep -->|no| Fix["Fix it, then test on new cases"]
    Fix --> Ask
```

| What we compared, on close calls that we invented | Honest people held | Criminal accounts missed |
|---|---|---|
| Second look **without** the graph | 4 of 30 | 18 of 18 |
| Second look **with** the graph | 1 of 30 | 1 of 18 |

We wrote these scenes so that the neighbours matter, so the gain in real life will be smaller.

| Six kinds of theft, after false corrections | Limits on | Limits off |
|---|---|---|
| One dishonest officer, 10 corrections for each kind | 5 held, 1 close call | **0 held** |
| Five dishonest officers | 5 held, 1 close call | 0 held, 1 close call |

To repeat them, run `uv run python -m tools.check_graph` and `uv run python -m tools.check_learning` in `backend`. Both use the OpenAI key from `.env`, and each costs less than one dollar.

---

## Limits we know about

- When stolen and honest money mix in one account, nobody can tell the notes apart. We treat the first money out as the stolen money.
- We set the points by hand and tuned them on the local test problems. A new trick may need new points.
- All our models come from one company. If it is down, we can still read simple messages, but not scans.
- One server is one point of failure. The city keeps every event, so we catch up, but minutes are lost.
- A short message such as "please check this one" can be read as an ordinary question, and then it gets only a reply.
- If the first message about a wrong number is unclear, the money may be held before the caller explains.
- A skilled liar whose records look normal can still get past us.
