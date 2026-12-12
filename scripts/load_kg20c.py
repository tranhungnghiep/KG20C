"""Load KG20C without third-party dependencies.

    data = load_kg20c("/path/to/KG20C/data")
    data.train.labeled_triples  # [(head_label, relation_label, tail_label), ...]
    data.train.indexed_triples  # [(head_index, relation_index, tail_index), ...]
    data.entity_metadata["075CFC38"]  # Entity(id=..., name=..., type=...)

Labels remain strings, including leading zeroes. Integer maps are assigned by
sorting labels observed in TRAIN ONLY, then reused for validation and test.
Metadata can include entities/relations absent from training, but validation and
test cannot introduce unseen labels. Original row order and splits are retained.
No inverse triples, deduplication, or re-splitting is performed.

Run from the repository root: python -m scripts.load_kg20c /path/to/KG20C/data
"""

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple, Union


DEFAULT_DATASET_DIR = Path(__file__).resolve().parent.parent / "data"

LabeledTriple = Tuple[str, str, str]
IndexedTriple = Tuple[int, int, int]

# KG20C calls its venue entities "conference" in all_entity_info.txt.
RELATION_TYPES = {
    "author_in_affiliation": ("author", "affiliation"),
    "author_write_paper": ("author", "paper"),
    "paper_cite_paper": ("paper", "paper"),
    "paper_in_domain": ("paper", "domain"),
    "paper_in_venue": ("paper", "conference"),
}
ENTITY_TYPES = {kind for pair in RELATION_TYPES.values() for kind in pair}


@dataclass(frozen=True)
class Entity:
    id: str
    name: str
    type: str


@dataclass
class TripleSplit:
    """Parallel labeled and indexed rows in original file order (h, r, t)."""

    labeled_triples: List[LabeledTriple]
    indexed_triples: List[IndexedTriple]

    def __len__(self) -> int:
        return len(self.labeled_triples)


@dataclass
class KG20C:
    """Metadata, train-derived shared maps, and the three original splits."""

    entity_metadata: Dict[str, Entity]
    relation_labels: Tuple[str, ...]
    entity_to_id: Dict[str, int]
    relation_to_id: Dict[str, int]
    train: TripleSplit
    valid: TripleSplit
    test: TripleSplit


def _rows(path: Path, columns: int, header: Tuple[str, ...] = ()):
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t")
        if header and next(reader, None) != list(header):
            raise ValueError(f"{path}:1: expected TSV header {header!r}")
        for row in reader:
            line = reader.line_num
            if len(row) != columns or any(not value.strip() for value in row):
                raise ValueError(
                    f"{path}:{line}: expected {columns} nonempty tab-separated fields"
                )
            yield line, row


def load_kg20c(dataset_dir: Union[str, Path]) -> KG20C:
    """Read and validate the five KG20C files under dataset_dir.

    Raises ValueError for malformed rows, duplicate metadata IDs, unsupported
    types/relations, invalid endpoint types, or unknown labels. Missing files
    raise FileNotFoundError. The training split must contain at least one triple.
    """
    directory = Path(dataset_dir)
    entities = {}
    entity_path = directory / "all_entity_info.txt"
    for line, (label, name, kind) in _rows(entity_path, 3, ("id", "name", "type")):
        if label in entities:
            raise ValueError(f"{entity_path}:{line}: duplicate entity ID {label!r}")
        if kind not in ENTITY_TYPES:
            raise ValueError(f"{entity_path}:{line}: unsupported entity type {kind!r}")
        entities[label] = Entity(label, name, kind)

    relations = []
    relation_path = directory / "all_relation_info.txt"
    for line, (label,) in _rows(relation_path, 1, ("id",)):
        if label in relations:
            raise ValueError(f"{relation_path}:{line}: duplicate relation ID {label!r}")
        if label not in RELATION_TYPES:
            raise ValueError(f"{relation_path}:{line}: unsupported relation {label!r}")
        relations.append(label)

    labeled = {}
    for split in ("train", "valid", "test"):
        path = directory / f"{split}.txt"
        triples = []
        for line, (head, relation, tail) in _rows(path, 3):
            if head not in entities or tail not in entities:
                unknown = head if head not in entities else tail
                raise ValueError(f"{path}:{line}: unknown entity ID {unknown!r}")
            if relation not in relations:
                raise ValueError(f"{path}:{line}: unknown relation ID {relation!r}")
            actual_types = (entities[head].type, entities[tail].type)
            if actual_types != RELATION_TYPES[relation]:
                raise ValueError(
                    f"{path}:{line}: endpoint types {actual_types!r} invalid for "
                    f"{relation!r}; expected {RELATION_TYPES[relation]!r}"
                )
            triples.append((head, relation, tail))
        labeled[split] = triples

    if not labeled["train"]:
        raise ValueError(f"{directory / 'train.txt'}: training split is empty")
    train_entities = {v for h, _, t in labeled["train"] for v in (h, t)}
    train_relations = {r for _, r, _ in labeled["train"]}
    entity_to_id = {label: index for index, label in enumerate(sorted(train_entities))}
    relation_to_id = {label: index for index, label in enumerate(sorted(train_relations))}

    splits = {}
    for split, triples in labeled.items():
        indexed = []
        for line, (head, relation, tail) in enumerate(triples, start=1):
            for label, mapping, kind in (
                (head, entity_to_id, "entity"),
                (relation, relation_to_id, "relation"),
                (tail, entity_to_id, "entity"),
            ):
                if label not in mapping:
                    raise ValueError(
                        f"{directory / (split + '.txt')}:{line}: {kind} ID "
                        f"{label!r} not present in training split"
                    )
            indexed.append((entity_to_id[head], relation_to_id[relation], entity_to_id[tail]))
        splits[split] = TripleSplit(triples, indexed)

    return KG20C(
        entities, tuple(relations), entity_to_id, relation_to_id,
        splits["train"], splits["valid"], splits["test"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_dir", nargs="?", default=DEFAULT_DATASET_DIR, type=Path)
    args = parser.parse_args()
    data = load_kg20c(args.dataset_dir)
    print(f"Entities: {len(data.entity_metadata):,} ({len(data.entity_to_id):,} in training map)")
    print(f"Relations: {len(data.relation_labels):,} ({len(data.relation_to_id):,} in training map)")
    for name in ("train", "valid", "test"):
        print(f"{name}: {len(getattr(data, name)):,} triples")


if __name__ == "__main__":
    main()
