# KG20C: A Curated Scholarly Knowledge Graph Benchmark for Link Prediction

KG20C is a curated scholarly knowledge graph derived from the Microsoft Academic Graph (MAG), covering papers, authors, affiliations, venues, and research domains from 20 leading computer science conferences. It provides fixed train/validation/test splits for link prediction and knowledge graph embedding research, with a compact schema and a TSV format similar to WN18RR and FB15k-237.

The [dataset paper](https://arxiv.org/abs/2512.21799) documents its construction, statistics, and baseline evaluation. KG20C was originally described in the author's 2020 doctoral thesis.

<p align="center">
<img alt="KG20C graph" src="./KG20C_graph.png" width=600px>
<br>
<i><b>Figure 1:</b> Overview of the KG20C knowledge graph.</i>
</p>

## Why use KG20C?

- **Scholarly domain:** complement lexical and encyclopedic benchmarks with authorship, affiliation, citation, venue, and topical relations.
- **Manageable scale:** 16,362 entities and 55,607 triples support model comparisons, ablations, and studies of parameter efficiency.
- **Fixed, audited splits:** no duplicate triples within or across splits; all validation/test entities and relations appear in training; no separate inverse-relation pairs or reversed-edge overlap between distinct relations.
- **Heterogeneous prediction tasks:** analyze performance by relation, prediction direction, and entity-type constraints, alongside aggregate accuracy.

The supplied audits check these specific properties of the released files. The benchmark uses a transductive, random-split setting.

## Construction protocol

### Scholarly data extraction

From MAG, we selected computer science papers published between 1990 and 2010 in A* conferences according to the CORE 2020 ranking. We removed conferences with fewer than 300 publications and papers with fewer than 20 recorded citations. The curated bibliographic subset, MAG20C, covers **AAAI, AAMAS, ACL, CHI, COLT, DCC, EC, FOCS, ICCV, ICDE, ICDM, ICML, ICSE, IJCAI, NIPS, SIGGRAPH, SIGIR, SIGMOD, UAI, and WWW**.

### Knowledge graph construction and splitting

KG20C represents the retained records using five entity types and five intrinsic relation types, without adding separately named inverse relations. Triples are randomly divided into fixed training, validation, and test sets, with all evaluation entities and relations represented in training. The released files are checked for duplicates, split overlap, type consistency, and inverse relationships between distinct relations.

## Content of dataset

### File format

The five dataset files are stored in **`data/`**:

| File | Content |
| --- | --- |
| `all_entity_info.txt` | Entity ID, name, and type; TSV with header `id`, `name`, `type` |
| `all_relation_info.txt` | Relation identifiers, with header `id` |
| `train.txt`, `valid.txt`, `test.txt` | Headerless TSV triples: `head_id`, `relation_id`, `tail_id` |

For example, `data/train.txt` contains:

```text
28674CFA	author_in_affiliation	075CFC38
```

This denotes an author's affiliation. IDs are strings, including leading zeroes. The metadata label `conference` corresponds to the Venue entity type.

### Statistics

| Authors | Papers | Affiliations | Venues | Domains |
| ---: | ---: | ---: | ---: | ---: |
| 8,680 | 5,047 | 692 | 20 | 1,923 |

| Entities | Relations | Train triples | Validation triples | Test triples | Total triples |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16,362 | 5 | 48,213 | 3,670 | 3,724 | 55,607 |

<details>
<summary>Relation distribution</summary>

| Relation | Head → tail types | Train | Validation | Test | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| `author_in_affiliation` | Author → Affiliation | 6,302 | 462 | 480 | 7,244 |
| `author_write_paper` | Author → Paper | 12,465 | 801 | 830 | 14,096 |
| `paper_cite_paper` | Paper → Paper | 7,382 | 602 | 599 | 8,583 |
| `paper_in_domain` | Paper → Domain | 17,776 | 1,415 | 1,446 | 20,637 |
| `paper_in_venue` | Paper → Venue | 4,288 | 390 | 369 | 5,047 |

</details>

### Verify the data

```bash
python3 scripts/compute_kg20c_statistics.py --dataset data --out generated-stats
```

The standard-library script reproduces entity counts, relation distributions, split checks, and inverse-relation checks, with TSV, JSON, and LaTeX outputs in `generated-stats/`. The WN18RR and FB15k-237 comparison values are reference constants. The script audits the released files; it does not reconstruct the original MAG extraction.

### License

The dataset is free to use for research purposes. For other uses, please follow the Microsoft Academic Graph license.

## Quick start

```bash
git clone https://github.com/tranhungnghiep/KG20C.git
cd KG20C
python3 -m scripts.load_kg20c data
```

The loader uses only the Python standard library:

```python
from scripts.load_kg20c import load_kg20c

kg = load_kg20c("data")
print(len(kg.entity_to_id), len(kg.relation_to_id))  # 16362, 5
print(kg.train.indexed_triples[0])  # (head_index, relation_index, tail_index)
```

It preserves the published splits and original string IDs, builds shared entity/relation mappings from training triples, and provides entity names and types through `kg.entity_metadata`.

With the optional [PyTorch](https://pytorch.org/get-started/locally/) or [PyKEEN](https://pykeen.readthedocs.io/en/stable/installation.html) dependencies installed:

```bash
python3 -m examples.load_pytorch data
python3 -m examples.load_pykeen data
```

The examples create tensors or triples factories with shared mappings for use in model training and evaluation.

<details>
<summary>Load with Hugging Face Datasets</summary>

With the optional `datasets` package installed:

```python
from datasets import Features, Value, load_dataset

triples = load_dataset(
    "csv",
    data_files={
        "train": "data/train.txt",
        "validation": "data/valid.txt",
        "test": "data/test.txt",
    },
    delimiter="\t",
    column_names=["head_id", "relation_id", "tail_id"],
    features=Features({
        "head_id": Value("string"),
        "relation_id": Value("string"),
        "tail_id": Value("string"),
    }),
)
```

Explicit string types preserve the original IDs. See the [loading documentation](https://huggingface.co/docs/datasets/loading).

</details>

## Baseline results

We report baseline link prediction results on KG20C using small embeddings with 100 effective dimensions: 50 × 2 for word2vec and CP<sub>h</sub>, and 10 × 10 for MEI. The [paper](https://arxiv.org/abs/2512.21799) describes the experimental setup and evaluation protocol.

Standard filtered link prediction evaluates both head and tail prediction over all entities, filtering other known true triples from train, validation, and test. Higher MRR and Hits@k are better.

| Model | Filtered MRR | Hits@1 | Hits@3 | Hits@10 |
| --- | ---: | ---: | ---: | ---: |
| Random | 0.001 | < 5e-4 | < 5e-4 | < 5e-4 |
| Word2vec | 0.068 | 0.011 | 0.070 | 0.177 |
| CP<sub>h</sub> | 0.215 | 0.148 | 0.234 | 0.348 |
| MEI | **0.230** | **0.157** | **0.258** | **0.368** |

<details>
<summary>Type-filtered results</summary>

Type-filtered evaluation additionally restricts candidates to the compatible entity type. Report it separately from standard filtered evaluation.

| Model | Type-filtered MRR | Hits@1 | Hits@3 | Hits@10 |
| --- | ---: | ---: | ---: | ---: |
| Random | 0.011 | 0.003 | 0.008 | 0.025 |
| Word2vec | 0.203 | 0.137 | 0.221 | 0.330 |
| CP<sub>h</sub> | 0.216 | 0.148 | 0.235 | 0.350 |
| MEI | **0.231** | **0.157** | **0.259** | **0.369** |

</details>

See the [paper](https://arxiv.org/abs/2512.21799) for hyperparameters and relation-specific results. The repository provides loading and audit utilities; baseline training runs and checkpoints are not included.

## Scope and limitations

KG20C is a compact, historical subset of computer science publications. Its venue and citation filters favor established, well-cited work, and it inherits MAG's coverage and metadata limitations. The fixed random splits support transductive link prediction; temporal or inductive tasks require separate protocols.

This release provides **KG20C only**. The KG20C-QA extension discussed in earlier preprint versions is outside its scope.

## How to cite

If you use KG20C in your research, please cite the dataset paper:

*Hung-Nghiep Tran and Atsuhiro Takasu. [KG20C: A Curated Scholarly Knowledge Graph Benchmark for Link Prediction](https://arxiv.org/abs/2512.21799). arXiv:2512.21799, 2025. doi: 10.48550/arXiv.2512.21799.*

```bibtex
@misc{tran_kg20c_2025,
  title  = {{KG20C}: A Curated Scholarly Knowledge Graph Benchmark for Link Prediction},
  author = {Tran, Hung-Nghiep and Takasu, Atsuhiro},
  year   = {2025},
  eprint = {2512.21799},
  archivePrefix = {arXiv},
  primaryClass = {cs.IR},
  doi    = {10.48550/arXiv.2512.21799},
  url    = {https://arxiv.org/abs/2512.21799}
}
```

Related work and dataset provenance:

- **Dataset origin:** Hung-Nghiep Tran, *Multi-Relational Embedding for Knowledge Graph Representation and Analysis*, PhD Thesis, SOKENDAI, 2020.
- **Scholarly application:** [Exploring Scholarly Data by Semantic Query on Knowledge Graph Embedding Space](https://arxiv.org/abs/1909.08191), TPDL 2019.
- **MEI model:** [Multi-Partition Embedding Interaction with Block Term Format for Knowledge Graph Completion](https://arxiv.org/abs/2006.16365), ECAI 2020.
- **MEIM model:** [MEIM: Multi-partition Embedding Interaction Beyond Block Term Format for Efficient and Expressive Link Prediction](https://arxiv.org/abs/2209.15597), IJCAI 2022.
- **MAG source:** [An Overview of Microsoft Academic Service (MAS) and Applications](https://doi.org/10.1145/2740908.2742839), WWW Companion 2015.

## See also

- [AnalyzeKGE](https://github.com/tranhungnghiep/AnalyzeKGE): earlier knowledge graph embedding experiments and analysis.
- [MEI-KGE](https://github.com/tranhungnghiep/MEI-KGE): Multi-Partition Embedding Interaction model.
