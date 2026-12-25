"""End-to-end SMS and voice run against the live app + stand-in Twilio."""
import httpx, re, os, xml.etree.ElementTree as ET
from twilio.request_validator import RequestValidator

API, SIM = "http://127.0.0.1:8000/api/v1", "http://127.0.0.1:9100"
BASE, TOKEN = os.environ["TWILIO_WEBHOOK_BASE_URL"], os.environ["TWILIO_AUTH_TOKEN"]
PW = "Vengreet-Demo-2026!"
c = httpx.Client(trust_env=False, timeout=30)
FAILS = []

def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not ok: FAILS.append(name)

def login(email):
    r = c.post(f"{API}/auth/login", json={"email": email, "password": PW}); r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["access_token"]}

def hook(path, params, forged=False):
    sig = RequestValidator("wrong" if forged else TOKEN).compute_signature(BASE + path, params)
    return c.post("http://127.0.0.1:8000" + path, data=params, headers={"X-Twilio-Signature": sig})

def sim(kind, to): return [x for x in c.get(SIM).json() if x["kind"] == kind and x["To"] == to]

def sms_in(sender, body):
    return hook("/api/v1/webhooks/twilio/inbound?org_slug=acme",
                {"From": sender, "Body": body, "MessageSid": "SMin" + os.urandom(12).hex()})

def path(url): return url[len(BASE):]

def answer(call, speech=None):
    """Behave like Twilio on an answered call: fetch TwiML, then post speech or end the call."""
    r = hook(path(call["Url"]), {"CallSid": call["sid"]}); r.raise_for_status()
    gather = ET.fromstring(r.text).find("Gather")
    if speech:
        hook(path(gather.get("action")), {"CallSid": call["sid"], "SpeechResult": speech}).raise_for_status()
    hook(path(call["StatusCallback"]), {"CallSid": call["sid"], "CallStatus": "completed"}).raise_for_status()
    return gather.find("Say").text

# ---- setup
su = login("admin@vengreet.example")
c.post(f"{API}/organizations", headers=su, json={"name": "Acme Property Services", "slug": "acme",
       "admin_email": "ops@acme.example", "admin_full_name": "Ayesha Rahman", "admin_password": PW}).raise_for_status()
h = login("ops@acme.example")
def post(p, **body):
    r = c.post(f"{API}{p}", headers=h, json=body)
    if r.status_code >= 400: raise SystemExit(f"{p} {r.status_code} {r.text}")
    return r.json()
c.put(f"{API}/automation/policy", headers=h, json={"auto_assign": True, "max_auto_budget_cents": 100000,
      "voice_enabled": True, "calling_hours_start": 0, "calling_hours_end": 24}).raise_for_status()
prop = post("/properties", address="14 Maple Court", city="Columbus", state="OH", postal_code="43004",
            property_type="single_family", occupancy_status="vacant")
V = {}
for name, cat, ch, n in [("Harbor Plumbing", "plumbing", "sms", 1), ("Rapid Rooter", "plumbing", "sms", 2),
                         ("Bright Spark", "electrical", "voice", 3), ("Volt Electric", "electrical", "voice", 4),
                         ("Key Masters", "locksmith", "voice", 5), ("Cool Air HVAC", "hvac", "sms", 6)]:
    v = post("/vendors", name=name, category=cat, preferred_channel=ch, phone=f"+1555010000{n}")
    V[v["id"]] = v

def task(title, cat, urgent=False, budget=50000):
    return post("/tasks", title=title, category=cat, property_id=prop["id"], budget_cents=budget,
                priority="urgent" if urgent else "normal", agent_managed=True)
def get(t): return c.get(f"{API}/tasks/{t['id']}", headers=h).json()
def offered(t):
    o = [o for o in get(t)["offers"] if o["status"] == "sent"]
    return V[o[0]["vendor_id"]] if o else None
def status(t): return get(t)["task"]["status"]

print("\n== SMS: offer, delivery receipt, accept, check-in, done")
a = task("Repair leaking kitchen sink", "plumbing"); v = offered(a)
m = sim("sms", v["phone"])[-1]
check("offer SMS reaches Twilio", "Reply YES" in m["Body"], v["name"])
r = hook("/api/v1/webhooks/twilio/message-status", {"MessageSid": m["sid"], "MessageStatus": "delivered"})
msgs = c.get(f"{API}/vendors/{v['id']}/messages", headers=h).json()["items"]
check("delivery receipt recorded", any(x["status"] == "delivered" for x in msgs), str(r.status_code))
sms_in(v["phone"], f"Yes, I can do it for $350. Ref: {a['id'][:8]}")
check("accept within budget auto-assigns", status(a) == "assigned", status(a))
post(f"/tasks/{a['id']}/checkin"); check("check-in SMS sent", "status check" in sim("sms", v["phone"])[-1]["Body"].lower())
sms_in(v["phone"], f"Started, 50% so far. Ref: {a['id'][:8]}"); check("progress reply", status(a) == "in_progress", status(a))
sms_in(v["phone"], f"All done. Ref: {a['id'][:8]}"); check("done reply waits for a person", status(a) == "pending_review", status(a))
post(f"/tasks/{a['id']}/complete"); check("staff completes", status(a) == "completed")

print("\n== SMS: decline, next vendor, over-budget quote, approval")
b = task("Replace water heater", "plumbing"); v1 = offered(b)
sms_in(v1["phone"], f"No, we are fully booked. Ref: {b['id'][:8]}"); v2 = offered(b)
check("decline moves to next vendor", bool(v2) and v2["id"] != v1["id"], f"{v1['name']} -> {v2 and v2['name']}")
sms_in(v2["phone"], f"Yes, $900. Ref: {b['id'][:8]}")
check("over-budget quote needs approval", status(b) == "pending_approval", status(b))
off = [o for o in get(b)["offers"] if o["status"] == "accepted"][0]
post(f"/tasks/{b['id']}/approve", offer_id=off["id"]); check("manual approval assigns", status(b) == "assigned")

print("\n== Voice: answered call")
d = task("Restore power to panel", "electrical", urgent=True); v = offered(d)
call = sim("call", v["phone"])[-1]
check("urgent task places a call", True, v["name"])
check("async answering-machine detection requested", call.get("AsyncAmd") == "true")
said = answer(call, f"Yes I can do it for 200 dollars, reference {d['id'][:8]}")
check("call opens with AI disclosure", "automated AI assistant" in said)
check("spoken yes assigns", status(d) == "assigned", status(d))
print("   spoken script:", said)

print("\n== Voice: no answer, then voicemail")
e = task("Fix sparking outlet", "electrical", urgent=True); v1 = offered(e)
call = sim("call", v1["phone"])[-1]
hook(path(call["StatusCallback"]), {"CallSid": call["sid"], "CallStatus": "no-answer"}).raise_for_status()
v2 = offered(e); check("no-answer moves to next vendor", bool(v2) and v2["id"] != v1["id"])
call = sim("call", v2["phone"])[-1]
hook(path(call["AsyncAmdStatusCallback"]), {"CallSid": call["sid"], "AnsweredBy": "machine_start"}).raise_for_status()
g = get(e)
check("voicemail flags a person", offered(e) is None and bool(g["task"]["attention_reason"]), g["task"]["attention_reason"])

print("\n== Voice: picks up, says nothing")
f = task("Rekey front door", "locksmith", urgent=True); v = offered(f)
answer(sim("call", v["phone"])[-1])
calls = c.get(f"{API}/calls", headers=h).json()["items"]
st = [x for x in calls if x["task_id"] == f["id"]][0]["status"]
check("silent call is closed", st != "placed" and offered(f) is None, f"call={st}")

print("\n== Opt-outs and security")
g_ = task("Service furnace", "hvac"); v = offered(g_)
sms_in(v["phone"], "STOP")
r = c.get(f"{API}/vendors/{v['id']}", headers=h).json()
check("STOP opts vendor out of SMS", "sms" in r["opted_out_channels"])
d2 = task("Replace hallway lights", "electrical", urgent=True); v = offered(d2)
answer(sim("call", v["phone"])[-1], "Please stop calling me")
r = c.get(f"{API}/vendors/{v['id']}", headers=h).json()
check("'stop calling' opts vendor out of voice", "voice" in r["opted_out_channels"])
r = hook("/api/v1/webhooks/twilio/inbound?org_slug=acme", {"From": "+15550100001", "Body": "yes", "MessageSid": "SMx"}, forged=True)
check("forged signature rejected", r.status_code == 401, str(r.status_code))
check("audit chain verifies", c.get(f"{API}/audit-logs/verify", headers=h).json().get("valid", False) is True,
      str(c.get(f"{API}/audit-logs/verify", headers=h).json()))
L = c.get(SIM).json()
print(f"\nStand-in Twilio received {sum(x['kind']=='sms' for x in L)} SMS and {sum(x['kind']=='call' for x in L)} calls")
print("FAILED:", FAILS or "none")
