"""Offline regression tests. No actual Codex config or sessions are opened."""
import datetime
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("stats", Path(__file__).with_name("stats.py"))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
NOW = 1800000000


def limits(plan="plus", used=55):
    return dict(limit_id="codex", plan_type=plan,
                primary=dict(window_minutes=300, used_percent=18, resets_at=NOW+50),
                secondary=dict(window_minutes=10080, used_percent=used, resets_at=NOW+100))


def event(k, t, kind="event_msg", **payload):
    return dict(timestamp=datetime.datetime.fromtimestamp(NOW+t, datetime.timezone.utc).isoformat(),
                type=kind, payload=dict(type=k, turn_id="t", **payload))


def usage(t, n=100, **extra):
    return event("usage", t, "token_usage_record", usage=dict(output_tokens=n), **extra)


def count(t=0, plan="plus", used=55, cache=800):
    u = dict(input_tokens=2000)
    if cache is not None:
        u["cached_input_tokens"] = cache
    return event("token_count", t, info=dict(total_token_usage=u), rate_limits=limits(plan, used))


def append(path, *events):
    with path.open("ab") as f:
        for e in events:
            f.write(json.dumps(e).encode()+b"\n")


class Stats(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        s.root = Path(temp.name)
        (s.root/"sessions").mkdir()
        clock = patch.object(s.time, "time", return_value=NOW+1)
        clock.start()
        self.addCleanup(clock.stop)
        s.states.clear()
        s.recent.clear()
        s.tails.clear()
        self.db = sqlite3.connect(s.root/"state_5.sqlite")
        self.addCleanup(self.db.close)
        self.db.execute("""create table threads (name,title,rollout_path,agent_path,archived,
                         creator_account_id,updated_at_ms)""")
        self.f = self.thread("first")
        append(self.f, event("task_started", -30))

    def thread(self, title, owner="a", agent=None, archived=0, updated=NOW):
        path = s.root/"sessions"/(str(self.db.total_changes)+".jsonl")
        path.touch()
        self.db.execute("insert into threads values(null,?,?,?,?,?,?)",
                        (title, str(path), agent, archived, owner, updated*1000))
        self.db.commit()
        return path

    def fields(self):
        return s.data("first").split("|")

    def test_plans(self):
        for i, plan in enumerate(("plus","prolite","pro","promax",None)):
            append(self.f, count(-5+i,plan))
            self.assertEqual(self.fields()[3:], ["82%","45%"] if plan=="plus" else ["45%"])

    def test_unknown_plan(self):
        append(self.f, count(plan=None))
        self.assertEqual(self.fields()[3:], ["45%"])

    def test_reset(self):
        append(self.f, count())
        with patch.object(s.time, "time", return_value=NOW+51):
            self.assertEqual(self.fields()[3:], ["—","45%"])
        with patch.object(s.time, "time", return_value=NOW+1801):
            self.assertEqual(self.fields()[-1], "—")

    def test_other_account(self):
        append(self.f, count(-2))
        other = self.thread("other", "b")
        append(other, count(0, "pro", 30))
        self.assertEqual(s.data("other").split("|")[-1], "70%")
        self.assertEqual(self.fields()[3:], ["82%","45%"])

    def test_third_file(self):
        append(self.f, count(-5))
        third = self.thread("third",updated=NOW-2)
        append(third,count(-2,"pro",25))
        os.utime(third,(NOW-2,NOW-2))
        for i in range(2):
            busy = self.thread("busy",agent="agent",updated=NOW-i)
            append(busy,event("task_started",-1))
            os.utime(busy,(NOW-i,NOW-i))
        self.assertEqual(self.fields()[3:],["75%"])

    def test_large_tail(self):
        append(self.f,count(-5))
        other=self.thread("other")
        append(other,count(-2,"pro",25),event("message",0,text="x"*300000))
        self.assertEqual(self.fields()[-1],"75%")

    def test_tps_cache_and_tool(self):
        append(self.f,usage(-28),event("function_call_output",-3,"response_item"),usage(-1),count())
        self.assertEqual(self.fields(),["50.0","2.0K","40.0%","82%","45%"])

    def test_late_type(self):
        append(self.f,dict(padding="x"*300,**usage(-28)))
        self.assertEqual(self.fields()[0],"50.0")

    def test_event_end(self):
        append(self.f,usage(-28),event("exec_command_end",-3),usage(-1))
        self.assertEqual(self.fields()[0],"50.0")

    def test_item(self):
        append(self.f,event("item_completed",-3,item=dict(type="McpToolCall")),usage(-1))
        self.assertEqual(self.fields()[0],"50.0")

    def test_compaction(self):
        append(self.f,dict(timestamp=event("",-3)["timestamp"],type="compacted",payload={}),usage(-1))
        self.assertEqual(self.fields()[0],"50.0")

    def test_zero(self):
        append(self.f,usage(-4,0),usage(-2))
        self.assertEqual(self.fields()[0],"50.0")

    def test_finished(self):
        append(self.f,usage(-28),event("task_complete",-27),usage(0))
        self.assertEqual(self.fields()[0],"50.0")

    def test_duplicate_response(self):
        append(self.f,usage(-28,response_id="x"),usage(-27,response_id="x"))
        self.assertEqual(self.fields()[0],"50.0")

    def test_missing_cache(self):
        append(self.f,count(cache=None))
        self.assertEqual(self.fields()[1:3],["2.0K","—"])

    def test_archive(self):
        f=self.thread("old",archived=1)
        append(f,count())
        self.assertEqual(s.data("old").split("|")[1],"2.0K")

    def test_active_over_archive(self):
        append(self.f, count())
        append(self.thread("first", archived=1), usage(-5))
        self.assertEqual(self.fields(), ["—","2.0K","40.0%","82%","45%"])

    def test_ambiguous_archives(self):
        self.thread("old", archived=1)
        self.thread("old", archived=1)
        self.assertEqual(s.data("old"), "")

    def test_skip_older_files(self):
        append(self.f, count(-1))
        for i in range(15):
            f = self.thread("agent", agent="sub", updated=NOW-10-i)
            append(f, event("message",-10-i,text="x"*200000))
        with patch.object(s,"latest",wraps=s.latest) as lookup:
            self.assertEqual(self.fields()[-1],"45%")
            self.assertEqual(lookup.call_count,0)

    def test_bounded_scan_resumes(self):
        append(self.thread("older",updated=NOW-20),count(-20,"pro",17))
        for i in range(19):
            self.thread("busy",agent="sub",updated=NOW-i)
        with patch.object(s,"latest",wraps=s.latest) as lookup:
            self.fields()
            self.assertLessEqual(lookup.call_count,16)
            self.assertEqual(self.fields()[-1],"83%")

    def test_recent_does_not_mask_newer(self):
        append(self.f,count(-2))
        append(self.thread("newer"),count(0,"pro",20))
        self.assertEqual(self.fields()[-1],"80%")

    def test_duplicate_title(self):
        append(self.f,count())
        self.thread("first",agent="sub")
        self.assertEqual(self.fields(),["—","2.0K","40.0%","82%","45%"])
        self.thread("first")
        self.assertEqual(s.data("first"),"")

    def test_partial(self):
        raw=json.dumps(count()).encode()
        with self.f.open("ab") as f:
            f.write(raw[:50])
        self.assertEqual(self.fields()[1],"—")
        with self.f.open("ab") as f:
            f.write(raw[50:]+b"\n")
        self.assertEqual(self.fields()[1],"2.0K")
        self.f.write_bytes(b"")
        self.assertEqual(self.fields()[1:],["—","—","—"])

    def test_cold_incremental_equivalence(self):
        append(self.f, event("message",-20,text="x"*1100000), count(-17),
               event("task_started",-10), usage(-8))
        raw=json.dumps(usage(-7,80)).encode()
        with self.f.open("ab") as f:
            f.write(raw[:-1])
        self.assertEqual(self.fields(),["50.0","2.0K","40.0%","82%","45%"])
        with self.f.open("ab") as f:
            f.write(raw[-1:]+b"\n")
        self.assertEqual(self.fields()[0],"60.0")
        s.states.clear()
        self.assertEqual(self.fields()[0],"60.0")

    def test_account_without_identity(self):
        self.db.execute("update threads set creator_account_id=null")
        self.db.commit()
        append(self.thread("other",None),count())
        self.assertEqual(self.fields()[-1],"—")

    def test_bad_lines_and_turns(self):
        with self.f.open("ab") as f:
            f.write(b'null\n{}\nnot json\n')
        append(self.f,usage(-29),event("turn_aborted",-28),usage(-27),
               event("task_started",-10),usage(-8,30))
        self.assertEqual(self.fields()[0],"15.0")

    def test_renamed(self):
        self.db.execute("update threads set name='new'")
        self.db.commit()
        append(self.f,count())
        self.assertFalse(s.data("first"))
        self.assertEqual(s.data("new").split("|")[1],"2.0K")

    def test_unrelated_file_does_not_break_query(self):
        self.thread("missing").unlink()
        append(self.f,count())
        self.assertEqual(self.fields()[-1],"45%")

    def test_long_partial_quota(self):
        other=self.thread("other")
        append(other,count(-1,"pro",31))
        with other.open("ab") as f:
            f.write(json.dumps(count()).encode()+b" "*180000)
        self.assertEqual(self.fields()[-1],"69%")


if __name__=="__main__":
    unittest.main()
