#!/usr/bin/env python3
"""Recompute KG20C dataset statistics and integrity-audit tables."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path


SPLIT_NAMES = ("train", "valid", "test")
ENTITY_TYPE_ORDER = ("paper", "author", "affiliation", "conference", "domain")
ENTITY_TYPE_LABELS = {
    "paper": "Paper",
    "author": "Author",
    "affiliation": "Affiliation",
    "conference": "Venue",
    "domain": "Domain",
}
REFERENCE_BENCHMARKS = (
    {
        "dataset": "WN18RR",
        "entities": 40943,
        "relations": 11,
        "train": 86835,
        "valid": 3034,
        "test": 3134,
    },
    {
        "dataset": "FB15k-237",
        "entities": 14541,
        "relations": 237,
        "train": 272115,
        "valid": 17535,
        "test": 20466,
    },
)


@dataclass(frozen=True, order=True)
class Triple:
    head_id: str
    relation_id: str
    tail_id: str


@dataclass(frozen=True)
class DatasetBundle:
    entity_types: dict[str, str]
    relations: list[str]
    triples_by_split: dict[str, list[Triple]]


class DatasetFormatError(ValueError):
    pass


def read_entities(dataset_dir: Path) -> dict[str, str]:
    entity_path = dataset_dir / "all_entity_info.txt"
    entity_types: dict[str, str] = {}
    with entity_path.open(newline="", encoding="utf-8") as entity_file:
        reader = csv.DictReader(entity_file, delimiter="\t")
        expected_fields = ["id", "name", "type"]
        if reader.fieldnames != expected_fields:
            raise DatasetFormatError(
                f"{entity_path} header must be {expected_fields}, got {reader.fieldnames}"
            )
        for line_number, row in enumerate(reader, start=2):
            entity_id = row["id"]
            entity_type = row["type"]
            if not entity_id:
                raise DatasetFormatError(f"{entity_path}:{line_number} has an empty entity id")
            if entity_id in entity_types:
                raise DatasetFormatError(f"{entity_path}:{line_number} duplicates entity id {entity_id}")
            entity_types[entity_id] = entity_type
    return entity_types


def read_relations(dataset_dir: Path) -> list[str]:
    relation_path = dataset_dir / "all_relation_info.txt"
    with relation_path.open(newline="", encoding="utf-8") as relation_file:
        reader = csv.reader(relation_file, delimiter="\t")
        rows = list(reader)
    if not rows or rows[0] != ["id"]:
        raise DatasetFormatError(f"{relation_path} header must be ['id']")
    relations = [row[0] for row in rows[1:] if row]
    duplicate_relations = [relation_id for relation_id, count in Counter(relations).items() if count > 1]
    if duplicate_relations:
        raise DatasetFormatError(f"duplicate relation ids: {duplicate_relations}")
    return relations


def read_triples(dataset_dir: Path, split_name: str) -> list[Triple]:
    split_path = dataset_dir / f"{split_name}.txt"
    triples: list[Triple] = []
    with split_path.open(newline="", encoding="utf-8") as split_file:
        reader = csv.reader(split_file, delimiter="\t")
        for line_number, row in enumerate(reader, start=1):
            if len(row) != 3:
                raise DatasetFormatError(f"{split_path}:{line_number} must have 3 columns, got {len(row)}")
            head_id, relation_id, tail_id = row
            triples.append(Triple(head_id=head_id, relation_id=relation_id, tail_id=tail_id))
    return triples


def load_dataset(dataset_dir: Path) -> DatasetBundle:
    entity_types = read_entities(dataset_dir)
    relations = read_relations(dataset_dir)
    triples_by_split = {split_name: read_triples(dataset_dir, split_name) for split_name in SPLIT_NAMES}
    return DatasetBundle(entity_types=entity_types, relations=relations, triples_by_split=triples_by_split)


def entity_count_rows(entity_types: dict[str, str]) -> list[dict[str, object]]:
    counts_by_type = Counter(entity_types.values())
    rows: list[dict[str, object]] = []
    for entity_type in ENTITY_TYPE_ORDER:
        rows.append(
            {
                "type": entity_type,
                "paper_label": ENTITY_TYPE_LABELS.get(entity_type, entity_type.title()),
                "count": counts_by_type[entity_type],
            }
        )
    unexpected_types = sorted(set(counts_by_type) - set(ENTITY_TYPE_ORDER))
    for entity_type in unexpected_types:
        rows.append({"type": entity_type, "paper_label": entity_type.title(), "count": counts_by_type[entity_type]})
    return rows


def split_integrity_rows(bundle: DatasetBundle) -> list[dict[str, object]]:
    train_entities = {entity_id for triple in bundle.triples_by_split["train"] for entity_id in (triple.head_id, triple.tail_id)}
    train_relations = {triple.relation_id for triple in bundle.triples_by_split["train"]}
    previous_triples: set[Triple] = set()
    relation_set = set(bundle.relations)
    rows: list[dict[str, object]] = []

    for split_name in SPLIT_NAMES:
        triples = bundle.triples_by_split[split_name]
        unique_triples = set(triples)
        split_entities = {entity_id for triple in triples for entity_id in (triple.head_id, triple.tail_id)}
        split_relations = {triple.relation_id for triple in triples}
        unknown_entities = sorted(split_entities - set(bundle.entity_types))
        unknown_relations = sorted(split_relations - relation_set)
        rows.append(
            {
                "split": split_name.title(),
                "triples": len(triples),
                "entities": len(split_entities),
                "relations": len(split_relations),
                "duplicate_triples": len(triples) - len(unique_triples),
                "overlap_with_previous_splits": len(unique_triples & previous_triples),
                "new_entities_not_in_train": 0 if split_name == "train" else len(split_entities - train_entities),
                "new_relations_not_in_train": 0 if split_name == "train" else len(split_relations - train_relations),
                "unknown_entity_mentions": len(unknown_entities),
                "unknown_relations": len(unknown_relations),
            }
        )
        previous_triples.update(unique_triples)
    return rows


def format_type_signature(head_type: str, tail_type: str) -> str:
    head_label = ENTITY_TYPE_LABELS.get(head_type, head_type.title())
    tail_label = ENTITY_TYPE_LABELS.get(tail_type, tail_type.title())
    return f"{head_label}, {tail_label}"


def relation_distribution_rows(bundle: DatasetBundle) -> list[dict[str, object]]:
    relation_split_counts: dict[str, Counter[str]] = defaultdict(Counter)
    relation_signature_counts: dict[str, Counter[tuple[str, str]]] = defaultdict(Counter)
    total_triples = sum(len(bundle.triples_by_split[split_name]) for split_name in SPLIT_NAMES)

    for split_name, triples in bundle.triples_by_split.items():
        for triple in triples:
            relation_split_counts[triple.relation_id][split_name] += 1
            head_type = bundle.entity_types.get(triple.head_id, "unknown")
            tail_type = bundle.entity_types.get(triple.tail_id, "unknown")
            relation_signature_counts[triple.relation_id][(head_type, tail_type)] += 1

    rows: list[dict[str, object]] = []
    for relation_id in bundle.relations:
        split_counts = relation_split_counts[relation_id]
        total_count = sum(split_counts[split_name] for split_name in SPLIT_NAMES)
        signatures = relation_signature_counts[relation_id].most_common()
        signature_text = "; ".join(
            f"{format_type_signature(head_type, tail_type)} ({count})" if len(signatures) > 1 else format_type_signature(head_type, tail_type)
            for (head_type, tail_type), count in signatures
        )
        rows.append(
            {
                "relation": relation_id,
                "type_signature": signature_text,
                "train": split_counts["train"],
                "valid": split_counts["valid"],
                "test": split_counts["test"],
                "total": total_count,
                "ratio_percent": f"{(100 * total_count / total_triples):.1f}",
            }
        )
    return rows


def benchmark_comparison_rows(bundle: DatasetBundle) -> list[dict[str, object]]:
    rows = [
        {
            "dataset": "KG20C",
            "entities": len(bundle.entity_types),
            "relations": len(bundle.relations),
            "train": len(bundle.triples_by_split["train"]),
            "valid": len(bundle.triples_by_split["valid"]),
            "test": len(bundle.triples_by_split["test"]),
        }
    ]
    rows.extend(dict(reference_row) for reference_row in REFERENCE_BENCHMARKS)
    return rows


def inverse_relation_audit_rows(bundle: DatasetBundle) -> list[dict[str, object]]:
    pairs_by_relation: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for triples in bundle.triples_by_split.values():
        for triple in triples:
            pairs_by_relation[triple.relation_id].add((triple.head_id, triple.tail_id))

    rows: list[dict[str, object]] = []
    for first_relation, second_relation in combinations(bundle.relations, 2):
        first_pairs = pairs_by_relation[first_relation]
        second_pairs = pairs_by_relation[second_relation]
        first_reverse_overlap = sum((tail_id, head_id) in second_pairs for head_id, tail_id in first_pairs)
        second_reverse_overlap = sum((tail_id, head_id) in first_pairs for head_id, tail_id in second_pairs)
        exact_inverse_pair = first_pairs == {(tail_id, head_id) for head_id, tail_id in second_pairs}
        rows.append(
            {
                "relation_a": first_relation,
                "relation_b": second_relation,
                "relation_a_edges": len(first_pairs),
                "relation_b_edges": len(second_pairs),
                "a_reverse_edges_in_b": first_reverse_overlap,
                "b_reverse_edges_in_a": second_reverse_overlap,
                "exact_inverse_pair": int(exact_inverse_pair),
            }
        )
    return rows


def write_tsv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=list(rows[0].keys()), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def latex_int(value: object) -> str:
    return f"{int(value):,}".replace(",", "{,}")


def latex_relation_name(relation_id: object) -> str:
    return str(relation_id).replace("_", "\\_")


def write_latex_tables(path: Path, split_rows: list[dict[str, object]], relation_rows: list[dict[str, object]], benchmark_rows: list[dict[str, object]]) -> None:
    row_end = chr(92) * 2
    command_prefix = chr(92)
    lines = ["% Auto-generated by scripts/compute_kg20c_statistics.py", ""]
    lines.extend(
        [
            "% Split integrity rows",
            f"Split & Triples & Ent. & Rel. & Dup. & Overlap & New ent. {row_end}",
        ]
    )
    for row in split_rows:
        overlap = "--" if row["split"] == "Train" else str(row["overlap_with_previous_splits"])
        new_entities = "--" if row["split"] == "Train" else str(row["new_entities_not_in_train"])
        lines.append(
            f"{row['split']} & {latex_int(row['triples'])} & {latex_int(row['entities'])} & "
            f"{latex_int(row['relations'])} & {row['duplicate_triples']} & {overlap} & {new_entities} {row_end}"
        )
    lines.append("")
    lines.extend(
        [
            "% Relation distribution rows",
            f"Relation & Type signature & Train & Valid & Test & Total & Ratio {row_end}",
        ]
    )
    for row in relation_rows:
        lines.append(
            f"{latex_relation_name(row['relation'])} & {row['type_signature']} & "
            f"{latex_int(row['train'])} & {latex_int(row['valid'])} & {latex_int(row['test'])} & "
            f"{latex_int(row['total'])} & {row['ratio_percent']}{command_prefix}% {row_end}"
        )
    lines.append("")
    lines.extend(
        [
            "% Benchmark comparison rows",
            f"Dataset & $|{command_prefix}gE|$ & $|{command_prefix}gR|$ & Train & Valid & Test {row_end}",
        ]
    )
    for row in benchmark_rows:
        lines.append(
            f"{row['dataset']} & {latex_int(row['entities'])} & {latex_int(row['relations'])} & "
            f"{latex_int(row['train'])} & {latex_int(row['valid'])} & {latex_int(row['test'])} {row_end}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

def build_summary(
    bundle: DatasetBundle,
    entity_rows: list[dict[str, object]],
    split_rows: list[dict[str, object]],
    relation_rows: list[dict[str, object]],
    inverse_rows: list[dict[str, object]],
) -> dict[str, object]:
    total_triples = sum(len(bundle.triples_by_split[split_name]) for split_name in SPLIT_NAMES)
    exact_inverse_pairs = [row for row in inverse_rows if row["exact_inverse_pair"]]
    maximum_reverse_overlap = max(
        [max(int(row["a_reverse_edges_in_b"]), int(row["b_reverse_edges_in_a"])) for row in inverse_rows],
        default=0,
    )
    return {
        "entities": len(bundle.entity_types),
        "relations": len(bundle.relations),
        "triples": total_triples,
        "entity_type_counts": entity_rows,
        "split_integrity": split_rows,
        "relation_distribution": relation_rows,
        "exact_inverse_relation_pair_count": len(exact_inverse_pairs),
        "maximum_cross_relation_reverse_overlap": maximum_reverse_overlap,
    }


def print_summary(summary: dict[str, object]) -> None:
    print("KG20C statistics")
    print(f"  entities: {summary['entities']:,}")
    print(f"  relations: {summary['relations']:,}")
    print(f"  triples: {summary['triples']:,}")
    print("  split triples:")
    for row in summary["split_integrity"]:
        print(f"    {row['split']}: {int(row['triples']):,}")
    print("  relation totals:")
    for row in summary["relation_distribution"]:
        print(f"    {row['relation']}: {int(row['total']):,} ({row['ratio_percent']}%)")
    print(f"  exact inverse relation pairs: {summary['exact_inverse_relation_pair_count']}")
    print(f"  max cross-relation reverse overlap: {summary['maximum_cross_relation_reverse_overlap']}")


def parse_args() -> argparse.Namespace:
    default_dataset_dir = Path(__file__).resolve().parent.parent / "data"
    parser = argparse.ArgumentParser(description="Compute KG20C release statistics from TSV files.")
    parser.add_argument("--dataset", type=Path, default=default_dataset_dir, help="Directory containing all_entity_info.txt, all_relation_info.txt, train.txt, valid.txt, and test.txt.")
    parser.add_argument("--out", type=Path, help="Optional directory for TSV, JSON, and LaTeX table outputs.")
    parser.add_argument("--no-latex", action="store_true", help="Skip writing latex_table_rows.tex when --out is provided.")
    parser.add_argument("--quiet", action="store_true", help="Do not print the console summary.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    bundle = load_dataset(args.dataset)
    entity_rows = entity_count_rows(bundle.entity_types)
    split_rows = split_integrity_rows(bundle)
    relation_rows = relation_distribution_rows(bundle)
    benchmark_rows = benchmark_comparison_rows(bundle)
    inverse_rows = inverse_relation_audit_rows(bundle)
    summary = build_summary(bundle, entity_rows, split_rows, relation_rows, inverse_rows)

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        write_tsv(args.out / "entity_type_counts.tsv", entity_rows)
        write_tsv(args.out / "split_integrity.tsv", split_rows)
        write_tsv(args.out / "relation_distribution.tsv", relation_rows)
        write_tsv(args.out / "benchmark_comparison.tsv", benchmark_rows)
        write_tsv(args.out / "inverse_relation_audit.tsv", inverse_rows)
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        if not args.no_latex:
            write_latex_tables(args.out / "latex_table_rows.tex", split_rows, relation_rows, benchmark_rows)

    if not args.quiet:
        print_summary(summary)


if __name__ == "__main__":
    main()