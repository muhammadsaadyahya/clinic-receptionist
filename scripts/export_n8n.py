"""Save the n8n workflows in n8n/ without secrets or phone numbers: .venv\\Scripts\\python.exe -m scripts.export_n8n

Import them in n8n, then choose your own credentials in each node.
"""
import json
import re
import subprocess
from pathlib import Path

FOLDER = Path(__file__).parent.parent / "n8n"
SKIP = {"Clinic test"}  # only used while learning
KEEP = ("name", "nodes", "connections", "settings")  # leaves out pinned test messages, owner and ids
LONG_NUMBER = re.compile(r"\d{9,}")  # phone numbers and Meta ids
COMMAND = "n8n export:workflow --all --output=/tmp/export.json >/dev/null && cat /tmp/export.json; rm -f /tmp/export.json"


def clean(workflow: dict) -> dict:
    result = {key: workflow[key] for key in KEEP if key in workflow}
    for node in result["nodes"]:
        node.pop("credentials", None)
        node.pop("webhookId", None)
        for field in ("documentId", "sheetName"):  # my own Google Sheet and its link
            if field in node["parameters"]:
                node["parameters"][field] = {"__rl": True, "mode": "list", "value": ""}
        node["parameters"] = json.loads(LONG_NUMBER.sub("YOUR_ID", json.dumps(node["parameters"])))
    return result


def main():
    output = subprocess.run(["docker", "compose", "exec", "-T", "n8n", "sh", "-c", COMMAND],
                            capture_output=True, check=True).stdout
    FOLDER.mkdir(exist_ok=True)
    for workflow in json.loads(output):
        if workflow["name"] in SKIP:
            continue
        path = FOLDER / (re.sub(r"\W+", "-", workflow["name"].lower()).strip("-") + ".json")
        path.write_text(json.dumps(clean(workflow), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("saved", path.name)


if __name__ == "__main__":
    main()
