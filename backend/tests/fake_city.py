"""A very small Byte City with a clock that the test moves. It has the bad habits we saw in the real one."""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import httpx

START = datetime.fromisoformat("2027-01-01T23:00:00+06:00")
TAKES = {"ASK_CALLER": 5, "REQUEST_FREEZE": 6, "CONFIRM_FREEZE": 3, "RELEASE_FREEZE": 2, "ESCALATE": 8}
Json = dict[str, Any]


def error(status: int, code: str) -> httpx.Response:
    return httpx.Response(status, json={"error": code, "message": code})


class FakeCity:
    def __init__(self) -> None:
        self.now = START
        self.events: list[Json] = []
        self.cases: dict[str, Json] = {}
        self.actions: list[Json] = []
        self.freezes: dict[str, Json] = {}
        self.replies: dict[str, str] = {}
        self.transfers: dict[str, Json] = {}
        self.later: list[tuple[datetime, Callable[[], object]]] = []
        self.answers: dict[str, Json] = {"HOW_IT_HAPPENED": {"status": "AVAILABLE", "text": "They tricked me."}}
        self.trouble: list[str] = []  # for the next freeze requests: "down", "ghost" (worked) or "lost" (did not)
        self.lasts = 20
        self.kind = "PERMANENT"
        self.refuse: Callable[[Json], str | None] = lambda request: None

    # --- what happens in the city ---

    def emit(self, kind: str, **more: Any) -> Json:
        event = {"run_id": "R-1", "n": len(self.events) + 1, "kind": kind, "at": self.now.isoformat(), **more}
        self.events.append(event)
        return event

    def begin(self, minutes: int = 60) -> None:
        self.emit("BANK_JOINED", bank="NEON", name="Neon Bank", token="token-1")
        end = START + timedelta(minutes=minutes)
        times = {"starts_at": START.isoformat(), "ends_at": end.isoformat(), "seconds_per_minute": 9}
        self.emit("RUN_STARTED", **times)
        self.later.append((end, lambda: self.emit("RUN_ENDED")))

    def message(self, number: int, ref: str | None, to: str = "NB-2", bank: str = "NEON", amount: int = 20_000) -> None:
        if ref:
            self.transfers[ref] = {
                "ref": ref, "at": self.now.isoformat(), "amount": amount, "memo": "", "from_account": f"BC-{number}",
                "from_bank": "BCB", "to_account": to, "to_bank": bank,
            }  # fmt: skip
        customer = {"id": f"C-{number}", "name": "Somebody", "accounts": [f"BC-{number}"]}
        self.emit(
            "MESSAGE", id=f"MSG-{number}", bank="BCB", customer=customer, text="help", transfer_ref=ref, attachments=[]
        )

    def pass_minute(self) -> None:
        self.now += timedelta(minutes=1)
        for item in sorted((i for i in self.later if i[0] <= self.now), key=lambda i: i[0]):
            self.later.remove(item)
            item[1]()

    def sent(self, kind: str) -> list[Json]:
        return [a["request"] for a in self.actions if a["request"]["type"] == kind]

    # --- the API ---

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/v1/runs/R-1").strip("/").split("/")
        body = json.loads(request.content) if request.content else {}
        match request.method, path:
            case "GET", [""]:
                return httpx.Response(200, json={"at": self.now.isoformat()})
            case "GET", ["inbox"]:
                after = int(request.url.params["after"])
                return httpx.Response(200, json={"events": [e for e in self.events if e["n"] > after]})
            case "GET", ["transfers", ref]:
                found = self.transfers.get(ref)
                return httpx.Response(200, json=found) if found else error(404, "TRANSFER_NOT_FOUND")
            case "GET", ["accounts", account]:
                record = {"view": "LIMITED", "account_id": account, "bank": "NEON", "type": "X"}
                return httpx.Response(200, json=record | {"opened": "2024-01-01", "monthly": []})
            case "GET", ["freezes", freeze]:
                return httpx.Response(200, json={k: v for k, v in self.freezes[freeze].items() if k != "ends"})
            case "POST", ["banks", _, "connect"]:
                return httpx.Response(200, json={"connected": True})
            case "POST", ["messages", message, "reply"]:
                self.replies[message] = body["message"]
                return httpx.Response(200, json={"message_id": message})
            case "POST", ["cases"]:
                case_id = f"K-{len(self.cases) + 1}"
                self.cases[case_id] = {"messages": body["message_ids"], "closed": None}
                return httpx.Response(201, json={"case_id": case_id})
            case "POST", ["cases", case_id, "close"]:
                self.cases[case_id]["closed"] = body
                return httpx.Response(200, json={})
            case "POST", ["cases", case_id, "messages"]:
                self.cases[case_id]["messages"].append(body["message_id"])
                return httpx.Response(200, json={})
            case "POST", ["cases", case_id, "actions"]:
                return self._act(case_id, body)
        raise AssertionError(f"unexpected {request.method} {request.url}")

    def _act(self, case_id: str, request: Json) -> httpx.Response:
        if self.cases[case_id]["closed"] and request["type"] != "CONFIRM_FREEZE":
            return error(409, "CASE_CLOSED")
        trouble = self.trouble.pop(0) if self.trouble and request["type"] == "REQUEST_FREEZE" else None
        if trouble == "down":
            return error(503, "BANK_UNAVAILABLE")
        if trouble == "lost":
            return error(504, "BANK_TIMEOUT")
        action: Json = {
            "id": f"A-{len(self.actions) + 1}", "case": case_id, "request": request, "sent_at": self.now.isoformat(),
            "result": None, "ghost": trouble == "ghost",
        }  # fmt: skip
        self.actions.append(action)
        ready_at = self.now + timedelta(minutes=TAKES.get(request["type"], 1))
        self.later.append((ready_at, lambda: self._finish(action)))
        if trouble == "ghost":
            return error(504, "BANK_TIMEOUT")
        return httpx.Response(202, json={"action_id": action["id"], "ready_at": ready_at.isoformat()})

    def _finish(self, action: Json) -> None:
        action["result"] = self._result(action["request"], action)
        if not action["ghost"]:
            self.emit("ACTION_RESULT", action_id=action["id"], result=action["result"])

    def _result(self, request: Json, action: Json) -> Json:
        if reason := self.refuse(request):
            return {"status": "REJECTED", "reason": reason}
        match request["type"]:
            case "ASK_CALLER":
                answer = self.answers.get(request["info"], {"status": "NONE"})
                extra = {"evidence_id": f"ST-{action['id']}", "attachments": []}
                return answer | extra if answer["status"] == "AVAILABLE" else answer
            case "REQUEST_FREEZE":
                return self._freeze(request)
            case "CONFIRM_FREEZE":
                self.freezes[request["freeze_id"]] |= {"kind": "PERMANENT", "status": "ACTIVE"}
                return {"status": "ACCEPTED", "freeze_id": request["freeze_id"], "kind": "PERMANENT"}
            case "ESCALATE":
                return {"status": "APPROVED", "evidence_id": "AP-1", "amount": request["amount"]}
            case "WATCH_ACCOUNT":
                return {"ends_at": (self.now + timedelta(minutes=request["minutes"])).isoformat()}
            case "LIST_REQUESTS":
                return {"requests": [self._listed(a) for a in self.actions if a["request"]["type"] == "REQUEST_FREEZE"]}
        raise AssertionError(request)

    def _freeze(self, request: Json) -> Json:
        account = request["account_id"]
        live = [f for f in self.freezes.values() if f["account_id"] == account and f["status"] == "ACTIVE"]
        old = next((f for f in live if f["kind"] == "TEMPORARY"), None)
        freeze = old or {
            "freeze_id": f"FZ-{len(self.freezes) + 1}", "account_id": account, "amount": request["amount"],
            "kind": self.kind, "basis": request["basis"], "status": "ACTIVE",
        }  # fmt: skip
        self.freezes[freeze["freeze_id"]] = freeze
        if self.kind == "TEMPORARY":
            freeze["ends"] = self.now + timedelta(minutes=self.lasts)
            self.later.append((freeze["ends"], lambda: self._lapse(freeze)))
        return {"status": "ACCEPTED", "freeze_id": freeze["freeze_id"], "kind": freeze["kind"], "renewed": bool(old)}

    def _lapse(self, freeze: Json) -> None:
        if freeze["kind"] == "TEMPORARY" and freeze["ends"] <= self.now:
            freeze["status"] = "LAPSED"
            self.emit("FREEZE_LAPSED", **{k: freeze[k] for k in ("freeze_id", "account_id", "amount")})

    def _listed(self, action: Json) -> Json:
        request = {k: action["request"][k] for k in ("account_id", "amount", "basis")}
        return {"sent_at": action["sent_at"], **request, **(action["result"] or {"status": "PENDING"})}
