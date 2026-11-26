"""playbook.py - load the rulebook (data/playbook.json)."""
import json
from pathlib import Path

PLAYBOOK_PATH = Path(__file__).resolve().parent.parent / "data" / "playbook.json"


def load_playbook():
    with open(PLAYBOOK_PATH, encoding="utf-8") as f:
        return json.load(f)["clause_types"]
