"""Run: KG20C_DATASET_DIR=/path/to/KG20C/data python -m unittest discover -s tests -v."""

import csv
import os
from pathlib import Path
import tempfile
import unittest

from scripts.load_kg20c import load_kg20c


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.write("all_entity_info.txt", "id\tname\ttype\n0001\tAlice\tauthor\n0002\tPaper\tpaper\n0003\tVenue\tconference\n0004\tUnused paper\tpaper\n")
        self.write("all_relation_info.txt", "id\nauthor_write_paper\npaper_in_venue\npaper_cite_paper\n")
        self.write("train.txt", "0002\tpaper_in_venue\t0003\n0001\tauthor_write_paper\t0002\n")
        self.write("valid.txt", "0001\tauthor_write_paper\t0002\n")
        self.write("test.txt", "0002\tpaper_in_venue\t0003\n")

    def write(self, filename, content):
        (self.path / filename).write_text(content, encoding="utf-8")

    def test_preserves_labels_order_and_train_only_shared_maps(self):
        data = load_kg20c(self.path)
        self.assertEqual(data.entity_metadata["0001"].name, "Alice")
        self.assertEqual(data.entity_to_id, {"0001": 0, "0002": 1, "0003": 2})
        self.assertEqual(data.relation_to_id, {"author_write_paper": 0, "paper_in_venue": 1})
        self.assertNotIn("0004", data.entity_to_id)
        self.assertNotIn("paper_cite_paper", data.relation_to_id)
        self.assertEqual(data.train.labeled_triples[0], ("0002", "paper_in_venue", "0003"))
        self.assertEqual(data.train.indexed_triples, [(1, 1, 2), (0, 0, 1)])
        self.assertEqual(data.valid.indexed_triples, [(0, 0, 1)])
        self.assertEqual(data.test.indexed_triples, [(1, 1, 2)])

    def test_duplicate_triples_and_empty_evaluation_split_are_preserved(self):
        self.write("valid.txt", "0001\tauthor_write_paper\t0002\n" * 2)
        self.write("test.txt", "")
        data = load_kg20c(self.path)
        self.assertEqual(len(data.valid), 2)
        self.assertEqual(data.valid.labeled_triples[0], data.valid.labeled_triples[1])
        self.assertEqual(data.test.indexed_triples, [])

    def test_malformed_rows(self):
        for content in ("0001\tauthor_write_paper\n", "0001\t\t0002\n", "\n", "0001\tauthor_write_paper\t0002\textra\n"):
            with self.subTest(content=content):
                self.write("valid.txt", content)
                with self.assertRaisesRegex(ValueError, "valid.txt:1: expected 3"):
                    load_kg20c(self.path)

    def test_unknown_entity_and_relation(self):
        for content, message in (
            ("9999\tauthor_write_paper\t0002\n", "unknown entity ID '9999'"),
            ("0001\tunknown_relation\t0002\n", "unknown relation ID 'unknown_relation'"),
        ):
            with self.subTest(content=content):
                self.write("valid.txt", content)
                with self.assertRaisesRegex(ValueError, message):
                    load_kg20c(self.path)

    def test_held_out_entity_must_be_in_training(self):
        self.write("valid.txt", "0001\tauthor_write_paper\t0004\n")
        with self.assertRaisesRegex(ValueError, "entity ID '0004' not present in training"):
            load_kg20c(self.path)

    def test_held_out_relation_must_be_in_training(self):
        self.write("test.txt", "0002\tpaper_cite_paper\t0002\n")
        with self.assertRaisesRegex(ValueError, "relation ID 'paper_cite_paper' not present in training"):
            load_kg20c(self.path)

    def test_wrong_endpoint_types(self):
        self.write("valid.txt", "0002\tauthor_write_paper\t0001\n")
        with self.assertRaisesRegex(ValueError, "endpoint types.*invalid"):
            load_kg20c(self.path)

    def test_metadata_header_duplicates_and_types(self):
        cases = (
            ("all_entity_info.txt", "id\tname\n", "expected TSV header"),
            ("all_entity_info.txt", "id\tname\ttype\n0001\tAlice\tauthor\n0001\tBob\tauthor\n", "duplicate entity ID"),
            ("all_entity_info.txt", "id\tname\ttype\n0001\tAlice\tperson\n", "unsupported entity type"),
            ("all_relation_info.txt", "id\nunknown\n", "unsupported relation"),
            ("all_relation_info.txt", "id\nauthor_write_paper\nauthor_write_paper\n", "duplicate relation ID"),
        )
        originals = {name: (self.path / name).read_text() for name in ("all_entity_info.txt", "all_relation_info.txt")}
        for filename, content, message in cases:
            with self.subTest(filename=filename, message=message):
                self.write(filename, content)
                with self.assertRaisesRegex(ValueError, message):
                    load_kg20c(self.path)
                self.write(filename, originals[filename])

    def test_empty_training_and_missing_file(self):
        self.write("train.txt", "")
        with self.assertRaisesRegex(ValueError, "training split is empty"):
            load_kg20c(self.path)
        (self.path / "train.txt").unlink()
        with self.assertRaises(FileNotFoundError):
            load_kg20c(self.path)


@unittest.skipUnless(os.environ.get("KG20C_DATASET_DIR"), "set KG20C_DATASET_DIR for real-dataset checks")
class RealDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ["KG20C_DATASET_DIR"])
        cls.data = load_kg20c(cls.path)

    def test_exact_original_counts_and_split_rows(self):
        self.assertEqual(len(self.data.entity_metadata), 16362)
        self.assertEqual(len(self.data.relation_labels), 5)
        for name, count in (("train", 48213), ("valid", 3670), ("test", 3724)):
            with self.subTest(split=name):
                split = getattr(self.data, name)
                self.assertEqual(len(split), count)
                with (self.path / f"{name}.txt").open(encoding="utf-8", newline="") as handle:
                    original = [tuple(row) for row in csv.reader(handle, delimiter="\t")]
                self.assertEqual(split.labeled_triples, original)

    def test_shared_train_derived_maps_and_round_trip(self):
        data = self.data
        train_entities = {v for h, _, t in data.train.labeled_triples for v in (h, t)}
        train_relations = {r for _, r, _ in data.train.labeled_triples}
        self.assertEqual(data.entity_to_id, {x: i for i, x in enumerate(sorted(train_entities))})
        self.assertEqual(data.relation_to_id, {x: i for i, x in enumerate(sorted(train_relations))})
        self.assertIn("075CFC38", data.entity_to_id)
        for name in ("train", "valid", "test"):
            split = getattr(data, name)
            expected = [(data.entity_to_id[h], data.relation_to_id[r], data.entity_to_id[t]) for h, r, t in split.labeled_triples]
            self.assertEqual(split.indexed_triples, expected)


if __name__ == "__main__":
    unittest.main()
