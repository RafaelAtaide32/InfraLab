import io
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from setup_bridge import reconcile
from sync import API, Failure, GLPI, ZBX, cycle, schema


class SessionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.marker = Path(temp.name)/"ok"
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        schema(self.db)
        self.api = API(dict(app="test", user="test", zabbix="test", since=1))
        self.logout_error = True
        self.poll_error = False
        self.calls = []

    def respond(self, url, headers, payload=None):
        if url == ZBX:
            method = payload["method"]
            self.calls.append(method)
            if method == "user.login":
                self.assertNotIn("auth", payload)
                return {"result": "session"}
            self.assertEqual(payload["auth"], "session")
            if method == "user.logout":
                self.assertEqual(payload["params"], [])
                if self.logout_error:
                    return {"error": {"code":-32500,"data":"No permissions. secret-placeholder"}}
                return {"result": True}
            if method == "event.get" and self.poll_error:
                raise Failure("erro de consulta")
            return {"result":{"event.get":[], "host.get":[{"hostid":"7"}]}[method]}
        if url == GLPI+"killSession" and self.poll_error:
            raise Failure("erro GLPI")
        return {"initSession":{"session_token":"test"},
                "getActiveProfile":{"active_profile":{"name":"InfraLab chamados"}},
                "Ticket?range=0-0":[], "killSession":True}[url.removeprefix(GLPI)]

    def execute(self):
        self.log = io.StringIO()
        with patch("sync.http", self.respond), redirect_stdout(self.log):
            cycle(self.api, self.db, self.marker)

    def test_logout_does_not_undo_processed_cycle(self):
        self.execute()
        self.assertTrue(self.marker.exists())
        self.assertIsNotNone(self.db.execute("SELECT stamp FROM cursor").fetchone())
        self.assertIn("-32500",self.log.getvalue())
        self.assertNotIn("secret-placeholder", self.log.getvalue())
        self.assertIsNone(self.api.token)

    def test_original_failure_survives_two_cleanup_errors(self):
        self.marker.touch()
        self.poll_error = True
        with self.assertRaisesRegex(Failure,"erro de consulta"):
            self.execute()
        self.assertFalse(self.marker.exists())
        self.assertIsNone(self.db.execute("SELECT stamp FROM cursor").fetchone())
        self.assertIn("erro GLPI",self.log.getvalue())
        self.assertIn("user.logout",self.log.getvalue())

    def test_session_success(self):
        self.logout_error = False
        self.execute()
        self.assertEqual(self.calls, ["user.login","host.get","event.get","user.logout"])
        self.assertTrue(self.marker.exists())
        self.assertFalse(self.log.getvalue())

    def test_permission_migration_is_idempotent(self):
        before = ["host.get","event.get"]
        after = before+["user.logout"]
        def role(methods):
            return [{"type":"1","rules":{"api.access":"1","api.mode":"1","api":methods}}]
        z=Mock()
        z.call.side_effect=[role(before),{},role(after),role(after)]
        with redirect_stdout(io.StringIO()):
            reconcile(z,"4")
            reconcile(z,"4")
        updates=[c.kwargs for c in z.call.call_args_list if c.args == ("role.update",)]
        self.assertEqual(updates,[dict(roleid="4",rules={"api":after})])
