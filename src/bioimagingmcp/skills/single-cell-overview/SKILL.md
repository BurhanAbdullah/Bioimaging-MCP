---
name: single-cell-overview
description: Describe an AnnData (.h5ad) single-cell file and its quality metrics.
keywords: single.cell|h5ad|anndata|cell types?
---
# Describe a single-cell dataset

1. Call `anndata_summary` for the matrix size and the annotation columns.
2. Call `qc_metrics`.
3. Call `obs_value_counts` on columns that look like sample, batch, cluster or cell type.
4. Report cell and gene numbers, counts per group and any group too small to compare.

Check whether the matrix holds raw counts or transformed values before you interpret totals.
