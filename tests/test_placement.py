import io
import json
import threading
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from campus_placement import database, rag
from campus_placement.__main__ import PlacementServer


class PlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.anchor = date(2027, 1, 10)
        cls.path = Path(cls.temp.name) / "placement test.sqlite3"
        database.seed(cls.path, cls.anchor)

    def filtered(self, **overrides):
        filters = dict(branch=None, cgpa=None, as_of=self.anchor, closing_by=None,
                       include_closed=False)
        with closing(database.connect(self.path)) as connection:
            return database.find_drives(connection, **(filters | overrides))

    def test_branch_cgpa_and_deadline_boundaries(self):
        aster_deadline = self.anchor + timedelta(days=7)
        drives = self.filtered(branch="Bioengineering", cgpa=6.5,
                               as_of=aster_deadline, closing_by=aster_deadline)
        self.assertEqual([drive["company"] for drive in drives], ["Aster Analytics (Demo)"])
        self.assertTrue(drives[0]["is_open"])
        self.assertEqual(self.filtered(branch="Mechanical Engineering", cgpa=6.5), [])
        all_drives = self.filtered(branch="Bioengineering", cgpa=6.5, include_closed=True)
        self.assertEqual(all_drives[-1]["company"], "Juniper Data Works (Demo)")
        self.assertFalse(all_drives[-1]["is_open"])

    def test_retrieval_stays_in_the_selected_drive(self):
        with closing(database.connect(self.path)) as connection:
            sources = database.retrieve(connection, 1, "What are the interview rounds?", 3)
            self.assertEqual(len(sources), 3)
            self.assertEqual(sources[0]["heading"], "Interview rounds")
            self.assertTrue(all("Aster" in source["title"] for source in sources))
            self.assertIn("45-minute online assessment", sources[0]["body"])
            self.assertEqual(database.retrieve(connection, 2, '"NEAR(salary)"', 4), [])
            self.assertEqual(database.retrieve(connection, 2, "What is the salary?", 4), [])

    def test_model_request_and_citations(self):
        source = {"citation": 1, "title": "Placement notice", "body": "There are three rounds."}
        model_content = {"answer": "There are three rounds [1].", "supported": True, "citations": [1]}
        body = json.dumps({"message": {"content": json.dumps(model_content)}}).encode()
        with patch.object(rag, "urlopen", return_value=io.BytesIO(body)) as model:
            result = rag.answer_question("How many rounds?", [source], model="test", temperature=0.1)
            sent = json.loads(model.call_args.args[0].data)
        self.assertEqual(result["mode"], "generated")
        self.assertEqual(result["sources"], [source])
        self.assertEqual(sent["options"]["temperature"], 0.1)
        self.assertIn("Placement notice", sent["messages"][1]["content"])

    def test_invalid_citations_and_model_failure_show_excerpts(self):
        sources = [{"citation": 1, "title": "Notice", "body": "Three rounds."}]
        invalid = {"answer": "Three rounds [9].", "supported": True, "citations": [9]}
        body = json.dumps({"message": {"content": json.dumps(invalid)}}).encode()
        with patch.object(rag, "urlopen", return_value=io.BytesIO(body)):
            self.assertEqual(rag.answer_question("Rounds?", sources, model="test", temperature=0.1)["mode"],
                             "evidence")
        with patch.object(rag, "urlopen", side_effect=ConnectionError):
            self.assertEqual(rag.answer_question("Rounds?", sources, model="test", temperature=0.1)["sources"],
                             sources)

    def test_model_abstains_or_is_skipped_when_evidence_is_missing(self):
        with patch.object(rag, "urlopen") as model:
            self.assertEqual(rag.answer_question("Salary?", [], model="test", temperature=0.1)["mode"],
                             "no_evidence")
        model.assert_not_called()
        body = json.dumps({"message": {"content": '{"supported":false,"answer":"","citations":[]}'}}).encode()
        with patch.object(rag, "urlopen", return_value=io.BytesIO(body)):
            result = rag.answer_question("Is lunch provided?", [{"citation": 1}], model="test", temperature=0.1)
        self.assertEqual(result["mode"], "no_evidence")

    def test_served_app_and_api(self):
        with PlacementServer(0, self.path, model=None, top_k=4,
                             temperature=0.1, demo_date=self.anchor) as server:
            loop = threading.Thread(target=server.serve_forever, daemon=True)
            loop.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base, timeout=3) as response:
                    self.assertIn(b"Campus Placement Assistant", response.read())
                with urlopen(base + "/app.js", timeout=3) as response:
                    self.assertIn(b"/api/ask", response.read())
                with urlopen(base + "/api/meta", timeout=3) as response:
                    self.assertIn("Bioengineering", json.load(response)["branches"])
                with urlopen(base + "/api/drives?branch=Bioengineering&cgpa=6.98", timeout=3) as response:
                    drives = json.load(response)["drives"]
                self.assertEqual([drive["company"] for drive in drives],
                                 ["Cedar Health Insights (Demo)", "Aster Analytics (Demo)"])
                request = Request(base + "/api/ask", headers={"Content-Type": "application/json"},
                                  data=json.dumps({"drive_id": drives[1]["id"],
                                                   "question": "What are the interview rounds?"}).encode())
                with urlopen(request, timeout=3) as response:
                    answer = json.load(response)
                self.assertEqual(answer["mode"], "evidence")
                self.assertEqual(answer["sources"][0]["title"], "Aster Analytics Campus Placement Notice")
                with self.assertRaises(HTTPError) as invalid:
                    urlopen(base + "/api/drives?cgpa=nan", timeout=3)
                self.assertEqual(invalid.exception.code, 400)
                invalid.exception.close()
            finally:
                server.shutdown()
                loop.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
