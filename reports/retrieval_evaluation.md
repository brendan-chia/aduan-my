# AduanMY retrieval evaluation

Dataset: `synthetic-retrieval-v1` (`36d2fdf90324dbcf422584624e12025fcf4d0a7a33f600d31310164606467541`)

The figures below are computed from explicit document/chunk relevance judgments. 
Unanswerable questions are excluded from Recall and MRR denominators but included 
in zero-result rate.

## Overall results

| Mode | R@1 | R@3 | R@5 | MRR | Zero-result rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| dense | 0.889 | 1.000 | 1.000 | 0.944 | 0.000 |
| lexical | 0.556 | 0.667 | 0.667 | 0.611 | 0.417 |
| hybrid | 0.944 | 1.000 | 1.000 | 0.972 | 0.000 |

## Results by language

### dense

| Language | R@1 | R@3 | R@5 | MRR | Zero-result rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| english | 0.833 | 1.000 | 1.000 | 0.917 | 0.000 |
| bahasa_melayu | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| mixed_bm_english | 0.833 | 1.000 | 1.000 | 0.917 | 0.000 |

### lexical

| Language | R@1 | R@3 | R@5 | MRR | Zero-result rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| english | 0.833 | 1.000 | 1.000 | 0.917 | 0.000 |
| bahasa_melayu | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| mixed_bm_english | 0.833 | 1.000 | 1.000 | 0.917 | 0.250 |

### hybrid

| Language | R@1 | R@3 | R@5 | MRR | Zero-result rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| english | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| bahasa_melayu | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| mixed_bm_english | 0.833 | 1.000 | 1.000 | 0.917 | 0.000 |

## Hybrid comparison

Hybrid does not underperform dense-only on Recall@1 or MRR for this fixed dataset.

## Regression thresholds

- PASS: `hybrid_recall_at_1` = 0.944 (minimum 0.600)
- PASS: `hybrid_recall_at_3` = 1.000 (minimum 0.900)
- PASS: `hybrid_mean_reciprocal_rank` = 0.972 (minimum 0.700)

Parameters were fixed before executing this evaluation: dense candidates=20, lexical candidates=20, final top-k=5, RRF k=60. No LLM judge is used.
