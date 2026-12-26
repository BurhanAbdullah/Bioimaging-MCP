---
name: variant-review
description: Summarize and sanity check a VCF file of genetic variants.
keywords: variant|\bvcf\b|ts/tv
---
# Review a VCF

1. Call `variant_summary` on the file.
2. Report the total count, variant types, the fraction passing filters and Ts/Tv.
3. Compare Ts/Tv with what the data type would suggest. Whole human genomes are usually near 2.0 and exomes nearer 3.0. A much lower value often means false positives. Other organisms differ.
4. If few variants pass, say which filters the file declares and ask what the caller settings were.

Do not give a clinical meaning to any variant. These tools summarize a file and do not interpret disease risk.
