import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from activity import read_activity
from codex_records import read_segment, replacement_segment
from sources import collect


class CurrentRolloutTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name)
        root = self.home / ".codex"
        root.mkdir()
        self.path = root / "current.jsonl"
        self.header = {"type": "session_meta", "ordinal": 288, "payload": {"id": "industry", "timestamp": "2026-11-12T03:40:41Z"}}
        self.records = [self.header, self.event("task_started", turn_id="new", started_at=1794454842), self.message("user", "新请求", 300), self.message("assistant", "新报告已交付", 568), self.event("task_complete", turn_id="new", completed_at=1794456752)]
        self.write()
        with sqlite3.connect(root / "state_5.sqlite") as connection:
            connection.execute("CREATE TABLE threads (id TEXT, name TEXT, title TEXT, cwd TEXT, source TEXT, model_provider TEXT, updated_at INTEGER, archived INTEGER, rollout_path TEXT)")
            connection.execute("INSERT INTO threads VALUES ('industry','工业','工业','/work','vscode','catboss',1794456752,0,?)", (str(self.path),))
        with sqlite3.connect(root / "thread_history_1.sqlite") as connection:
            connection.execute("CREATE TABLE thread_turns (thread_id TEXT, status TEXT, started_at INTEGER, completed_at INTEGER, rollout_ordinal INTEGER)")
            connection.execute("INSERT INTO thread_turns VALUES ('industry','failed',1794454676,1794454756,419)")
            connection.execute("CREATE TABLE thread_items (thread_id TEXT, item_type TEXT, item_json TEXT, rollout_ordinal INTEGER)")
            for ordinal, text in ((10, "共同背景"), (300, "旧失败分支内容")):
                item = {"type": "userMessage", "content": [{"type": "text", "text": text}]}
                connection.execute("INSERT INTO thread_items VALUES ('industry','userMessage',?,?)", (json.dumps(item), ordinal))
        self.gateway = {"connected": False, "routes": [], "error": "isolated"}
        self.addCleanup(read_segment.cache_clear)

    def event(self, kind, **payload):
        return {"type": "event_msg", "payload": {"type": kind, **payload}}

    def message(self, role, text, ordinal):
        return {"ordinal": ordinal, **self.event("item_completed", item={"id": str(ordinal), "type": "UserMessage" if role == "user" else "AgentMessage", "content": [{"type": "Text", "text": text}]})}

    def write(self):
        self.path.write_text("\n".join(json.dumps(record) for record in self.records) + "\n")

    def test_replaced_file_beats_failed_index_for_both_history_and_activity(self):
        snapshot = collect(home=self.home, allowed_ids={"codex:industry"})
        self.assertFalse(snapshot["errors"])
        entry = snapshot["entries"][0]
        self.assertEqual(entry["message_count"], 3)
        self.assertEqual(entry["latest_request"], "新请求")
        self.assertEqual(entry["latest_response"], "新报告已交付")
        self.assertEqual(entry["saved_turn_status"]["status"], "completed")
        self.assertNotIn("旧失败分支内容", json.dumps(entry, ensure_ascii=False))
        activity = read_activity({"codex:industry"}, self.home, self.gateway)
        self.assertFalse(activity["errors"])
        self.assertEqual(activity["statuses"]["codex:industry"]["label"], "本轮已结束")

    def test_imported_claude_archive_cannot_overwrite_new_codex_continuation(self):
        expected = collect(home=self.home, allowed_ids={"codex:industry"})["entries"][0]
        archive = self.home / ".claude/projects/imported/synthetic.jsonl"
        archive.parent.mkdir(parents=True)
        archive.write_text(json.dumps({"type": "assistant", "timestamp": "2025-01-01T00:00:00Z", "message": {"content": "旧的Claude导入原文"}}))
        (self.home / ".codex/external_agent_session_imports.json").write_text(json.dumps({"records": [{"source_path": str(archive), "imported_thread_id": "industry"}]}))
        actual = collect(home=self.home, allowed_ids={"codex:industry"})["entries"][0]
        self.assertEqual(actual["fingerprint"], expected["fingerprint"])
        self.assertEqual(actual["message_count"], expected["message_count"])
        self.assertEqual(actual["latest_response"], "新报告已交付")
        self.assertEqual(actual["updated"], expected["updated"])
        self.assertEqual(actual["original_path"], str(archive.resolve()))
        self.assertEqual(actual["aliases"], ["claude:synthetic"])

    def test_same_file_completion_and_new_turn_override_lagging_index(self):
        with sqlite3.connect(self.home / ".codex/thread_history_1.sqlite") as connection:
            connection.execute("UPDATE thread_turns SET started_at=1794454842,status='inProgress',completed_at=NULL")
        finished = read_activity({"codex:industry"}, self.home, self.gateway)
        self.assertEqual(finished["statuses"]["codex:industry"]["raw"], "completed")
        self.records.extend([self.event("task_started", turn_id="later", started_at=1794457000), self.message("user", "同文件的新轮", 580)])
        self.write()
        with sqlite3.connect(self.home / ".codex/thread_history_1.sqlite") as connection:
            connection.execute("UPDATE thread_turns SET status='completed',completed_at=1794456752")
        entry = collect(home=self.home, allowed_ids={"codex:industry"})["entries"][0]
        self.assertEqual(entry["saved_turn_status"]["status"], "inProgress")
        self.assertEqual(entry["latest_request"], "同文件的新轮")

    def test_null_event_payload_is_marked_unreadable_not_a_completed_turn(self):
        self.records.append({"type": "event_msg", "payload": None})
        self.write()
        activity = read_activity({"codex:industry"}, self.home, self.gateway)
        self.assertEqual(activity["statuses"]["codex:industry"]["kind"], "unknown")
        self.assertTrue(activity["errors"])

    def test_compaction_tool_text_and_duplicate_response_are_not_dialogue(self):
        self.records.extend([
            {"type": "response_item", "payload": {"type": "message", "role": "assistant", "content": "private-compaction"}},
            self.event("item_completed", item={"id": "tool", "type": "McpToolCall", "result": "private-tool-output"}),
            self.records[3],
        ])
        self.write()
        entry = collect(home=self.home, allowed_ids={"codex:industry"})["entries"][0]
        self.assertEqual(entry["message_count"], 3)
        self.assertNotIn("private-", json.dumps(entry))

    def test_new_turn_invalidates_cache_and_unmatched_completion_does_not_finish_it(self):
        first = collect(home=self.home, allowed_ids={"codex:industry"})["entries"][0]
        self.records.extend([self.event("task_started", turn_id="next", started_at=1794457000), self.message("user", "接着研究", 580), self.event("task_complete", turn_id="new", completed_at=1794456752)])
        self.write()
        updated = collect(home=self.home, allowed_ids={"codex:industry"})["entries"][0]
        self.assertNotEqual(first["fingerprint"], updated["fingerprint"])
        self.assertEqual(updated["latest_request"], "接着研究")
        self.assertEqual(updated["saved_turn_status"]["status"], "inProgress")
        with self.path.open("a") as stream:
            stream.write('{"unfinished":')
        partial = collect(home=self.home, allowed_ids={"codex:industry"})
        self.assertFalse(partial["errors"])
        self.assertEqual(partial["entries"][0]["fingerprint"], updated["fingerprint"])

    def test_identity_mismatch_and_invalid_json_fail_closed(self):
        for records in ([{**self.header, "payload": {"id": "another"}}], [self.header, "not-a-record"]):
            self.records = records
            self.write()
            if records[-1] == "not-a-record":
                self.path.write_text(json.dumps(self.header) + "\ninvalid-json\n")
            snapshot = collect(home=self.home, allowed_ids={"codex:industry"})
            self.assertTrue(snapshot["errors"])
            self.assertTrue(snapshot["entries"][0]["source_stale"])
            activity = read_activity({"codex:industry"}, self.home, self.gateway)
            self.assertEqual(activity["statuses"]["codex:industry"]["kind"], "unknown")

    def test_missing_file_does_not_fall_back_to_failed_index(self):
        self.assertIsNone(replacement_segment(self.path, "industry", {"started_at": 1794454842}))
        self.path.unlink()
        snapshot = collect(home=self.home, allowed_ids={"codex:industry"})
        self.assertTrue(snapshot["errors"])
        self.assertTrue(snapshot["entries"][0]["source_stale"])
        self.assertEqual(snapshot["entries"][0]["saved_turn_status"], {})
        status = read_activity({"codex:industry"}, self.home, self.gateway)["statuses"]["codex:industry"]
        self.assertEqual(status["kind"], "unknown")
        self.assertIn("待核验", status["label"])

    @unittest.skipUnless(shutil.which("zstd"), "compressed rollout support needs zstd")
    def test_compressed_replacement_beats_failed_index_and_keeps_fingerprint(self):
        expected = collect(home=self.home, allowed_ids={"codex:industry"})["entries"][0]
        compressed = subprocess.check_output([shutil.which("zstd"), "-q", "-c"], input=self.path.read_bytes())
        archive = self.path.with_suffix(".jsonl.zst")
        archive.write_bytes(compressed)
        self.path.unlink()
        snapshot = collect(home=self.home, allowed_ids={"codex:industry"})
        self.assertFalse(snapshot["errors"])
        actual = snapshot["entries"][0]
        self.assertEqual(actual["fingerprint"], expected["fingerprint"])
        self.assertEqual(actual["latest_response"], "新报告已交付")
        self.assertEqual(actual["saved_turn_status"]["status"], "completed")
        self.assertNotIn("旧失败分支内容", json.dumps(actual, ensure_ascii=False))
        self.assertEqual(read_activity({"codex:industry"}, self.home, self.gateway)["statuses"]["codex:industry"]["label"], "本轮已结束")
        self.assertFalse(self.path.exists())
        self.assertEqual(archive.read_bytes(), compressed)

    @unittest.skipUnless(shutil.which("zstd"), "compressed rollout support needs zstd")
    def test_wrong_identity_or_corrupt_archive_cannot_claim_completion(self):
        self.records[0]["payload"]["id"] = "another-thread"
        self.write()
        archive = self.path.with_suffix(".jsonl.zst")
        archive.write_bytes(subprocess.check_output([shutil.which("zstd"), "-q", "-c"], input=self.path.read_bytes()))
        self.path.unlink()
        for corrupt in (False, True):
            if corrupt:
                archive.write_bytes(b"invalid compressed content")
            activity = read_activity({"codex:industry"}, self.home, self.gateway)
            self.assertEqual(activity["statuses"]["codex:industry"]["kind"], "unknown")
            self.assertTrue(activity["errors"])

    def test_null_payload_timestamp_falls_back_to_header_and_rejects_bool_ordinal(self):
        self.records[0]["payload"]["timestamp"] = None
        self.records[0]["timestamp"] = "2026-11-29T10:00:00+08:00"
        self.write()
        result = collect(home=self.home, allowed_ids={"codex:industry"})
        self.assertEqual(result["errors"], [])
        self.records[0]["ordinal"] = True
        self.write()
        rejected = collect(home=self.home, allowed_ids={"codex:industry"})
        self.assertTrue(rejected["errors"])
        self.assertTrue(rejected["entries"][0].get("source_stale"))


if __name__ == "__main__":
    unittest.main()
