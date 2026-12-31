import json
import subprocess
import sys
import unittest
from pathlib import Path

from intent_sync import plan

ROOT = Path(__file__).resolve().parent


def manifest(**changes):
    return dict({"scope": "demo", "status": "ready", "baseline": {"a": "1"},
                 "local": {}, "peer": {"a": "1"}, "intent": {}}, **changes)


class TestIntent(unittest.TestCase):
    def test_absence_is_not_deletion(self):
        base = {str(n): "1" for n in range(100_000)}
        source = manifest(baseline=base, peer=base)
        result = plan(source)
        self.assertEqual(len(result["hold"]), 100_000)
        self.assertEqual(result["delete_if_revision"], {})
        source["intent"] = {"9": "1"}
        self.assertEqual(plan(source)["delete_if_revision"], {"9":"1"})
        self.assertEqual(len(base), 100_000)

    def test_uncertain_read_issues_no_actions(self):
        for status in ("partial", "unavailable"):
            result = plan(manifest(status=status, local={"b":"1"}, intent={"a":"1"}))
            self.assertTrue(result["blocked"])
            self.assertFalse(result["delete_if_revision"] or result["publish"])

    def test_stale_intent_and_recreated_records(self):
        for override in ({"peer":{"a":"2"}}, {"local":{"a":"1"}},
                         {"baseline":{"a":"2"}}, {"baseline":{}}):
            result = plan(manifest(intent={"a":"1"}, **override))
            self.assertIn("a", result["hold"])
            self.assertEqual(result["delete_if_revision"], {})
        result = plan(manifest(intent={"a":"1"}, peer={}))
        self.assertEqual(result["in_sync"], 1)
        self.assertEqual(result["delete_if_revision"], {})

    def test_conditional_writes_and_conflicts(self):
        result = plan(manifest(local={"a":"2","b":"1"}))
        self.assertEqual(result["publish"], {"a":{"expected":"1","revision":"2"},
                                             "b":{"expected":None,"revision":"1"}})
        for peer in ({"a":"3"}, {}):
            result = plan(manifest(local={"a":"2"}, peer=peer))
            self.assertFalse(result["publish"])
            self.assertIn("a", result["hold"])

    def test_cli(self):
        cmd = [sys.executable, "-B", str(ROOT / "intent_sync.py"), "-"]
        for raw, code in ((b'{"status":"ready","status":"partial"}',2),
                          (json.dumps(manifest(intent={"a":None})).encode(),2),
                          ((ROOT / "example.json").read_bytes(),3),
                          (json.dumps(manifest(intent={"a":"1"})).encode(),0)):
            p = subprocess.run(cmd, input=raw, capture_output=True)
            self.assertEqual(p.returncode, code)
            if code == 2:
                self.assertFalse(p.stdout)
            if code == 3:
                r = json.loads(p.stdout)
                self.assertEqual(r["delete_if_revision"], {"page-b":"v4"})
                self.assertEqual(r["hold"], {"page-a":"missing_without_intent"})
                self.assertEqual(r["publish"]["page-c"]["revision"], "v2")
