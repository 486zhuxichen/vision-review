"""Run from the project directory with python -m unittest backend.test_api."""

from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from backend.main import SAMPLE, create_app
from backend.metrics import MAX_BYTES


HEADER = "seed,method,recall,single_view_recall,fpr\n"
RUNS = HEADER + "0,A,1,.4,.01\n0,B,.9,.6,0\n"


class ReviewApiTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.sqlite3"
        self.client = self.enterContext(TestClient(create_app(self.path)))

    def upload(self, content, filename="runs.csv"):
        return self.client.post("/api/import", files={"file": (filename, content, "text/csv")})

    def test_sample_means_and_order(self):
        response = self.client.get("/api/sample")
        self.assertEqual(response.status_code, 200)
        dataset = response.json()
        self.assertEqual(dataset["row_count"], 9)
        self.assertEqual(len(dataset["rows"]), 9)
        self.assertEqual([row["method"] for row in dataset["methods"]], [
            "raw_5x5_pooled", "fg_5x5_pooled", "fg_5x5_max_view"
        ])
        pooled, strongest = dataset["methods"][1:]
        self.assertEqual(round(pooled["recall"] * 100, 2), 67.84)
        self.assertEqual(round(strongest["single_view_recall"] * 100, 2), 57.47)
        self.assertEqual(round(strongest["fpr"] * 100, 2), 1.07)

    def test_template_download_does_not_import(self):
        response = self.client.get("/api/template")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, SAMPLE.read_bytes())
        self.assertTrue(response.headers["content-type"].startswith("text/csv"))
        self.assertIn('filename="manta_20k.csv"', response.headers["content-disposition"])
        self.assertEqual(self.client.get("/api/datasets").json(), [])

    def test_duplicate_import_preserves_history_and_initial_order(self):
        dataset = self.upload(RUNS).json()
        url = f"/api/datasets/{dataset['id']}/reviews"
        review = self.client.post(url, json={"method": "A", "reason": "  选择总体召回较高的方案  "})
        self.assertEqual(review.status_code, 201)
        self.assertEqual(review.json()["reason"], "选择总体召回较高的方案")
        self.assertEqual(datetime.fromisoformat(review.json()["created_at"]).utcoffset(), timedelta(0))
        reordered = "\ufeffmethod,seed,recall,fpr,single_view_recall\r\n B,0,.9,0,.60\r\nA,0,1,.01,.4\r\n"
        duplicate = self.upload(reordered, "新文件.CSV").json()
        self.assertEqual(duplicate, {**dataset, "reviews": [review.json()]})
        self.assertEqual(len(self.client.get("/api/datasets").json()), 1)

    def test_reviews_survive_restart_and_stay_with_their_dataset(self):
        dataset = self.upload(RUNS).json()
        url = f"/api/datasets/{dataset['id']}"
        first = self.client.post(url + "/reviews", json={"method": "A", "reason": "初审"}).json()
        second = self.client.post(url + "/reviews", json={"method": "B", "reason": "复审"}).json()
        different = self.upload(RUNS.replace(".01", ".02")).json()
        self.assertEqual(different["reviews"], [])
        with TestClient(create_app(self.path)) as restarted:
            self.assertEqual(restarted.get(url).json()["reviews"], [second, first])
            datasets = restarted.get("/api/datasets").json()
            self.assertEqual([entry["review_count"] for entry in datasets], [0, 2])
            self.assertEqual(datasets[0]["id"], different["id"])

    def test_invalid_inputs_leave_no_dataset(self):
        invalid = [
            (RUNS.replace("recall,", "precision,", 1), "表头"),
            (RUNS.replace("0,B", "1,B"), "seed"),
            (RUNS + "0,A,1,.4,.01\n", "重复"),
            (RUNS.replace("0,A", "-1,A"), "seed"),
            (RUNS.replace("0,A", "0,<script>"), "method"),
            (RUNS.replace("0,A", '0,"A\r\nB"'), "method"),
            (RUNS.replace(".01", "NaN"), "fpr"),
            (RUNS.replace(".01", "1e999"), "fpr"),
            (RUNS.replace(".01", "1.1"), "fpr"),
            (RUNS.replace(".01", "-0.1"), "fpr"),
            (RUNS.replace(".01", ".01,0"), "列数"),
            (HEADER + "0,A,1,0,0", "两个"),
            (HEADER + "".join(f"0,M{i},1,0,0\n" for i in range(13)), "12"),
            (b"\xff\xfe", "UTF-8"),
        ]
        for content, message in invalid:
            with self.subTest(message=message):
                response = self.upload(content)
                self.assertEqual(response.status_code, 422)
                self.assertIn(message, response.json()["detail"])
        self.assertEqual(self.upload(RUNS, "input.txt").status_code, 422)
        self.assertEqual(self.upload(b"a" * (MAX_BYTES + 1)).status_code, 413)
        self.assertEqual(self.client.get("/api/datasets").json(), [])

    def test_invalid_reviews_do_not_change_history(self):
        dataset = self.upload(RUNS).json()
        url = f"/api/datasets/{dataset['id']}"
        for body in [
            {"method": "C", "reason": "复审"},
            {"method": "B", "reason": "  "},
            {"method": "A", "reason": "字" * 501},
            {"method": "A"},
        ]:
            with self.subTest(body=body):
                response = self.client.post(url + "/reviews", json=body)
                self.assertEqual(response.status_code, 422)
                self.assertIsInstance(response.json()["detail"], str)
        self.assertEqual(self.client.get(url).json()["reviews"], [])
        self.assertEqual(self.client.get("/api/datasets/missing").status_code, 404)


if __name__ == "__main__":
    unittest.main()
