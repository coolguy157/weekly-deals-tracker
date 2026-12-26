"""Unit tests for the ops_queue review queue bridge."""

import contextlib
import json
import sqlite3
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import ops_queue


class TestOpsQueueReviewBridge(unittest.TestCase):
    """Verify ops_queue reconciles pending deals_tracker review queue items."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.queue_path = self.root / "ops_queue.json"
        self.db_path = self.root / "deals.db"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_review_table(self, statuses):
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS deal_review_queue (
                    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status TEXT NOT NULL
                )
                """
            )
            conn.execute("DELETE FROM deal_review_queue")
            for status in statuses:
                conn.execute(
                    "INSERT INTO deal_review_queue (status) VALUES (?)",
                    (status,),
                )
            conn.commit()

    def test_missing_db_is_noop(self):
        ops_queue.check_review_queue(queue_path=self.queue_path, db_path=self.db_path)
        self.assertEqual(ops_queue.list_incidents(status="all", queue_path=self.queue_path), [])

    def test_missing_table_is_noop(self):
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("CREATE TABLE other (id INTEGER PRIMARY KEY)")
            conn.commit()
        ops_queue.check_review_queue(queue_path=self.queue_path, db_path=self.db_path)
        self.assertEqual(ops_queue.list_incidents(status="all", queue_path=self.queue_path), [])

    def test_reports_and_resolves_pending_reviews(self):
        self._create_review_table(["pending", "pending", "approved"])

        open_items = ops_queue.check_staleness(
            queue_path=self.queue_path,
            db_path=self.db_path,
        )
        review_incidents = [
            item for item in open_items if item["key"] == "deals_tracker.pending_review_queue"
        ]
        self.assertEqual(len(review_incidents), 1)
        self.assertEqual(review_incidents[0]["severity"], "info")
        self.assertIn("2 deal(s) pending", review_incidents[0]["summary"])

        # Reconcile again with zero pending items -> auto-resolves
        self._create_review_table(["approved", "dismissed"])
        ops_queue.check_review_queue(queue_path=self.queue_path, db_path=self.db_path)

        open_after = ops_queue.list_incidents(status="open", queue_path=self.queue_path)
        self.assertFalse(
            any(item["key"] == "deals_tracker.pending_review_queue" for item in open_after)
        )
        resolved = ops_queue.list_incidents(status="resolved", queue_path=self.queue_path)
        self.assertTrue(
            any(item["key"] == "deals_tracker.pending_review_queue" for item in resolved)
        )


class _FakeHTTPResponse:
    def __init__(self, payload):
        self._bytes = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._bytes

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestOpsQueueGitHubCI(unittest.TestCase):
    """Verify ops_queue reconciles GitHub Actions workflow runs cleanly."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.queue_path = Path(self.tmp_dir.name) / "ops_queue.json"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_reports_dedupes_and_resolves_ci_failure(self):
        failing_payload = {
            "workflow_runs": [
                {
                    "name": "Deploy Giant Lewisburg Deals to GitHub Pages",
                    "status": "completed",
                    "conclusion": "failure",
                    "head_sha": "a2dc395918bb7d7d",
                    "html_url": "https://github.com/coolguy157/weekly-deals-tracker/actions/runs/100",
                }
            ]
        }
        with patch("ops_queue.urllib.request.urlopen", return_value=_FakeHTTPResponse(failing_payload)):
            ops_queue.check_github_ci(queue_path=self.queue_path)
            ops_queue.check_github_ci(queue_path=self.queue_path)

        open_items = ops_queue.list_incidents(status="open", queue_path=self.queue_path)
        self.assertEqual(len(open_items), 1)
        self.assertEqual(open_items[0]["key"], "deals_tracker.ci_giant_deploy")
        self.assertEqual(open_items[0]["occurrences"], 1)

        passing_payload = {
            "workflow_runs": [
                {
                    "name": "Deploy Giant Lewisburg Deals to GitHub Pages",
                    "status": "completed",
                    "conclusion": "success",
                    "head_sha": "deadbeef12345678",
                    "html_url": "https://github.com/coolguy157/weekly-deals-tracker/actions/runs/101",
                }
            ]
        }
        with patch("ops_queue.urllib.request.urlopen", return_value=_FakeHTTPResponse(passing_payload)):
            ops_queue.check_github_ci(queue_path=self.queue_path)

        self.assertEqual(ops_queue.list_incidents(status="open", queue_path=self.queue_path), [])
        resolved = ops_queue.list_incidents(status="resolved", queue_path=self.queue_path)
        self.assertEqual(len(resolved), 1)
        self.assertEqual(resolved[0]["key"], "deals_tracker.ci_giant_deploy")

    def test_network_error_is_noop(self):
        with patch("ops_queue.urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            ops_queue.check_github_ci(queue_path=self.queue_path)
        self.assertEqual(ops_queue.list_incidents(status="all", queue_path=self.queue_path), [])
