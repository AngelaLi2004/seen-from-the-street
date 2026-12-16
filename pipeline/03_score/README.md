# 03 · Scores and spatial statistics

- `esg_scores.py`: pools the 4 headings per point, computes 7 indicators, winsorizes at 1/99,
  takes z-scores, orients them, builds equal-weight E/S/G and ESG, aggregates to block groups
  (boundary points count for both sides), and runs factor-weight robustness, KMO, and Bartlett.
  `--check` compares with the thesis results.
- `spatial_stats.py`: Global and Local Moran's I with inverse-distance weights, an 803.6 m band,
  row standardization, and 499 permutations. Pure numpy.

Outputs go to `outputs/` (git-ignored; rebuild in seconds).
