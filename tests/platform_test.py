"""Uses the platform like a student would. It makes accounts, so only run it on a test copy, never on your live one.
Usage: python tests/platform_test.py     The test accounts are kept in test-output/accounts.json (not in Git)."""
import concurrent.futures as cf
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5679").replace("localhost", "127.0.0.1")   # with "localhost" Windows waits 2 seconds before every request
SAVED = Path(__file__).resolve().parent.parent / "test-output" / "accounts.json"
failed = []


def check(name, ok, info=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"   {str(info)[:260]}" if info or not ok else ""), flush=True)
    if not ok:
        failed.append(name)


class Browser:
    def __init__(self):
        self.cookie, self.id = "", str(uuid.uuid4())

    def send(self, path, data=None, headers=None, raw=None, method=None):
        body = raw if raw is not None else json.dumps(data).encode() if data is not None else None
        h = {"browser-id": self.id, **({"content-type": "application/json"} if data is not None else {}), **(headers or {})}
        if self.cookie:
            h["cookie"] = "n8n-auth=" + self.cookie
        try:
            r = urllib.request.urlopen(urllib.request.Request(BASE + path, body, h, method=method), timeout=170)
        except urllib.error.HTTPError as e:
            r = e
        for c in r.headers.get_all("set-cookie") or []:
            if c.startswith("n8n-auth="):
                self.cookie = c.split(";")[0].split("=", 1)[1]
        body = r.read()
        kind = r.headers.get("content-type", "")
        return r.status, json.loads(body) if "json" in kind and body else body, kind


def form(**fields):
    b, out = uuid.uuid4().hex, b""
    for k, v in fields.items():
        extra = '; filename="voice.wav"\r\nContent-Type: audio/wav' if isinstance(v, bytes) else ""
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"{extra}\r\n\r\n'.encode() + (v if isinstance(v, bytes) else v.encode()) + b"\r\n"
    return {"raw": out + f"--{b}--\r\n".encode(), "headers": {"content-type": f"multipart/form-data; boundary={b}"}}


def account(first, last):
    return {"first": first, "last": last, "email": f"{first.lower()}.{secrets.token_hex(3)}@example.com", "password": "T1" + secrets.token_urlsafe(12)}


saved = json.loads(SAVED.read_text()) if SAVED.exists() else {}
owner = Browser()
if "owner" not in saved:
    saved["owner"] = account("Olivia", "Owner")
    o = saved["owner"]
    SAVED.parent.mkdir(exist_ok=True)
    SAVED.write_text(json.dumps(saved, indent=1))
    s, r, _ = owner.send("/rest/owner/setup", {"email": o["email"], "firstName": o["first"], "lastName": o["last"], "password": o["password"]})
    check("first owner account of the test n8n", s == 200, r if s != 200 else "")
o = saved["owner"]
s, me, _ = owner.send("/class/api/login", {"email": o["email"], "password": o["password"]})
check("owner signs in on the dashboard", s == 200 and me.get("owner"), me if s != 200 else "")
s, admin, _ = owner.send("/class/api/admin", {"open": True, "approve": False})
check("owner opens sign-up", s == 200 and admin.get("open"), admin if s != 200 else "")
code = admin["code"]

sara, data = Browser(), account("Sara", "Test")
s, r, _ = sara.send("/class/api/join", {**data, "code": "wrong-code"})
check("a wrong class code is refused", s == 403, r["error"]["message"])
s, r, _ = sara.send("/class/api/join", {**data, "code": code, "password": "weakpassword"})
check("a weak password is refused", s == 400, r["error"]["message"])
t = time.time()
s, me, _ = sara.send("/class/api/join", {**data, "code": code})
check("Sara joins", s == 200, me if s != 200 else f"{time.time() - t:.1f}s")
saved["sara"] = data
SAVED.write_text(json.dumps(saved, indent=1))
w = me["workflow"]
check("her workflow is there and published", w and w["published"] and w["input"] and w["output"], w)
s, r, _ = sara.send("/rest/login")
check("the same sign-in works in n8n itself", s == 200 and r["data"]["email"] == data["email"])
s, r, _ = sara.send("/class/api/join", {**data, "code": code})
check("the same email cannot join twice", s in (400, 409), r["error"]["message"])

time.sleep(3)   # n8n needs a moment after publishing
s, r, _ = sara.send("/webhook/" + w["input"], **form(sessionId="t1", text="What is the capital of Morocco?"))
check("text in, text out", s == 200 and "rabat" in str(r).lower(), r)
s, sound, kind = sara.send("/webhook/" + w["output"], **form(text="What colour is the sky on a sunny day?"))
check("text in, voice out", s == 200 and kind.startswith("audio") and len(sound) > 8000, f"{kind} {len(sound)} bytes")
s, r, _ = sara.send("/webhook/" + w["input"], **form(sessionId="t1", audio=sound))
check("voice in, text out", s == 200 and "sky" in str(r).lower() and "blue" in str(r).lower(), r)

# What a student does in n8n: change the instructions, publish, and hear the difference
wf = sara.send("/rest/workflows/" + w["id"])[1]["data"]
next(n for n in wf["nodes"] if n["name"] == "Brain")["parameters"]["options"]["systemMessage"] = "You work in the bakery Zitouna. Always say the word Zitouna in your answer."
s, r, _ = sara.send("/rest/workflows/" + w["id"], {"nodes": wf["nodes"], "connections": wf["connections"], "versionId": wf["versionId"]}, method="PATCH")
check("a change in n8n is saved", s == 200, r if s != 200 else "")
check("the dashboard says it is not published yet", sara.send("/class/api/me")[1]["workflow"]["unpublished_changes"])
s, r, _ = sara.send(f"/rest/workflows/{w['id']}/activate", {"versionId": r["data"]["versionId"]})
check("published, and the note is gone", s == 200 and not sara.send("/class/api/me")[1]["workflow"]["unpublished_changes"], r if s != 200 else "")
s, r, _ = sara.send("/webhook/" + w["input"], **form(sessionId="t2", text="Where do you work?"))
check("the assistant follows the new instructions", s == 200 and "zitouna" in str(r).lower(), r)

key = {"authorization": "Bearer " + me["key"]}
s, r, _ = sara.send("/v1/chat/completions", {"messages": [{"role": "user", "content": "Say hello"}]}, key)
check("the API works with her key", s == 200, r["choices"][0]["message"]["content"] if s == 200 else r)
s, r, _ = sara.send("/v1/chat/completions", {"messages": []}, {"authorization": "Bearer sk-class-wrong"})
check("a wrong key is refused", s == 401)

omar = Browser()
s, other, _ = omar.send("/class/api/join", {**account("Omar", "Test"), "code": code})
check("Omar joins", s == 200, other if s != 200 else "")
s, _, _ = omar.send("/rest/workflows/" + w["id"])
check("Omar cannot open Sara's workflow", s in (403, 404), s)
s, _, _ = omar.send("/class/api/admin")
check("Omar cannot open the owner page", s == 403, s)
s, _, _ = Browser().send("/class/api/me")
check("a visitor without account sees nothing", s == 401)
check("different webhooks and keys", other["workflow"]["input"] != w["input"] and other["key"] != me["key"])

t = time.time()
with cf.ThreadPoolExecutor(8) as pool:
    jobs = [pool.submit(Browser().send, "/webhook/" + (w if i % 2 else other["workflow"])["input"], **form(sessionId=f"p{i}", text=f"What is {i} plus {i}?")) for i in range(8)]
    time.sleep(1.5)
    waiting = sara.send("/class/api/ai")[1]
    answers = [j.result() for j in jobs]
check("8 people at the same time all get an answer", all(a[0] == 200 and a[1].get("reply") for a in answers), f"{time.time() - t:.0f}s, {waiting['waiting']} were waiting")

# The owner decides who gets in
owner.send("/class/api/admin", {"approve": True})
check("with approval on, nobody joins directly", Browser().send("/class/api/join", {**account("Direct", "Test"), "code": code})[0] == 403)
nora, ask = Browser(), account("Nora", "Test")
person = {k: ask[k] for k in ("first", "last", "email")}
check("asking needs the class code", Browser().send("/class/api/ask", {**person, "code": "wrong-code"})[0] == 403)
s, r, _ = nora.send("/class/api/ask", {**person, "code": code})
token = r.get("token")
check("Nora asks to join", s == 200 and token, r if s != 200 else "")
state = lambda: nora.send("/class/api/ask/state", {"token": token})[1]["state"]
s, r, _ = nora.send("/class/api/ask/finish", {"token": token, "password": ask["password"]})
check("she cannot get in before the owner says yes", state() == "waiting" and s == 403, r["error"]["message"])
row = next(x for x in owner.send("/class/api/admin")[1]["requests"] if x["email"] == ask["email"])
check("a student cannot let people in", omar.send("/class/api/admin/request", {"id": row["id"], "let_in": True})[0] == 403)
owner.send("/class/api/admin/request", {"id": row["id"], "let_in": False})
check("refused means refused, also when asking again", state() == "refused" and nora.send("/class/api/ask", {**person, "code": code})[0] == 409)
owner.send("/class/api/admin/request", {"id": row["id"], "let_in": True})
s, r, _ = nora.send("/class/api/ask/finish", {"token": token, "password": ask["password"]})
check("let in: she chooses a password and is ready", s == 200 and r["workflow"]["published"], r if s != 200 else "")
check("the same request works only once", Browser().send("/class/api/ask/finish", {"token": token, "password": ask["password"]})[0] == 403)
saved["nora"] = ask
SAVED.write_text(json.dumps(saved, indent=1))

# Sleep mode, built like the documentation says: a Switch and two Respond to Webhook nodes
nw = r["workflow"]
check("the starter has no sleep mode", nw["sleep"] is False)
wf = nora.send("/rest/workflows/" + nw["id"])[1]["data"]
condition = lambda left, right, operation: {"id": str(uuid.uuid4()), "leftValue": left, "rightValue": right, "operator": {"type": "string", "operation": operation}}
rule = lambda *c: {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 3}, "combinator": "and", "conditions": list(c)}}
respond = lambda name, y, body: {"id": str(uuid.uuid4()), "name": name, "type": "n8n-nodes-base.respondToWebhook", "typeVersion": 1.5, "position": [1000, y],
                                 "parameters": {"respondWith": "json", "responseBody": "=" + body, "options": {}}}
wf["nodes"] += [
    {"id": str(uuid.uuid4()), "name": "Switch", "type": "n8n-nodes-base.switch", "typeVersion": 3.4, "position": [770, 60], "parameters": {
        "rules": {"values": [rule(condition("={{ $json.plain }}", "hey assistant", "contains")),
                             rule(condition("={{ $('Input webhook').first().json.body.asleep }}", "yes", "equals")),
                             rule(condition("={{ $json.plain }}", "go to sleep", "contains"))]}, "options": {"fallbackOutput": "extra"}}},
    respond("Stay quiet", -300, "{{ { heard: $json.question, asleep: true } }}"),
    respond("Good night", -450, '{{ { heard: $json.question, reply: "Good night. Say hey assistant to wake me up.", asleep: true } }}')]
go = lambda name: [{"node": name, "type": "main", "index": 0}]
wf["connections"]["Question"] = {"main": [go("Switch")]}
wf["connections"]["Switch"] = {"main": [go("Brain"), go("Stay quiet"), go("Good night"), go("Brain")]}
s, r, _ = nora.send("/rest/workflows/" + nw["id"], {"nodes": wf["nodes"], "connections": wf["connections"], "versionId": wf["versionId"]}, method="PATCH")
s, r, _ = nora.send(f"/rest/workflows/{nw['id']}/activate", {"versionId": r["data"]["versionId"]})
check("the dashboard notices the new sleep mode", s == 200 and nora.send("/class/api/me")[1]["workflow"]["sleep"], r if s != 200 else "")
say = lambda text, asleep: nora.send("/webhook/" + nw["input"], **form(sessionId="s", text=text, asleep=asleep))[1]
r = say("Please go to sleep.", "no")
check("go to sleep", r.get("asleep") is True and "night" in r.get("reply", ""), r)
r = say("What time do you open?", "yes")
check("asleep: it stays quiet", r.get("asleep") is True and "reply" not in r, r)
r = say("Hey, Assistant! What is two plus three?", "yes")
check("hey assistant wakes it up", r.get("reply") and not r.get("asleep") and re.search("five|5", r["reply"], re.I), r)
owner.send("/class/api/admin", {"approve": False})

ids = {x["email"]: x["id"] for x in owner.send("/class/api/admin")[1]["students"]}
owner.send("/class/api/admin/block", {"id": ids[data["email"]], "blocked": True})
check("a blocked student gets no AI", sara.send("/v1/models", headers=key)[0] == 403)
owner.send("/class/api/admin/block", {"id": ids[data["email"]], "blocked": False})
owner.send("/class/api/admin", {"ai": False})
check("pausing the AI stops everybody", sara.send("/v1/models", headers=key)[0] == 503)
owner.send("/class/api/admin", {"ai": True})
owner.send("/class/api/admin", {"open": False})
check("closed sign-up refuses new people", Browser().send("/class/api/join", {**account("Late", "Test"), "code": code})[0] == 403)
owner.send("/class/api/admin", {"open": True, "approve": True})

sara.send(f"/rest/workflows/{w['id']}/archive", {})
gone = sara.send("/class/api/me")[1]["workflow"]
fresh = sara.send("/class/api/workflow", {})[1].get("workflow")
check("a removed workflow is noticed and can be replaced", gone is None and fresh and fresh["id"] != w["id"], (gone, fresh))
text = json.dumps(sara.send("/rest/workflows/" + fresh["id"])[1]) if fresh else ""
check("the workflow file does not contain the key", me["key"] not in text and "sk-class" not in text)
print(f"\n{len(failed)} failed" + (f": {failed}" if failed else ""))
sys.exit(bool(failed))
