"""Starts the real app, with Twilio's API host pointed at the local stand-in."""
import sys, logging, uvicorn
sys.path.insert(0, sys.argv[1])
from twilio.http.http_client import TwilioHttpClient
from twilio.rest import Client
from app.core.config import settings
from app.services import messaging, voice
class Local(TwilioHttpClient):
    def request(self, method, url, *a, **k):
        return super().request(method, url.replace("https://api.twilio.com", "http://127.0.0.1:9100"), *a, **k)
make = lambda: Client(settings.twilio_account_sid, settings.twilio_auth_token, http_client=Local())
messaging.get_twilio_client = voice.get_twilio_client = make
from app.main import app
logging.basicConfig(level=logging.INFO)
uvicorn.run(app, host="127.0.0.1", port=8000)
