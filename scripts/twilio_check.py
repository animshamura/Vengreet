"""Live Twilio check: sends ONE real SMS and places ONE real call to your own phone. Twilio charges apply.

    export TWILIO_ACCOUNT_SID=... TWILIO_AUTH_TOKEN=... TWILIO_SMS_FROM=+1... TWILIO_VOICE_FROM=+1...
    python scripts/twilio_check.py +YOURNUMBER [https://your-public-host]
"""
import os
import sys
import time
import urllib.request

from twilio.rest import Client

if len(sys.argv) < 2 or not sys.argv[1].startswith("+"):
    sys.exit(__doc__)
to, env = sys.argv[1], os.environ
client = Client(env["TWILIO_ACCOUNT_SID"], env["TWILIO_AUTH_TOKEN"])

if len(sys.argv) > 2:
    with urllib.request.urlopen(sys.argv[2].rstrip("/") + "/health", timeout=10) as r:
        print("Public URL reachable:", r.status)
if input(f"Send a real SMS and call to {to}? [y/N] ").lower() != "y":
    sys.exit("Cancelled")

sms = client.messages.create(to=to, from_=env["TWILIO_SMS_FROM"], body="Vengreet test message.")
call = client.calls.create(to=to, from_=env["TWILIO_VOICE_FROM"],
                           twiml="<Response><Say>This is an automated test call from Vengreet.</Say></Response>")
time.sleep(45)
m, c = client.messages(sms.sid).fetch(), client.calls(call.sid).fetch()
print("SMS:", m.status, m.error_message or "")
print("Call:", c.status)
