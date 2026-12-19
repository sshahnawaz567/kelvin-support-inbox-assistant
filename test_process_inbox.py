import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from process_inbox import ROOT, classify, process_inbox, read_json, ticket_ids
import review


class InboxTests(unittest.TestCase):
    def setUp(self):
        self.data = read_json(ROOT / "client-inbox.json")
        self.results = process_inbox(self.data)
        self.by_id = {r["message_id"]: r for r in self.results}

    def test_all_messages_pending(self):
        self.assertEqual(len(self.results), 24)
        self.assertEqual(len(self.by_id), 24)
        self.assertTrue(all(r["approval"] == "pending" for r in self.results))

    def test_exact_ticket_and_snapshot(self):
        self.assertEqual(self.by_id["m05"]["matched_ticket"], "SR-40087")
        self.assertIn("2026-12-12, 14:00-17:00", self.by_id["m05"]["draft"])
        self.assertIn("part is awaited", self.by_id["m10"]["draft"])
        self.assertIn("no technician assigned", self.by_id["m04"]["draft"])
        self.assertEqual(self.by_id["m21"]["action"], "human_review")
        self.assertIsNone(self.by_id["m21"]["draft"])

    def test_sensitive_and_safety(self):
        self.assertEqual(self.by_id["m08"]["action"], "restricted_review")
        self.assertIsNone(self.by_id["m08"]["draft"])
        self.assertEqual(self.by_id["m11"]["action"], "urgent_review")
        self.assertNotIn("0000 0000 0000", json.dumps(self.results))
        self.assertEqual(classify("Aadhaar 1234 5678 9012"), "sensitive")

    def test_no_guesses_or_unverified_actions(self):
        self.assertEqual(ticket_ids("SR-4011 status"), [])
        self.assertEqual(ticket_ids("sr 40133 kab hoga"), ["SR-40133"])
        self.assertEqual(self.by_id["m14"]["action"], "request_details")
        self.assertEqual(self.by_id["m02"]["action"], "route_finance")
        self.assertEqual(self.by_id["m13"]["action"], "verify_cancellation")
        self.assertIsNone(self.by_id["m13"]["draft"])
        for mid in ("m07", "m15", "m22"):
            self.assertEqual(self.by_id[mid]["action"], "escalate_followup")

    def test_duplicate_ticket_rejected(self):
        data = copy.deepcopy(self.data)
        data["open_tickets_export"]["tickets"].append(data["open_tickets_export"]["tickets"][0])
        with self.assertRaisesRegex(ValueError, "Duplicate ticket"):
            process_inbox(data)

    def test_review_approval_restriction_and_staleness(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "results").mkdir()
            (root / "client-inbox.json").write_text(json.dumps(self.data), encoding="utf-8")
            result_file = root / "results/inbox-results.json"
            result_file.write_text(json.dumps({"results": self.results}), encoding="utf-8")
            with patch.object(review, "ROOT", root):
                review.record_review("m05", "approve", "test-reviewer")
                ledger = read_json(root / "results/reviews.json")
                self.assertEqual(ledger[0]["approved_draft"], self.by_id["m05"]["draft"])
                with self.assertRaisesRegex(ValueError, "Restricted"):
                    review.record_review("m08", "approve", "test-reviewer")
                with self.assertRaisesRegex(ValueError, "sanitized"):
                    review.record_review("m02", "approve", "test-reviewer")
                self.data["inbox"][4]["body"] += " Changed."
                (root / "client-inbox.json").write_text(json.dumps(self.data), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "stale"):
                    review.record_review("m05", "approve", "test-reviewer")


if __name__ == "__main__":
    unittest.main()
