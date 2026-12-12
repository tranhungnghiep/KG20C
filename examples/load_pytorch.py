"""Run: python -m examples.load_pytorch /path/to/KG20C/data (requires torch)."""

import argparse
from scripts.load_kg20c import DEFAULT_DATASET_DIR, load_kg20c


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_dir", nargs="?", default=DEFAULT_DATASET_DIR)
    args = parser.parse_args()

    import torch
    from torch.utils.data import DataLoader, TensorDataset

    data = load_kg20c(args.dataset_dir)

    # Every tensor uses the same train-derived entity and relation maps.
    train = torch.tensor(data.train.indexed_triples, dtype=torch.long).reshape(-1, 3)
    valid = torch.tensor(data.valid.indexed_triples, dtype=torch.long).reshape(-1, 3)
    test = torch.tensor(data.test.indexed_triples, dtype=torch.long).reshape(-1, 3)
    batches = DataLoader(TensorDataset(train), batch_size=256, shuffle=True)
    (first_batch,) = next(iter(batches))
    print(f"train={tuple(train.shape)}, valid={tuple(valid.shape)}, test={tuple(test.shape)}")
    print(f"First training batch: {tuple(first_batch.shape)}, dtype={first_batch.dtype}")


if __name__ == "__main__":
    main()
