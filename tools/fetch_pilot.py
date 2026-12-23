# download the study's answers from firebase into a folder of .json files (one per session)
#
# run on your own computer:
#   pip install firebase-admin
#   python3 fetch_pilot.py path/to/key.json pilot_data
#
# key.json: firebase console -> project settings -> service accounts -> generate new private key
# keep the key private (never put it in the repo); delete it in the console when you no longer need it
#
# for each session it keeps the save with the highest saveNo (the final save if they finished)
# and writes pilot_data/study1-<participant>-<session>.json plus pilot_data/summary.csv

import csv
import json
import sys
from pathlib import Path

import firebase_admin
from firebase_admin import credentials, firestore

key_path, out_dir = sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else "pilot_data")
out_dir.mkdir(parents=True, exist_ok=True)

firebase_admin.initialize_app(credentials.Certificate(key_path))
db = firestore.client()

# latest save of each session
latest = {}
for doc in db.collection("study1").stream():
    d = doc.to_dict()
    s = d.get("session", doc.id)
    if s not in latest or d.get("saveNo", 0) > latest[s].get("saveNo", 0):
        latest[s] = d

rows = []
for s, d in sorted(latest.items(), key=lambda kv: kv[1].get("savedAt", "")):
    answers = json.loads(d["json"])
    name = f"study1-{d['participant']}-{s[:6]}.json"
    (out_dir / name).write_text(json.dumps(answers, indent=1))

    # rounds done per task
    done = {}
    for e in answers.get("events", []):
        if e.get("kind") in ("single", "base"):
            done[e["block"]] = done.get(e["block"], 0) + 1

    start, end = answers.get("startedAt"), answers.get("finishedAt")
    rows.append({
        "file": name,
        "participant": d["participant"],
        "finished": d.get("final", False),
        "saves": d.get("saveNo"),
        "task_order": d.get("task", ""),
        "rounds": " ".join(f"{k}:{v}" for k, v in done.items()),
        "started": start,
        "finished_at": end,
    })
    print(f"{name}: {'finished' if d.get('final') else 'not finished'}, task order {d.get('task')}")

with open(out_dir / "summary.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["file"])
    w.writeheader(); w.writerows(rows)

print(f"\n{len(rows)} sessions saved to {out_dir}/")
