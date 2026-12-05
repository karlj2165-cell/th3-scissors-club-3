TH3 SCISSORS CLUB — UPDATED STARTER PROJECT

Includes:
- Guest join with name and unique username
- Public real-time chat
- One-to-one private messages to an online guest
- Online guest list
- Developer login named dev AC, guest removal
- Starter limit of 5,000 connected guest records per process

WINDOWS / VS CODE
1. Extract this ZIP.
2. Open the extracted folder in VS Code.
3. In Terminal > New Terminal, run:
   py -m venv .venv
4. Install packages (no activation needed):
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
5. Copy environment file:
   Copy-Item .env.example .env
6. Open .env and replace SECRET_KEY and DEV_PASSWORD with private values.
7. Start:
   .\.venv\Scripts\python.exe app.py
8. Open http://127.0.0.1:5000

IMPORTANT LIMITATIONS
This is a development starter, not a production-ready public service.
The guest list, public history, private messages, and block list are stored in memory
and are cleared when the server restarts. Private messages are routed only to the
sender and intended recipient while connected, but this starter does not provide
persistent private inboxes, end-to-end encryption, or durable delivery to offline users.
The 5,000 setting is a per-process application limit, not a promise that the machine
or host can support 5,000 simultaneous connections. Load-test and use a production
WebSocket-capable deployment with a database, shared Socket.IO message queue,
rate limiting, moderation/report review, privacy policy, and secure authentication
before inviting the public. Do not use Flask's development server for production.