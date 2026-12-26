---
name: sequencing-qc
description: Quality check FASTQ reads or a FASTA file.
keywords: fastq|read quality|sequencing qc|q30|gc content
---
# Check sequencing quality

1. Call `sequence_stats` with the right file format.
2. Report read count, length range, GC fraction and, for FASTQ, the quality figures returned.
3. Judge them against the experiment. Expected GC depends on the organism, and useful length depends on the platform.
4. If the record limit cut the file short, say that the figures describe only the records read.

Say that adapter content and duplication are not measured here, and suggest FastQC or fastp for those.
