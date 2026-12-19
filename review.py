"""Record a local review decision. No email is sent."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from process_inbox import ROOT, SENSITIVE, process_inbox, read_json


def record_review(mid, decision, reviewer, draft_file=None):
    results_file = ROOT / "results/inbox-results.json"
    ledger_file = ROOT / "results/reviews.json"
    saved = next((r for r in read_json(results_file)["results"] if r["message_id"] == mid), None)
    current = next((r for r in process_inbox(read_json(ROOT / "client-inbox.json"))
                    if r["message_id"] == mid), None)
    if not saved or not current or saved["fingerprint"] != current["fingerprint"]:
        raise ValueError("Missing or stale result. Run process_inbox.py again.")
    if current["action"] == "restricted_review":
        raise ValueError("Restricted cases must be handled in the authorized secure workflow.")
    draft = None
    if decision == "approve":
        draft = Path(draft_file).read_text(encoding="utf-8").strip() if draft_file else current["draft"]
        if not draft or SENSITIVE.search(draft):
            raise ValueError("Provide a nonempty, sanitized draft in an edited draft file.")
    reviews = read_json(ledger_file) if ledger_file.exists() else []
    reviews.append({
        "message_id": mid, "fingerprint": current["fingerprint"], "decision": decision,
        "reviewer": reviewer, "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "approved_draft": draft,
    })
    ledger_file.write_text(json.dumps(reviews, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("message_id")
    parser.add_argument("decision", choices=["approve", "reject"])
    parser.add_argument("reviewer")
    parser.add_argument("draft_file", nargs="?")
    args = parser.parse_args()
    try:
        record_review(args.message_id, args.decision, args.reviewer, args.draft_file)
    except (ValueError, OSError) as error:
        parser.exit(1, str(error) + "\n")
    print("Review recorded locally. No email was sent.")


if __name__ == "__main__":
    main()
