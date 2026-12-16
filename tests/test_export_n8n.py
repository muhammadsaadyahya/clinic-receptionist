import json

from scripts.export_n8n import clean


def test_export_has_no_credentials_numbers_or_test_messages():
    node = {"name": "Send message", "webhookId": "abc", "credentials": {"whatsAppApi": {"id": "x", "name": "y"}},
            "parameters": {"phoneNumberId": "=153870163265083", "textBody": "={{ $json.reply }}",
                           "documentId": {"mode": "list", "value": "MySheetId", "cachedResultUrl": "https://docs.google.com/x"}}}
    workflow = {"name": "w", "nodes": [node], "connections": {}, "pinData": {"Trigger": ["923001234567"]}, "shared": ["me"]}
    text = json.dumps(clean(workflow))
    assert "$json.reply" in text
    assert not any(word in text for word in ("credentials", "webhookId", "153870", "92300", "shared", "MySheetId", "docs.google"))
