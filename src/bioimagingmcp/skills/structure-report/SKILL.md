---
name: structure-report
description: Describe a protein structure from a PDB or mmCIF file, with a picture when PyMOL is installed.
keywords: protein structure|\bpdb\b|mmcif|\bchains?\b
---
# Describe a structure

1. Call `structure_summary` for models, chains, residues and atoms.
2. Call `chain_sequences` to get each chain's sequence.
3. If PyMOL is available, call `render_structure`.
4. Use `atom_distance` only for atoms the user names or that you found in the file.

Note missing residues, multiple models and ligands. A predicted model is not an experimental structure, so ask which this is when it matters.
