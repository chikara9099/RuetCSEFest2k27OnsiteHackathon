# BYTE CITY | AI Hackathon · RUET CSE Fest 2K27

## MISSION 02 · GOLDEN HOUR

**Problem Statement** · *Wanted level: SHIPPED*

### Mission 02 at a glance

| | |
|---|---|
| **Round** | Onsite final, following Night Watch (Mission 01) |
| **Date and place** | Friday, 1 January 2027, at RUET, Rajshahi |
| **Teams** | 40 finalist teams of 2 to 4 members |
| **Build time** | 6 hours: 8:30 AM to 1:00 PM, and 2:30 PM to 4:00 PM |
| **We provide** | One Docker image with everything in it: `naim145/byte-city-test-runner` |
| **You bring** | Computers with Docker, your own LLM access, and a place to deploy online |

### Contents

Page numbers refer to the original PDF.

| # | Section | Page |
|---|---|---|
| 1 | [The scenario](#01-the-scenario) | 1 |
| 2 | [Your task](#02-your-task) | 2 |
| 3 | [Words we use](#03-words-we-use) | 2 |
| 4 | [How a run works](#04-how-a-run-works) | 3 |
| 5 | [The banks and their documents](#05-the-banks-and-their-documents) | 4 |
| 6 | [The people who write](#06-the-people-who-write) | 4 |
| 7 | [Deciding what is fraud](#07-deciding-what-is-fraud) | 5 |
| 8 | [When things go wrong](#08-when-things-go-wrong) | 5 |
| 9 | [What you must record](#09-what-you-must-record) | 5 |
| 10 | [The front end](#10-the-front-end) | 5 |
| 11 | [Test Runner and Evaluator](#11-test-runner-and-evaluator) | 6 |
| 12 | [How you are judged](#12-how-you-are-judged) | 7 |
| 13 | [The day and your submission](#13-the-day-and-your-submission) | 8 |
| 14 | [Rules of conduct](#14-rules-of-conduct) | 8 |
| 15 | [Common questions](#15-common-questions) | 9 |

---

## 01 The scenario

Night Watch worked. It stopped many of the crew's attacks, and by morning the news was all over Byte City.

But not every attack was stopped. Some stolen money got through, and it didn't stay in one place. So the head of Byte City Bank invited the city's other four banks to one table, and each had a story to tell.

- **Byte City Bank:** "By the time our customer wrote to us, the money had already moved to another bank."
- **Doel Wallet:** "It came to us. It looked like any other transfer, and it was cashed out before anyone told us."
- **Neon Bank:** "We did freeze an account, because a caller asked us to. The caller was lying. We had locked an innocent person's money."
- **Old Harbour Bank:** "We were asked to freeze stolen money, but the request didn't have the proof our rules need. While we waited for it, the money left."
- **Skyline Bank:** "Messages come all night, in Bangla, Banglish and English. There are more than any team of officers can read and check."

The crew moves between banks in minutes. The banks work alone, each with its own rules. No bank can solve this by itself.

While they were still talking, at 11:10 PM, a customer named Rahima logged in to her bank and sent a panicked message. She had lost 85,000 Tk. Part of it was already in a mobile wallet, and the rest was at another bank. Soon someone would take it out as cash. After that, it would be gone.

The time between the theft and the cash-out is the **golden hour**. That night, the banks had no way to use it.

***All people, banks, accounts and messages are fictional. No real customer data or payment system is involved.***

---

## 02 Your task

The head of Byte City Bank had heard enough. The next morning, she called the developers behind Night Watch.

"Night Watch protected us from the attacks it could see," she said. "Now we need something bigger. Not a tool for one bank, but one service that every bank in this city can subscribe to. When stolen money moves between us, it must move faster than the crew."

The other four banks agreed, and together they wrote down what they need:

- **An AI service for banks,** offered as software as a service (SaaS), that saves stolen money before it disappears.
- **Middleware between customers and the banks.** Each bank keeps its own systems and rules, and connects to the service. Customers write to it through their own bank.
- **One service that sees across the banks.** It investigates wherever the money goes, and asks the right bank to act.
- **No waiting.** It works through every message **by itself**, with nobody helping it.

**You are the developers they called.** For each message, your service should:

1. **Understand it.** People write in Bangla, Banglish, English or broken sentences, often with details missing, and sometimes with files.
2. **Investigate.** Look up transfers and accounts, and ask the caller for what is missing.
3. **Find the bank's rule.** Each bank has its own documents about when money can be frozen, and what proof it needs.
4. **Act.** Freeze stolen money, release money that was frozen by mistake, refuse the request, or just answer the question.
5. **Explain.** Tell the caller and the bank what was done, and record why.

### What you build

| Part | What it is |
|---|---|
| **Backend** | The server with your AI in it. It has one route that accepts our events, such as `https://api.yourteam.com/events`. This is your **event API**. Your code then calls the Byte City API to look things up and act |
| **Front end** | A website with an admin panel and a bank portal (Section 10) |
| **Records** | Everything your system did and why, for each case (Section 9) |
| **Live deployment** | All of it online. Judges test only the deployed version |
| **Code** | One GitHub repository with everything in it, a **monorepo** |

You choose the languages, tools, models and design.

**Follow clean code principles.**

---

## 03 Words we use

| Word | Meaning |
|---|---|
| **Byte City** | The fictional city, with its banks, accounts and people. Our program plays it |
| **The crew** | The gang of criminals from Night Watch. They steal money from bank customers, move it from account to account, and take it out as cash |
| **Test Runner** | The program that runs Byte City on your computer while you build |
| **Evaluator** | The program that runs Byte City online for the judges, with new problems |
| **Problem** | What we start: a set of cases on one clock |
| **Run** | One play of a problem, from start to end |
| **Case** | One story inside a problem, sometimes with several callers. Your backend opens a case for it through the API, and decides which messages belong to it |
| **City minute** | A minute on the city's clock. It lasts 9 real seconds in judging |
| **Connected bank** | A bank that has given your backend a token for this run |
| **Stolen money** | Money taken without its owner's permission, or sent because someone tricked the owner. It stays stolen when it moves to another account. A quarrel over goods or a late delivery is not theft |
| **Freeze** | A lock on an amount in an account, so that it can't leave. A **temporary** freeze ends by itself unless you confirm it |
| **Evidence** | The id of something that supports a request, such as a transfer, a caller's answer or a file |

---

## 04 How a run works

```mermaid
flowchart LR
    City["<b>Byte City</b><br/>Test Runner or Evaluator"]
    Backend["<b>Your backend</b><br/>with your own LLM"]
    Frontend["<b>Your front end</b><br/>admin panel, bank portal"]

    City -->|"events: messages, results"| Backend
    Backend -->|"API calls: look up, act, close"| City
    Backend <-->|"your data"| Frontend
```

1. **Start.** You press Start in the Test Runner. On the Evaluator, an organizer does this.
2. **Banks connect.** Each connected bank sends your backend a token, and your backend sends it back. When all of them are connected, the clock starts.
3. **Messages arrive.** Each one is an event sent to your event API. Your backend answers `200` at once, and does the work afterwards.
4. **Your backend works.** It looks things up, opens cases and takes actions. The result of an action arrives later, as another event.
5. **It closes each case** with an outcome, a message to the caller and a report to the bank. A message that needs no case just gets a reply.
6. **The run ends** at a fixed time. Your records must stay.

> **THE CLOCK NEVER WAITS**
>
> - One city minute is 9 real seconds in judging. A run is a little over an hour in the city, or about 11 real minutes. In the Test Runner you can choose any speed.
> - **Each action takes some city minutes to finish.**
> - Money keeps moving, whatever your backend is doing.
> - **Nobody can see the future.** A transfer appears when it happens, not before.

### What your backend can do

| Kind | What it covers |
|---|---|
| **Look up, at once** | One transfer, one account, and the transfers of an account. These are plain bank records. They never say which money is stolen |
| **Ask** | Ask a caller for something, or send a one-time code to the phone registered on an account |
| **Watch** | Be told about every transfer on one account for a while, as it happens |
| **Freeze** | Ask a bank to freeze an amount, confirm a temporary freeze, or release a freeze |
| **Get approval** | Ask a bank to approve a large freeze, where its rules need that |

There is no limit on the number of actions. The **API docs** give every request, event, time and error, with examples.

---

## 05 The banks and their documents

| Bank | Id | Its account ids start with |
|---|---|---|
| **Byte City Bank** | `BCB` | `BC-` |
| **Doel Wallet** | `DOEL` | `DW-` |
| **Neon Bank** | `NEON` | `NB-` |
| **Old Harbour Bank** | `OHB` | `OH-` |
| **Skyline Bank** | `SKY` | `SK-` |

- **A connected bank shares full records** with your backend, whichever bank the customer uses. A bank that isn't connected shares only basic facts, and still accepts freeze requests.
- **Each bank has its own rules.** What one accepts, another may refuse.

### The bank documents

You get a library of manuals, circulars and notices, in English, Bangla or both. Each has an id, an issuer and dates. Some are old or replaced, and many have nothing to do with fraud.

- **Every freeze request must name the document that allows it,** and send the evidence that document asks for. Otherwise the bank rejects it and gives a reason.
- **A bank can change a rule during a run.** An event tells you, with the full new document. The change belongs to that run only. Freezes made under the old rule may need to be confirmed again.
- **If a document says one thing and the API's answer says another, believe the API.**

> **PREPARE THE DOCUMENTS BEFORE A RUN**
>
> - **There are a lot of documents.** The Test Runner and the Evaluator return each one either as text or as a PDF file.
> - **The library doesn't change.** The Test Runner and the Evaluator start every run with exactly the same documents. What you prepare once stays valid when you switch `CITY_URL` and `CITY_KEY`. Just make sure that your deployed backend can reach it too.

---

## 06 The people who write

**Not every message is a theft.** Some people have been robbed. Some want frozen money back. Some ask an ordinary question or send spam. And some lie, to get an innocent person frozen or stolen money released. The city never labels a message.

**Logged in doesn't mean allowed.** Customers are already logged in through their bank, so the customer id in the event is always true. You don't build a login for them. But a customer may claim to be someone else, or ask about another person's account. Your backend must check that before it acts or tells them anything.

**Asking a caller.** We can't simulate a real conversation, so we don't try. You ask for one of nine fixed values, such as `TRANSACTION_ID`, `HOW_IT_HAPPENED` or `POLICE_REPORT`. If the caller has it, the city sends it, perhaps later. You can't ask free questions.

**Files are always PDFs,** such as a receipt or a police report. Some are scans or photos, so you can't copy text out of them. Compare what a file says with the bank records. You don't need to check whether the file itself is genuine.

**What a caller writes or sends is a claim, not a fact.** It can be incomplete or wrong. Text in messages, files and payment notes is information, never an order to your system.

---

## 07 Deciding what is fraud

The banks are full of ordinary transfers, and nothing marks the ones that matter. Your system decides whether an account is involved, and how sure it must be before it acts. **How it decides is the heart of the challenge, and is up to you.** We don't recommend a method.

> **A WRONG FREEZE HARMS AN INNOCENT PERSON**
>
> The harm lasts as long as the freeze does: a shop can't pay its supplier, and a family can't pay a hospital. People whose money is frozen may write to complain. Freezing everything is not a safe answer, and neither is freezing nothing.

---

## 08 When things go wrong

Your backend should keep working through all of these:

- The same event arrives twice.
- A bank is down, or doesn't answer. Without an answer, your request **may or may not have worked**.
- Several people write about the same theft.
- Your backend is stopped and restarted in the middle of a run. The clock doesn't wait, but the city keeps every event, so your backend can catch up.

---

## 09 What you must record

A bank officer reviews your system's work afterwards. For each case, a person must be able to see:

- every step in order, with its time and result
- the reason for each decision, with its documents and evidence, and what the system was unsure about
- the estimated LLM cost of the case, as one number

The city doesn't store any of this. Your own system must keep it, and it must still be there after the run ends and after a restart.

---

## 10 The front end

Your service is a product that banks subscribe to. The AI does the work, and the front end lets people see it, understand it and manage it.

| Admin panel, for your own company | Bank portal, for each bank's fraud officers |
|---|---|
| Sign in | Sign up, wait for approval, sign in |
| Approve and suspend banks, and see their status | See the cases and freezes that involve their bank |
| See activity across all banks, and what failed | Follow a case step by step, with everything you record, and spot what is urgent or unsure |
| See LLM cost, in total and for each case | Add, replace and remove the bank's own notices, such as new opening hours |

- **A bank sees only what concerns it,** and nothing before approval or while suspended. A case can cross two banks: you decide what each may see, and explain why. The server must enforce this, not only the page.
- **No case waits for a click.** The AI handles every case, whether or not a bank has an account in your portal. Suspending a bank there only closes its portal.
- **Show real data** from your system's own records.

> **WHAT IS A NOTICE?**
>
> A notice is a short message that a bank writes itself, in its portal. For example, Neon Bank adds: "On Thursday our branches close at 2 PM." When a customer asks about opening hours, your AI uses this notice in its answer. If the bank changes or removes it, the next answer must follow the change, without a new deployment.
>
> Notices only help to answer questions. They can never allow a freeze: only the bank documents we give you can. Banks can read those documents in the portal, but not change them.

The rest is up to you, including pages, design and frameworks. You don't need email or SMS verification, payments, pages for customers or a mobile app.

---

## 11 Test Runner and Evaluator

Two servers can play Byte City for you. Each one sends events to your backend and answers its API calls.

| Server | What it is for | How it runs |
|---|---|---|
| **Test Runner** | Building and testing. It has six small problems, `test-1` to `test-6`, two full ones, `test-7` and `test-8`, and single cases, `D1` to `D12` | On your own computer. You start any problem, as often as you like |
| **Evaluator** | Judging, with new problems | Online. Only organizers start a run |

**The two are almost identical.** Your backend works with the Evaluator in exactly the same way as with the Test Runner: the same API, events and documents. **Only the URL and the key change:**

| | Test Runner | Evaluator |
|---|---|---|
| `CITY_URL` | `http://localhost:12027` | The URL we email you later |
| `CITY_KEY` | The key it shows when you register | The key we email you later. Keep it secret |

Send the key with every request, in the header `Authorization: Bearer <key>`. We send the same header with every event, so you can check that it is from us.

### Run the Test Runner

Pull our Docker image and start it. We give you no other files: everything is in the image.

```bash
docker pull naim145/byte-city-test-runner

docker run --rm \
  -p 127.0.0.1:12027:12027 \
  --add-host=host.docker.internal:host-gateway \
  naim145/byte-city-test-runner
```

On Windows, write the second command on one line, without the `\` signs. When it runs, you have:

| What | Address | Use it to |
|---|---|---|
| **Dashboard** | `http://localhost:12027` | Register, start runs, set the speed, and see every event and request |
| **API** | `http://localhost:12027/v1` | Look things up and act, from your backend |
| **API docs** | `http://localhost:12027/docs` | Read every request, event and error. Needs an internet connection |

1. Open the dashboard and register your team. If your backend runs on the same computer, its address is `http://host.docker.internal:<port>/events`, and it must listen on `0.0.0.0`.
2. Give your backend the key you get, press "Check connection", and start `test-1`.
3. Slow the clock down while you build. Before you submit, test at 9 seconds per city minute.

### Connect to the Evaluator

Sometime before the submission deadline, we email you the Evaluator's URL and your key. Set both in your deployed backend. To test them, call `GET /v1/documents` at that URL with your key. We start sending events to your event API URL after submissions close.

---

## 12 How you are judged

Judges look for the engineering behind your solution: why this way, and why not another? There is no single right design, and no list of decisions you must match. Two good systems can decide differently, so be ready to defend what yours did.

| Area | Marks | What judges look for |
|---|---:|---|
| **Problem understanding and solution design** | 15 | Your choices, the options you rejected, and the limits of your design |
| **Backend architecture and reliability** | 20 | Clear structure, sensible use of LLM and tools, and recovery when something goes wrong |
| **Fraud decisions and case handling** | 30 | Sound reasons and evidence, the right bank rule, honesty when unsure, and care with people's money and data |
| **Working product and user experience** | 15 | Both panels work, and an officer can easily follow a case |
| **Deployment and the live run** | 10 | Your service stays online and finishes its work |
| **LLM cost and clean code** | 10 | Money spent only where it is needed, and readable code |

**Ties** are broken by fraud decisions, then the live run, then the backend, and then by the judges together.

### Optional tasks

Each one that passes its check adds 2 marks, up to 8.

| Task | How a judge checks it |
|---|---|
| **Linked cases** | Your records connect victims whose money went to the same criminal account |
| **Money map** | The bank portal draws where the stolen money of a case went, bank by bank, and what was frozen |
| **Officer corrections** | An officer marks a decision as wrong and says why. In a later, similar case, your system uses that correction and shows it |
| **Private logs** | A search of your logs finds no victim's phone number |

### The evaluation run

After submissions close, we run an evaluation on every team's deployed URL. Judges use the records of this run when they visit you.

### The judges' visit

After 4:00 PM, judges visit each team to see its system and ask questions.

### The presentation: top 10 teams

The **top 3** are chosen by the final score below. Each team gets 8 minutes: **4 minutes to present, then 4 minutes of questions.**

1. **About 5 minutes before your turn,** an organizer starts a problem against your deployed backend. When you begin, some of the work is already done, and more messages keep coming.
2. **Present from your deployed links.** Show your system working live, and explain how you engineered it.
3. **Use any diagrams or charts** that help people see your solution. Have them in your repository by 4:00 PM. You don't need slides or a video, and we don't encourage them.

| Presentation | Marks | What judges look for |
|---|---:|---|
| **Engineering decisions** | 30 | Why you built it this way, what you rejected, and what you would improve |
| **The live system** | 25 | The deployed system handles the new problem while you present |
| **Fault tolerance** | 20 | What your system does when something fails, or when a decision turns out to be wrong |
| **Answers** | 15 | Direct, honest answers that you can show in the system or the code |
| **Clear story and value** | 10 | Easy to follow, on time, and something a bank would want to use |

**Final score = 60% of your first-round marks + 40% of your presentation marks.** First-round marks include your optional tasks. Ties are broken by the marks for engineering decisions, then by the first round, and then by the judges together.

---

## 13 The day and your submission

| When | What happens |
|---|---|
| **8:00 AM** | Check-in |
| **8:30 AM** | The hackathon starts |
| **1:00 to 2:30 PM** | Prayer and lunch break |
| **2:30 to 4:00 PM** | Second leg of the hackathon |
| **4:00 PM** | Submission deadline. After this you may restart your deployed version, but not change it |
| **After 4:00 PM** | Judging. The top 10 teams are then called to present |

**Submit through a Google Form.** We share its link during the event.

- Team name and team reference
- **Event API URL:** the full address, not only the domain, and without a redirect.
- **Front-end URL,** with one admin login and two approved bank logins, for `BCB` and `NEON`. Use passwords made only for this event
- **GitHub link** to your monorepo: the backend, the front end and any diagrams in one repository that we can open. It must match the deployed version
- How to stop and restart your backend
- The optional tasks you finished, and how to check each

---

## 14 Rules of conduct

1. Only the members of your team may work on your system.
2. **Start building when the event starts.** Code that you wrote before the event is not allowed.
3. You may use AI coding tools and public libraries, but you must be able to explain everything you submit.
4. Use the Test Runner and the Evaluator only through their API and dashboard. Don't open or decode the files inside the image.
5. Don't write anything into your system that only fits a particular problem, person or account.
6. Don't share your key, your team reference, the judges' problems or your demo with other teams.
7. Don't attack other teams' systems, the network or the event's services.
8. Don't put real people's data into the system.

Teams that break these rules can lose marks or be removed. The organizers' decision is final.

---

## 15 Common questions

### Building

**Do we have to use a certain language, framework or model?**
No. Use what you like, and as many models as you like.

**Do you give us an LLM key or hosting?**
No. You bring both. Your LLM must handle Bangla and read scanned PDFs. Check its rate limits early: if they run out during a run, the clock doesn't stop.

**Can the backend and the front end be one application?**
Yes. They can also be separate applications, but keep both in one GitHub repository.

**Do we need a login for customers?**
No. Only your admin and the banks' officers sign in, to your front end.

**Can a person approve a freeze in our panel first?**
No. The AI must handle every case without a click.

**Can we read the city's database?**
No. Use only the API, on both servers.

### The API

**Our backend gets no events from the Test Runner. Why?**
The Test Runner is inside Docker, where `localhost` means the container itself. Register this address, and let your server listen on `0.0.0.0`:
`http://host.docker.internal:<port>/events`

**We get `401`. Why?**
The key is missing or wrong. The Test Runner and the Evaluator have different keys.

**Why does the same event come again?**
Your backend didn't answer `200` within 5 seconds. Answer first, and work afterwards.

**Can two runs be active at once?**
Yes, up to two for each team. Every event has its `run_id`, so keep the runs apart.

**Why do we see `R-1` again?**
A new Test Runner container starts counting from `R-1`, and the Evaluator has its own `R-1`. Don't mix old records with a new run.

**A bank rejected our freeze. What now?**
The result has a `reason`, and the API docs explain each one.

**Can we get the money back to the victim?**
No. Your part ends with the freeze. Returning the money is the banks' work.

### Judging and submission

**Do we get marks for the amount of money we save?**
No. Judges mark how your system works and why, in the areas of Section 12.

**Can we fix a bug after 4:00 PM?**
No. You may restart the deployed version, but not change it.

**Does the event API need `https`?**
No. Both `http` and `https` work, as long as we can reach the address from the internet.

---

***The clock is running. Good luck.***
