"""Google Drive file and folder IDs of the recap337 deliveries, read from drive_ids.local.json next to this file.

The IDs are kept out of the (public) repository: the shared folder is editable by anyone who has its link. Copy
drive_ids.example.json to drive_ids.local.json and fill in the IDs (ask the GIS team lead).
"""
import json
import os

_P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "drive_ids.local.json")


def ids():
    if not os.path.exists(_P):
        raise SystemExit(f"{_P} is missing: copy drive_ids.example.json and fill in the Drive IDs")
    return json.load(open(_P, encoding="utf-8"))


def get(key):
    return ids()[key]
