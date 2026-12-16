"""Send fake WhatsApp messages to the public webhook and check that none reaches the bot.

python scripts/check_fake_whatsapp.py https://YOUR-DOMAIN/webhook/ID/webhook
"""
import hashlib
import hmac
import json
import sqlite3
import ssl
import sys
import time
import uuid

import httpx


def fake_message(message_id):
    message = {"from": "920000000000", "id": message_id, "type": "text", "text": {"body": "hello"}}
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": "0"}, "messages": [message]}
    return json.dumps({"object": "whatsapp_business_account",
                       "entry": [{"id": "0", "changes": [{"field": "messages", "value": value}]}]}).encode()


def reached_bot(message_id):
    con = sqlite3.connect("file:data/clinic.db?mode=ro", uri=True)
    try:
        return con.execute("SELECT 1 FROM handled_messages WHERE message_id = ?", (message_id,)).fetchone() is not None
    finally:
        con.close()


def main(url):
    attempts = {
        "no signature": lambda body: {},
        "made-up signature": lambda body: {"X-Hub-Signature-256": "sha256=" + "0" * 64},
        "signed with a guessed secret": lambda body: {
            "X-Hub-Signature-256": "sha256=" + hmac.new(b"guess", body, hashlib.sha256).hexdigest()},
    }
    sent = {}
    for name, headers in attempts.items():
        sent[name] = f"fake-{uuid.uuid4().hex}"
        body = fake_message(sent[name])
        answer = httpx.post(url, content=body, headers={"Content-Type": "application/json", **headers(body)}, timeout=20,
                            verify=ssl.create_default_context())  # trust what this computer trusts
        print(f"{name}: webhook answered {answer.status_code}")
    time.sleep(8)
    failed = [name for name, message_id in sent.items() if reached_bot(message_id)]
    print("FAILED, reached the bot: " + ", ".join(failed) if failed else "PASSED: no fake message reached the bot")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main(sys.argv[1])
