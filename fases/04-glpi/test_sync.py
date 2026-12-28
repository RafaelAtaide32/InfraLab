"""Testes sem rede. Nenhum evento ou chamado é enviado aos serviços."""
import sqlite3
import unittest
from sync import API, Failure, schema


class LocalAPI(API):
    def __init__(self):
        super().__init__({"uid": 1, "app": "local"})
        self.tickets = []
        self.notes = []
        self.fail = False
        self.closed = False

    def rows(self, path):
        return self.tickets if path == "Ticket" else self.notes

    def z(self, method, **params):
        assert method == "event.get" and params["value"] == 0
        return [{"clock": 200}]

    def glpi(self, path, data=None):
        if data is None:
            return {"status": 6 if self.closed else 1}
        assert "status" not in data
        assert path in ("Ticket", "ITILFollowup")
        records = self.rows(path)
        records.append(dict(data, id=len(records)+1))
        if self.fail:
            raise TimeoutError
        return records[-1]


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        schema(self.db)
        self.api = LocalAPI()
        self.event = dict(eventid="101", r_eventid="0", name="HTTP", clock="100", severity="4")

    def test_replay(self):
        for _ in range(2):
            self.api.process(self.db, self.event)
        self.event["r_eventid"] = "102"
        for _ in range(2):
            self.api.process(self.db, self.event)
        self.assertEqual(self.db.execute("SELECT * FROM tickets").fetchall(), [(101,1,102)])
        self.assertEqual(len(self.api.tickets),1)
        self.assertEqual(len(self.api.notes),1)
        self.assertEqual(self.api.notes[0]["items_id"],1)
        self.api.process(self.db,dict(self.event,eventid="103",r_eventid="0"))
        self.assertEqual(len(self.api.tickets),2)

    def test_lost_response(self):
        for recovery in ("0","102"):
            self.event["r_eventid"] = recovery
            self.api.fail = True
            with self.assertRaises(TimeoutError):
                self.api.process(self.db,self.event)
            self.api.fail = False
            self.api.process(self.db,self.event)
        self.assertEqual((len(self.api.tickets),len(self.api.notes)),(1,1))

    def test_human_closure(self):
        self.api.closed = True
        self.api.process(self.db,self.event)
        with self.assertRaises(Failure):
            self.api.process(self.db,dict(self.event,r_eventid="102"))
        self.assertEqual(self.api.notes,[])


if __name__ == "__main__":
    unittest.main()
