"""BioImagingMCP structural biology server: PDB and mmCIF (Biopython)."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import open_text, optional, require_file


def _first_model(path: str) -> Any:
    source = require_file(path)
    pdb = optional("Bio.PDB", "structure")
    name = source.name.lower().removesuffix(".gz")
    parser = pdb.MMCIFParser(QUIET=True) if name.endswith((".cif", ".mmcif")) else pdb.PDBParser(QUIET=True)
    with open_text(source) as handle:
        structure = parser.get_structure("s", handle)
    models = list(structure)
    if not models:
        raise ValueError("No atoms found in structure")
    return models[0]


def _find_atom(model: Any, chain: str, residue: int, atom: str) -> Any:
    if chain not in model:
        raise ValueError(f"Chain {chain!r} not found")
    for item in model[chain]:
        if item.id[1] == residue and item.id[2] == " " and atom in item:
            return item[atom]
    raise ValueError(f"Atom {atom} of residue {residue} in chain {chain} not found")


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Structure")

    @mcp.tool()
    def structure_summary(path: str) -> dict[str, Any]:
        """Chains, residue, water, ligand and atom counts for the first model."""
        model = _first_model(path)
        chains, ligands, waters, atoms = [], set(), 0, 0
        for chain in model:
            standard = 0
            for residue in chain:
                atoms += len(residue)
                if residue.id[0] == " ":
                    standard += 1
                elif residue.id[0] == "W":
                    waters += 1
                else:
                    ligands.add(residue.resname.strip())
            chains.append({"chain": chain.id, "residues": standard})
        return {"chains": chains, "atoms": atoms, "waters": waters, "hetero_groups": sorted(ligands)}

    @mcp.tool()
    def chain_sequences(path: str) -> dict[str, Any]:
        """Protein sequence of each chain, read from the observed residues."""
        model = _first_model(path)
        sequtils = optional("Bio.SeqUtils", "structure")
        sequences = {}
        for chain in model:
            text = "".join(
                sequtils.seq1(residue.resname) for residue in chain
                if residue.id[0] == " " and "CA" in residue
            )
            if text:
                sequences[chain.id] = text
        return {"sequences": sequences}

    @mcp.tool()
    def atom_distance(path: str, chain_a: str, residue_a: int, chain_b: str, residue_b: int,
                      atom_a: str = "CA", atom_b: str = "CA") -> dict[str, Any]:
        """Distance in angstroms between two named atoms."""
        model = _first_model(path)
        first = _find_atom(model, chain_a, residue_a, atom_a)
        second = _find_atom(model, chain_b, residue_b, atom_b)
        return {"distance_angstrom": float(first - second)}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
