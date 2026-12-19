"""Local, review-only support inbox triage."""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SENSITIVE = re.compile(
    r"aadhaar|aadhar|\b\d{4}[ -]?\d{4}[ -]?\d{4}\b|"
    r"\b(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}\b|\b\S+@\S+\.\S+\b", re.I
)
IDENTITY = re.compile(r"aadhaar|aadhar|\b\d{4}[ -]?\d{4}[ -]?\d{4}\b", re.I)
TICKET_ID = re.compile(r"\bSR[ -]?(\d{5})\b", re.I)


def ticket_ids(text):
    return list(dict.fromkeys("SR-" + match for match in TICKET_ID.findall(text)))


def classify(text):
    if IDENTITY.search(text):
        return "sensitive"
    rules = [
        (r"burning|smoke|electric shock|on fire|unsafe|leaking gas", "safety"),
        (r"rude|misconduct|extra in cash|behaviour|behavior", "misconduct"),
        (r"consumer forum|third visit|complaint|leaking again", "complaint"),
        (r"cancel", "cancellation"),
        (r"refund|money back", "refund"),
        (r"invoice.*payment|payment reminder|compressor spares", "vendor"),
        (r"partnership|show you how|platform used by", "sales"),
        (r"installation|install.*book", "installation"),
        (r"technician|service|status|visit|ticket|kab|update|SR[ -]?\d", "service_status"),
    ]
    return next((intent for pattern, intent in rules if re.search(pattern, text, re.I)), "unknown")


def fingerprint(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def process_inbox(data):
    if not isinstance(data.get("inbox"), list) or not isinstance(
        data.get("open_tickets_export", {}).get("tickets"), list
    ):
        raise ValueError("Expected inbox and open_tickets_export.tickets arrays")
    export = data["open_tickets_export"]
    tickets = {}
    for ticket in export["tickets"]:
        key = ticket["ticket"]
        if key in tickets:
            raise ValueError("Duplicate ticket ID in export")
        tickets[key] = ticket
    seen_messages, seen_tickets, results = set(), set(), []
    routes = {
        "sensitive": ("restricted_review", "Sensitive data detected. Use an authorized reviewer and secure document channel."),
        "safety": ("urgent_review", "Potential appliance safety incident."),
        "misconduct": ("escalate_supervisor", "Technician conduct or payment allegation needs investigation."),
        "complaint": ("escalate_supervisor", "Repeated service failure or formal complaint."),
        "cancellation": ("verify_cancellation", "Verify requester and cancellation eligibility in the live system before confirming."),
        "refund": ("route_finance", "Service export cannot verify refund status or dates."),
        "vendor": ("route_accounts", "Supplier payment enquiry."),
        "sales": ("route_sales", "Unsolicited partnership outreach."),
        "installation": ("route_booking", "Installation eligibility and booking process require verification."),
        "unknown": ("human_review", "Intent unclear. Review manually."),
    }
    for message in data["inbox"]:
        mid = message.get("id")
        if not mid or mid in seen_messages:
            raise ValueError("Missing or duplicate message ID")
        seen_messages.add(mid)
        text = str(message.get("subject") or "") + "\n" + str(message.get("body") or "")
        intent = classify(text)
        ids = ticket_ids(text)
        repeated = bool(seen_tickets.intersection(ids) or re.search(r"following up|third mail|again", text, re.I))
        seen_tickets.update(ids)
        ticket = tickets.get(ids[0]) if len(ids) == 1 else None
        draft = None
        if intent != "service_status":
            action, reason = routes[intent]
            if intent == "safety":
                draft = (
                    "Please keep the appliance unplugged and do not use it. If there is smoke or fire, "
                    "move to safety and contact local emergency services. Our safety team needs to review this."
                )
        elif repeated:
            action, reason = "escalate_followup", "Repeated contact needs a reviewer to check prior responses and live status."
        elif len(ids) != 1:
            action, reason = "request_details", "No single exact ticket match. Do not guess."
            draft = "Please share the complete service ticket number so we can check your request."
        elif not ticket:
            action, reason = "human_review", "Ticket is absent from the export. Check the live system before replying."
        elif ticket.get("status") == "scheduled" and ticket.get("visit_date") and ticket.get("slot"):
            action, reason = "review_status_draft", "Scheduled in the export. Verify identity and current schedule before sending."
            draft = (
                f"The available record for {ticket['ticket']} shows a visit scheduled for "
                f"{ticket['visit_date']}, {ticket['slot']}. Please note that the schedule may change."
            )
        elif ticket.get("status") == "awaiting_part":
            action, reason = "review_status_draft", "Part pending in the export. No visit time is recorded."
            draft = f"The available record for {ticket['ticket']} shows that a part is awaited. No visit time is currently recorded in that export."
        elif ticket.get("status") == "unassigned":
            action, reason = "review_status_draft", "No technician assigned in the export."
            draft = f"The available record for {ticket['ticket']} shows no technician assigned yet. A visit time is not recorded."
        else:
            action, reason = "human_review", "Ticket status requires a human check."
        results.append({
            "message_id": mid, "intent": intent, "ticket_ids": ids,
            "matched_ticket": ticket["ticket"] if ticket else None,
            "action": action, "reason": reason, "draft": draft, "approval": "pending",
            "fingerprint": fingerprint({
                "message": message, "action": action, "draft": draft,
                "ticket": ticket, "exported_at": export.get("exported_at"),
            }),
        })
    return results


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, default=ROOT / "client-inbox.json")
    parser.add_argument("output", nargs="?", type=Path, default=ROOT / "results/inbox-results.json")
    args = parser.parse_args()
    data = read_json(args.input)
    results = process_inbox(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "exported_at": data["open_tickets_export"].get("exported_at"),
        "mode": "review_only", "results": results,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Processed {len(results)} messages into {args.output}")


if __name__ == "__main__":
    main()
