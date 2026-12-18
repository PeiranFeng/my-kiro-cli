import json
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

HELPER = Path(__file__).parents[1] / "scripts" / "correspond.py"

class TestProtocol(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "correspondence"
        self.body = Path(self.temp.name) / "body"
    def tearDown(self): self.temp.cleanup()
    def run_helper(self, *args, check=True):
        return subprocess.run([sys.executable, str(HELPER), "--correspondence-dir", str(self.root), *args], text=True, capture_output=True, check=check)
    def work(self, work_id):
        repo, issue, pr, worker = work_id.rsplit("-", 3)
        self.run_helper("update-work", "--work-id", work_id, "--repo", f"/clone/{repo}", "--issue", issue, "--pr", pr, "--sub-worker", worker, "--user-requirement", "Test protocol.", "--progress", "Waiting.")
    def send(self, source, target, body):
        self.body.write_text(body)
        self.run_helper("broadcast", "--work-id", source, "--source-agent", "agent", "--target-work-id", target, "--action", "information", "--body-file", str(self.body))
    def test_watch_is_read_only_and_direct_target_wins(self):
        self.work("repo-_-_-1"); self.work("other-_-_-2"); self.send("other-_-_-2", "repo-_-_-1", "direct")
        state = self.root / "state/active/repo-_-_-1.md"; before = state.read_bytes()
        output = json.loads(self.run_helper("watch", "--work-id", "repo-_-_-1", "--cursor", "none", "--timeout-seconds", "0").stdout)
        self.assertEqual(output["events"][0]["body"], "direct"); self.assertEqual(state.read_bytes(), before)
    def test_broadcast_is_immutable(self):
        self.work("repo-_-_-1"); self.body.write_text("broadcast")
        self.run_helper("broadcast", "--work-id", "repo-_-_-1", "--source-agent", "agent", "--action", "information", "--body-file", str(self.body))
        self.assertEqual(len(list((self.root / "messages").glob("*.md"))), 1)

    def test_own_broadcast_is_ignored(self):
        self.work("repo-_-_-1"); self.send("repo-_-_-1", "broadcast", "own")
        output = json.loads(self.run_helper("watch", "--work-id", "repo-_-_-1", "--cursor", "none", "--timeout-seconds", "0").stdout)
        self.assertEqual(output["events"], [])

    def test_request_event_carries_acknowledgement_and_work(self):
        self.work("repo-_-_-1"); self.work("repo-_-_-2"); self.body.write_text("please acknowledge")
        self.run_helper("broadcast", "--work-id", "repo-_-_-2", "--source-agent", "agent", "--target-work-id", "repo-_-_-1", "--action", "request", "--body-file", str(self.body), "--requested-acknowledgement-from-work-id", "repo-_-_-1", "--requested-acknowledgement", "repo-_-_-1 received")
        output = json.loads(self.run_helper("watch", "--work-id", "repo-_-_-1", "--cursor", "none", "--timeout-seconds", "0").stdout)
        event = output["events"][0]
        self.assertEqual(event["requested_acknowledgement_from_work_id"], "repo-_-_-1")
        self.assertEqual(event["requested_acknowledgement"], "repo-_-_-1 received")
        self.assertEqual(output["work"]["user_requirement"], "Test protocol.")

    def test_state_with_extra_field_is_accepted_and_preserved(self):
        self.work("repo-_-_-1")
        state = self.root / "state/active/repo-_-_-1.md"
        state.write_text(state.read_text().replace("---\n", "---\nlegacy_field: \"kept\"\n", 1))
        self.work("repo-_-_-1")
        self.assertIn('legacy_field: "kept"', state.read_text())

    def test_watch_accepts_call_timestamp(self):
        self.work("repo-_-_-1")
        output = json.loads(self.run_helper("watch", "--work-id", "repo-_-_-1", "--call-timestamp", "2026-11-06T06:40:00Z", "--timeout-seconds", "0").stdout)
        self.assertEqual(output["events"], [])

    def test_archive_then_restore_preserves_state_bytes(self):
        self.work("repo-_-_-1")
        active = self.root / "state/active/repo-_-_-1.md"; archived = self.root / "state/archived/repo-_-_-1.md"
        before = active.read_bytes()
        self.run_helper("archive", "--work-id", "repo-_-_-1")
        self.assertFalse(active.exists()); self.assertEqual(archived.read_bytes(), before)
        self.run_helper("restore", "--work-id", "repo-_-_-1")
        self.assertFalse(archived.exists()); self.assertEqual(active.read_bytes(), before)

    def test_archived_work_is_unusable_until_restored(self):
        self.work("repo-_-_-1"); self.run_helper("archive", "--work-id", "repo-_-_-1")
        repo, issue, pr, worker = "repo", "_", "_", "1"
        update = self.run_helper("update-work", "--work-id", "repo-_-_-1", "--repo", f"/clone/{repo}", "--issue", issue, "--pr", pr, "--sub-worker", worker, "--user-requirement", "Test protocol.", "--progress", "Waiting.", check=False)
        self.assertEqual(update.returncode, 2); self.assertFalse((self.root / "state/active/repo-_-_-1.md").exists())
        watch = self.run_helper("watch", "--work-id", "repo-_-_-1", "--timeout-seconds", "0", check=False)
        self.assertEqual(watch.returncode, 2)

    def test_archive_and_restore_refuse_missing_source_or_existing_target(self):
        self.assertEqual(self.run_helper("archive", "--work-id", "repo-_-_-1", check=False).returncode, 2)
        self.assertEqual(self.run_helper("restore", "--work-id", "repo-_-_-1", check=False).returncode, 2)
        self.work("repo-_-_-1"); self.run_helper("archive", "--work-id", "repo-_-_-1")
        archived = self.root / "state/archived/repo-_-_-1.md"
        active = self.root / "state/active/repo-_-_-1.md"
        active.write_bytes(archived.read_bytes()); archived_before = archived.read_bytes(); active_before = active.read_bytes()
        result = self.run_helper("restore", "--work-id", "repo-_-_-1", check=False)
        self.assertEqual(result.returncode, 2); self.assertEqual(archived.read_bytes(), archived_before); self.assertEqual(active.read_bytes(), active_before)
        result = self.run_helper("archive", "--work-id", "repo-_-_-1", check=False)
        self.assertEqual(result.returncode, 2); self.assertEqual(archived.read_bytes(), archived_before); self.assertEqual(active.read_bytes(), active_before)

    def request(self, source, target):
        self.body.write_text("please acknowledge")
        return Path(self.run_helper("broadcast", "--work-id", source, "--source-agent", "agent", "--target-work-id", target, "--action", "request", "--body-file", str(self.body), "--requested-acknowledgement-from-work-id", target, "--requested-acknowledgement", f"{target} received").stdout.strip()).name

    def test_receipt_reaches_requester_with_receiver_progress(self):
        self.work("repo-_-_-1"); self.work("repo-_-_-2")
        request = self.request("repo-_-_-1", "repo-_-_-2")
        self.run_helper("broadcast", "--work-id", "repo-_-_-2", "--source-agent", "watch", "--target-work-id", "repo-_-_-1", "--action", "receipt", "--in-reply-to", request)
        output = json.loads(self.run_helper("watch", "--work-id", "repo-_-_-1", "--cursor", request, "--timeout-seconds", "0").stdout)
        event = output["events"][0]
        self.assertEqual(event["action"], "receipt"); self.assertEqual(event["in_reply_to"], request); self.assertEqual(event["progress"], "Waiting.")

    def test_receipt_requires_a_request_addressed_to_the_sender(self):
        self.work("repo-_-_-1"); self.work("repo-_-_-2"); self.work("repo-_-_-3")
        request = self.request("repo-_-_-1", "repo-_-_-2")
        forged = self.run_helper("broadcast", "--work-id", "repo-_-_-3", "--source-agent", "watch", "--target-work-id", "repo-_-_-1", "--action", "receipt", "--in-reply-to", request, check=False)
        self.assertEqual(forged.returncode, 2)
        missing = self.run_helper("broadcast", "--work-id", "repo-_-_-2", "--source-agent", "watch", "--target-work-id", "repo-_-_-1", "--action", "receipt", check=False)
        self.assertEqual(missing.returncode, 2)

    def test_lifecycle_is_set_only_when_given(self):
        self.work("repo-_-_-1")
        state = self.root / "state/active/repo-_-_-1.md"
        self.run_helper("update-work", "--work-id", "repo-_-_-1", "--repo", "/clone/repo", "--issue", "_", "--pr", "_", "--sub-worker", "1", "--user-requirement", "Test protocol.", "--progress", "Paused for a decision.", "--lifecycle", "blocked")
        self.assertIn('lifecycle: "blocked"', state.read_text())
        self.work("repo-_-_-1")
        self.assertIn('lifecycle: "blocked"', state.read_text())

    def test_summary_covers_active_and_archived_in_beijing_time(self):
        self.work("repo-_-_-1"); self.work("repo-_-_-2")
        self.run_helper("archive", "--work-id", "repo-_-_-2")
        output = json.loads(self.run_helper("summary", "--hours", "1").stdout)
        self.assertEqual({(work["work_id"], work["area"]) for work in output["works"]}, {("repo-_-_-1", "active"), ("repo-_-_-2", "archived")})
        expected = datetime.now(UTC).astimezone(timezone(timedelta(hours=8)))
        self.assertLess(abs(datetime.strptime(output["works"][0]["updated_at_beijing"], "%Y-%m-%d %H:%M").replace(tzinfo=expected.tzinfo) - expected), timedelta(minutes=2))
        self.assertEqual(json.loads(self.run_helper("summary", "--hours", "0.000000001").stdout)["works"], [])
        self.assertEqual(self.run_helper("summary", "--hours", "0", check=False).returncode, 2)

    def test_summary_ignores_state_files_outside_work_id_format(self):
        self.work("repo-_-_-1")
        (self.root / "state/active/legacy-name.md").write_text("not a state file")
        (self.root / "state/archived").mkdir(); (self.root / "state/archived/repo-1-2.md").write_text("not a state file")
        output = json.loads(self.run_helper("summary", "--hours", "1").stdout)
        self.assertEqual([work["work_id"] for work in output["works"]], ["repo-_-_-1"])

    def note(self, work_id, topic, text):
        self.body.write_text(text)
        return self.run_helper("note-update", "--work-id", work_id, "--topic", topic, "--body-file", str(self.body), check=False)

    def test_note_update_creates_then_replaces_body_and_keeps_creation_time(self):
        self.assertEqual(self.note("note-snowflake", "Snowflake", "# A\nfirst").returncode, 0)
        path = self.root / "state/notes/note-snowflake.md"
        created = next(line for line in path.read_text().splitlines() if line.startswith("created_at_utc"))
        self.assertEqual(self.note("note-snowflake", "Snowflake notes", "# A\nsecond").returncode, 0)
        text = path.read_text()
        self.assertIn(created, text); self.assertIn('topic: "Snowflake notes"', text); self.assertTrue(text.endswith("# A\nsecond\n")); self.assertNotIn("first", text)

    def test_note_update_rejects_bad_id_sensitive_text_and_archived_note(self):
        self.assertEqual(self.note("repo-_-_-1", "T", "body").returncode, 2)
        self.assertEqual(self.note("note-a", "T", "my password is x").returncode, 2)
        self.assertEqual(self.note("note-a", "T", "body").returncode, 0)
        self.run_helper("note-archive", "--work-id", "note-a")
        self.assertEqual(self.note("note-a", "T", "more").returncode, 2)
        self.assertFalse((self.root / "state/notes/note-a.md").exists())

    def test_note_archive_then_restore_preserves_bytes_and_notes_stay_out_of_work_dirs(self):
        self.note("note-a", "T", "body")
        notes = self.root / "state/notes/note-a.md"; archived = self.root / "state/archived-notes/note-a.md"
        before = notes.read_bytes()
        self.run_helper("note-archive", "--work-id", "note-a")
        self.assertFalse(notes.exists()); self.assertEqual(archived.read_bytes(), before)
        self.run_helper("note-restore", "--work-id", "note-a")
        self.assertEqual(notes.read_bytes(), before)
        self.assertEqual(self.run_helper("note-archive", "--work-id", "note-missing", check=False).returncode, 2)
        self.assertFalse((self.root / "state/active").exists())

    def test_note_merge_replaces_target_archives_source_and_records_provenance(self):
        self.note("note-a", "A", "see https://a.example and `x = 1`\nonly in a")
        self.note("note-b", "B", "see https://b.example\nonly in b")
        self.body.write_text("# Merged\nhttps://a.example `x = 1` https://b.example\nonly in a\nonly in b")
        self.run_helper("note-merge", "--target-work-id", "note-a", "--source-work-id", "note-b", "--topic", "AB", "--body-file", str(self.body))
        target = (self.root / "state/notes/note-a.md").read_text()
        self.assertIn('topic: "AB"', target); self.assertIn('  - "note-b"', target); self.assertIn("only in b", target)
        self.assertFalse((self.root / "state/notes/note-b.md").exists()); self.assertTrue((self.root / "state/archived-notes/note-b.md").is_file())

    def test_note_merge_refuses_dropped_reference_same_note_and_missing_note(self):
        self.note("note-a", "A", "see https://a.example"); self.note("note-b", "B", "uses `y = 2`")
        self.body.write_text("only https://a.example")
        args = ("note-merge", "--target-work-id", "note-a", "--source-work-id", "note-b", "--topic", "AB", "--body-file", str(self.body))
        before = (self.root / "state/notes/note-a.md").read_bytes()
        self.assertEqual(self.run_helper(*args, check=False).returncode, 2)
        self.assertEqual((self.root / "state/notes/note-a.md").read_bytes(), before); self.assertTrue((self.root / "state/notes/note-b.md").is_file())
        self.assertEqual(self.run_helper("note-merge", "--target-work-id", "note-a", "--source-work-id", "note-a", "--topic", "AB", "--body-file", str(self.body), check=False).returncode, 2)
        self.assertEqual(self.run_helper("note-merge", "--target-work-id", "note-a", "--source-work-id", "note-missing", "--topic", "AB", "--body-file", str(self.body), check=False).returncode, 2)

    def test_note_merge_refuses_existing_archived_source(self):
        self.note("note-a", "A", "a"); self.note("note-b", "B", "b")
        archived = self.root / "state/archived-notes/note-b.md"; archived.parent.mkdir(parents=True); archived.write_text("old")
        self.body.write_text("a b")
        result = self.run_helper("note-merge", "--target-work-id", "note-a", "--source-work-id", "note-b", "--topic", "AB", "--body-file", str(self.body), check=False)
        self.assertEqual(result.returncode, 2); self.assertEqual(archived.read_text(), "old"); self.assertTrue((self.root / "state/notes/note-b.md").is_file())

    def test_summary_type_selects_work_or_note_and_defaults_to_work(self):
        self.work("repo-_-_-1"); self.note("note-a", "Topic A", "body a"); self.note("note-b", "Topic B", "body b")
        self.run_helper("note-archive", "--work-id", "note-b")
        self.assertEqual([work["work_id"] for work in json.loads(self.run_helper("summary", "--hours", "1").stdout)["works"]], ["repo-_-_-1"])
        notes = json.loads(self.run_helper("summary", "--hours", "1", "--type", "note").stdout)["works"]
        self.assertEqual({(note["work_id"], note["area"], note["topic"], note["content"]) for note in notes}, {("note-a", "active", "Topic A", "body a\n"), ("note-b", "archived", "Topic B", "body b\n")})
        self.assertEqual(self.run_helper("summary", "--type", "other", check=False).returncode, 2)

if __name__ == "__main__": unittest.main()
