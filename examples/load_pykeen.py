"""Run: python -m examples.load_pykeen /path/to/KG20C/data (requires pykeen).

API: https://pykeen.readthedocs.io/en/stable/api/pykeen.triples.TriplesFactory.html
"""

import argparse
from scripts.load_kg20c import DEFAULT_DATASET_DIR, load_kg20c


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_dir", nargs="?", default=DEFAULT_DATASET_DIR)
    args = parser.parse_args()

    import torch
    from pykeen.triples import TriplesFactory

    data = load_kg20c(args.dataset_dir)

    # Construct directly from mapped triples to preserve every original row and
    # avoid factory-side label filtering or re-splitting. No model is trained.
    def factory(split):
        return TriplesFactory(
            mapped_triples=torch.tensor(split.indexed_triples, dtype=torch.long).reshape(-1, 3),
            entity_to_id=data.entity_to_id,
            relation_to_id=data.relation_to_id,
            create_inverse_triples=False,
        )

    train, valid, test = (factory(split) for split in (data.train, data.valid, data.test))
    print(f"train={train.num_triples}, valid={valid.num_triples}, test={test.num_triples}")
    assert train.entity_to_id == valid.entity_to_id == test.entity_to_id
    assert train.relation_to_id == valid.relation_to_id == test.relation_to_id


if __name__ == "__main__":
    main()
