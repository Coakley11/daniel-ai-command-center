"""Robotics appears in Activity with meaningful lines from its fixed event list, and nothing private."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

import suite_storage
import suite_storage_supabase
from activity_feed import APP_LABELS, FEED_SUPPRESSED
from meaningful_activity import classify, today_sections
from suite_workspace import workspace_storage_app_keys

NOW = datetime(2026, 11, 19, 19, 0, tzinfo=timezone.utc)


def ev(event: str, page: str = "", ts: str = "2026-11-19T15:00:00Z") -> dict:
    return {"app": "robotics", "event": event, "page": page, "timestamp": ts, "metrics": {"summary": "x"}}


class RoboticsActivityTests(unittest.TestCase):
    def test_robotics_is_an_accepted_app_everywhere_activity_is_stored(self):
        self.assertIn("robotics", suite_storage.ACTIVE_APP_KEYS)
        self.assertIn("robotics", suite_storage_supabase.ACTIVE_APP_KEYS)
        self.assertTrue(any("robotics" in key for key in workspace_storage_app_keys()))
        self.assertEqual(APP_LABELS["robotics"], "Robotics")

    def test_its_events_read_as_accomplishments(self):
        self.assertEqual(classify(ev("lesson_finished")).label, "Finished a music lesson with Elena")
        self.assertEqual(classify(ev("outing", "Tropical Beach")).label, "Went to Tropical Beach")
        self.assertEqual(classify(ev("demo_watched", "Baseball Explorer")).label, "Watched a demonstration of Baseball Explorer")

    def test_opening_a_page_and_unknown_events_are_not_accomplishments(self):
        self.assertIsNone(classify(ev("opened", "Walking Lab")))
        self.assertIsNone(classify(ev("said", "")))
        self.assertIsNone(classify(ev("outing", "")))          # a place is required for that line
        self.assertIn(("robotics", "opened"), FEED_SUPPRESSED)

    def test_several_of_the_same_combine_into_one_line(self):
        events = [ev("band_played", ts=f"2026-11-19T1{i}:00:00Z") for i in range(3)]
        lines = {s.title: s.lines for s in today_sections(events, now=NOW)}
        self.assertEqual(lines.get("Daniel AI Robotics"), ["Played with the Virtual Band 3 times"])


if __name__ == "__main__":
    unittest.main()
