"""Records the demo video and screenshots against the real app + stand-in Twilio.
Needs: empty migrated DB with super admin, fake_twilio.py, run_backend.py, `npm run dev`,
plus playwright, httpx, twilio, ffmpeg and espeak-ng."""
import html, os, subprocess, tempfile, time, wave, xml.etree.ElementTree as ET
import httpx
from pathlib import Path
from playwright.sync_api import sync_playwright
from twilio.request_validator import RequestValidator

ROOT = Path(__file__).resolve().parent.parent
SHOTS, DEMO = ROOT / "docs/screenshots", ROOT / "docs/demo"
WEB, API, SIM = "http://localhost:5173", "http://127.0.0.1:8000", "http://127.0.0.1:9100"
BASE, TOKEN = os.environ["TWILIO_WEBHOOK_BASE_URL"], os.environ["TWILIO_AUTH_TOKEN"]
PW = "Vengreet-Demo-2026!"
TMP = Path(tempfile.mkdtemp())
c = httpx.Client(trust_env=False, timeout=30, base_url=API)

def login(email):
    r = c.post("/api/v1/auth/login", json={"email": email, "password": PW}); r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["access_token"]}
def hook(path, params):
    sig = RequestValidator(TOKEN).compute_signature(BASE + path, params)
    r = c.post(path, data=params, headers={"X-Twilio-Signature": sig}); r.raise_for_status(); return r

# seed
c.post("/api/v1/organizations", headers=login("admin@vengreet.example"), json={"name": "Acme Property Services",
    "slug": "acme", "admin_email": "ops@acme.example", "admin_full_name": "Ayesha Rahman", "admin_password": PW}).raise_for_status()
h = login("ops@acme.example")
c.put("/api/v1/automation/policy", headers=h, json={"voice_enabled": True, "calling_hours_start": 0,
    "calling_hours_end": 24}).raise_for_status()
for n, (name, cat, ch) in enumerate([("Harbor Plumbing", "plumbing", "sms"), ("Rapid Rooter", "plumbing", "sms"),
        ("Bright Spark", "electrical", "voice"), ("Volt Electric", "electrical", "voice")], 1):
    c.post("/api/v1/vendors", headers=h, json={"name": name, "category": cat, "preferred_channel": ch,
        "phone": f"+1555010000{n}"}).raise_for_status()

def task_by(title):
    t = [t for t in c.get("/api/v1/tasks", headers=h).json()["items"] if t["title"] == title][0]
    return c.get(f"/api/v1/tasks/{t['id']}", headers=h).json()

CSS = """<style>body{margin:0;height:100vh;display:flex;gap:56px;align-items:center;justify-content:center;
background:#10231d;color:#f4efe4;font:18px system-ui,sans-serif}.side{width:400px}h1{font-size:34px;margin:0 0 14px}
.tag{color:#d2a85f;font-size:13px;letter-spacing:2px}.phone{width:390px;height:640px;box-sizing:border-box;
border:10px solid #000;border-radius:44px;background:#fff;color:#111;padding:22px 16px;display:flex;flex-direction:column;gap:12px}
.who{text-align:center;font-weight:700;border-bottom:1px solid #ddd;padding-bottom:10px}
.b{white-space:pre-wrap;border-radius:18px;padding:11px 14px;max-width:86%;font-size:15px;line-height:1.35;background:#e9e9eb}
.me{align-self:flex-end;background:#1f7a4d;color:#fff}</style>"""

def screen(page, heading, note, who, bubbles):
    b = "".join(f'<div class="b {"me" if m else ""}">{html.escape(t)}</div>' for m, t in bubbles)
    page.set_content(f'{CSS}<div class="side"><div class="tag">SIMULATED VENDOR PHONE</div><h1>{heading}</h1>'
                     f'<p>{note}</p></div><div class="phone"><div class="who">{who}</div>{b}</div>')

def speak(text, voice, speed, clips, t0, page):
    f = TMP / f"{len(clips)}.wav"
    subprocess.run(["espeak-ng", "-v", voice, "-s", str(speed), "-w", str(f), text], check=True)
    with wave.open(str(f)) as w: dur = w.getnframes() / w.getframerate()
    clips.append((time.monotonic() - t0, f)); page.wait_for_timeout(int(dur * 1000) + 500)

def shot(page, name): page.screenshot(path=str(SHOTS / f"{name}.png"))
def pause(page, s=1.8): page.wait_for_timeout(int(s * 1000))
def nav(page, name): page.locator("nav button", has_text=name).click(); pause(page)
def console(page, name="Work Orders"):
    page.goto(WEB); page.locator("nav button").first.wait_for(); nav(page, name)

def button(page, name): page.get_by_role("button", name=name, exact=True).first.click(); pause(page)

def new_order(page, title, desc, category, priority, budget):
    nav(page, "Work Orders"); page.get_by_role("button", name="+ Create work order").click()
    page.locator("[name=title]").press_sequentially(title, delay=30)
    page.locator("[name=description]").press_sequentially(desc, delay=15)
    page.locator("[name=property_id]").select_option(index=1)
    page.locator("[name=category]").select_option(category)
    page.locator("[name=priority]").select_option(priority)
    page.locator("[name=budget]").press_sequentially(budget, delay=60); pause(page, 1)

def reopen(page, title):
    page.goto(WEB); page.locator("nav button").first.wait_for(); nav(page, "Work Orders"); button(page, title)

def show(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed(); pause(page, 1.5)

for d in (SHOTS, DEMO): d.mkdir(parents=True, exist_ok=True)
for old in SHOTS.glob("*.png"): old.unlink()
clips = []
with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1280, "height": 720}, record_video_dir=str(TMP),
                         record_video_size={"width": 1280, "height": 720})
    page = ctx.new_page(); t0 = time.monotonic()
    page.goto(WEB); pause(page); shot(page, "01-login")
    page.locator("input[type=email]").press_sequentially("ops@acme.example", delay=40)
    page.locator("input[type=password]").press_sequentially(PW, delay=25)
    page.locator(".login-submit").click(); page.locator("nav button").first.wait_for(); pause(page)
    nav(page, "Properties"); page.get_by_role("button", name="+ Add property").click()
    for k, v in [("address", "14 Maple Court"), ("city", "Columbus"), ("state", "OH"), ("postal_code", "43004")]:
        page.locator(f"[name={k}]").press_sequentially(v, delay=40)
    page.locator("[name=occupancy_status]").select_option("vacant"); pause(page, 1); shot(page, "03-add-property")
    page.get_by_role("button", name="Save property").click(); pause(page); shot(page, "04-properties")
    nav(page, "Settings"); page.locator("[name=auto_assign]").check(); page.locator("[name=max_auto_budget_cents]").fill("500")
    pause(page, 1); shot(page, "13-settings"); button(page, "Save settings")
    nav(page, "Vendors"); shot(page, "05-vendors")

    # SMS: quote above budget, approved in the console
    title = "Repair leaking kitchen sink"
    new_order(page, title, "Fix leak under sink", "plumbing", "normal", "300"); shot(page, "06-new-work-order")
    button(page, "Dispatch agent")
    sms = [x for x in c.get(SIM).json() if x["kind"] == "sms"][-1]
    ref = task_by(title)["task"]["id"][:8]
    bubbles = [(False, sms["Body"])]
    screen(page, "The agent texts a vendor", "Outbound SMS, exactly as sent to the Twilio API.", "Acme Property Services", bubbles)
    pause(page, 4); shot(page, "07-sms-offer")
    reply = f"YES, I can do it for $350. Ref: {ref}"
    hook("/api/v1/webhooks/twilio/inbound?org_slug=acme", {"From": sms["To"], "Body": reply, "MessageSid": "SMin" + os.urandom(12).hex()})
    bubbles.append((True, reply))
    screen(page, "The vendor replies", "The quote is above the budget, so a person has to approve it.", "Acme Property Services", bubbles)
    pause(page, 4); shot(page, "08-sms-reply")
    reopen(page, title); show(page, ".timeline"); page.get_by_role("button", name="Approve").scroll_into_view_if_needed()
    pause(page, 2); shot(page, "09-sms-pending-approval"); button(page, "Approve")
    button(page, "Complete")
    nav(page, "Invoices"); page.locator("[name=task_id]").select_option(index=1)
    page.locator("[name=amount]").press_sequentially("350", delay=60); button(page, "Record invoice"); button(page, "Approve")
    page.locator("[name=payment_reference]").press_sequentially("BANK-1001", delay=40); button(page, "Mark paid"); shot(page, "14-invoices")

    # Voice: within budget, assigned automatically
    title = "Restore power to panel"
    new_order(page, title, "No power in unit", "electrical", "urgent", "500")
    button(page, "Dispatch agent")
    call = [x for x in c.get(SIM).json() if x["kind"] == "call"][-1]
    ref = task_by(title)["task"]["id"][:8]
    gather = ET.fromstring(hook(call["Url"][len(BASE):], {"CallSid": call["sid"]}).text).find("Gather")
    said = gather.find("Say").text
    note = "The script comes from the app's TwiML. Voices are synthesised for this demo."
    bubbles = [(False, said)]
    screen(page, "Urgent job: the agent calls", note, "📞 Call in progress", bubbles)
    pause(page, 0.5); shot(page, "10-voice-call"); speak(said, "en-us", 165, clips, t0, page)
    answer = "Yes, I can do it for 200 dollars."
    bubbles.append((True, answer))
    screen(page, "The vendor answers", note, "📞 Call in progress", bubbles); speak(answer, "en-gb+m3", 160, clips, t0, page)
    r = hook(gather.get("action")[len(BASE):], {"CallSid": call["sid"], "SpeechResult": answer})
    closing = " ".join(s.text for s in ET.fromstring(r.text).iter("Say")) if r.text.lstrip().startswith("<") else ""
    if closing:
        bubbles.append((False, closing)); screen(page, "The call wraps up", note, "📞 Call in progress", bubbles)
        shot(page, "11-voice-answer"); speak(closing, "en-us", 165, clips, t0, page)
    else:
        shot(page, "11-voice-answer"); pause(page, 1)
    hook(call["StatusCallback"][len(BASE):], {"CallSid": call["sid"], "CallStatus": "completed"})
    reopen(page, title); pause(page, 1); shot(page, "12-voice-result"); show(page, ".timeline")
    nav(page, "Messages"); page.locator("summary").last.click(); show(page, "details[open] p"); shot(page, "15-messages-calls")
    nav(page, "Alerts"); button(page, "Run monitoring now")
    nav(page, "Overview"); shot(page, "02-overview")
    print("statuses:", [(t["title"], t["status"]) for t in c.get("/api/v1/tasks", headers=h).json()["items"]])
    video = page.video.path(); ctx.close(); br.close()

inputs, filt = [], []
for i, (at, f) in enumerate(clips, 1):
    inputs += ["-i", str(f)]; filt.append(f"[{i}:a]adelay={int(at*1000)}:all=1[a{i}]")
filt.append("".join(f"[a{i}]" for i in range(1, len(clips)+1)) + f"amix=inputs={len(clips)}:normalize=0,apad[a]")
mp4 = str(DEMO / "vengreet-demo.mp4")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, *inputs, "-filter_complex", ";".join(filt),
    "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-c:a", "aac", "-shortest", mp4], check=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf",
    "fps=5,scale=800:-1,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer",
    str(DEMO / "vengreet-demo.gif")], check=True)
