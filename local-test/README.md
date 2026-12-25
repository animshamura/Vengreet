# Test SMS and voice locally, without a Twilio account

`fake_twilio.py` stands in for Twilio's API. No phone is texted or called.
`scenario.py` creates sample data and runs 20 SMS and voice checks. It needs an empty database.

Requires Python 3.12+. Run from the project root.

One-time setup (macOS / Linux; on Windows use WSL):

    python3 -m venv .venv && . .venv/bin/activate
    pip install -r backend/requirements-dev.txt
    export DATABASE_URL="sqlite:///$PWD/local-test/demo.db"
    export TWILIO_ACCOUNT_SID=AC00000000000000000000000000000000 TWILIO_AUTH_TOKEN=local-test-token
    export TWILIO_SMS_FROM=+15550000001 TWILIO_VOICE_FROM=+15550000002
    export TWILIO_WEBHOOK_BASE_URL=https://vengreet.local.test NO_PROXY=127.0.0.1,localhost
    (cd backend && alembic upgrade head)
    SUPERADMIN_PASSWORD='Vengreet-Demo-2026!' python scripts/create_superadmin.py admin@vengreet.example "Platform Admin"

Start both servers, then run the checks:

    python local-test/fake_twilio.py &
    python local-test/run_backend.py backend &
    python local-test/scenario.py

Web console (in another terminal): `cd frontend && npm install && npm run dev`, then open
http://localhost:5173 and sign in as `ops@acme.example` / `Vengreet-Demo-2026!`.

These are throwaway test credentials. Do not use them on a real deployment.
