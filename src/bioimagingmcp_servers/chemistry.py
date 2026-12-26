"""BioImagingMCP cheminformatics server (RDKit)."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from bioimagingmcp.http import create_streamable_http_app
from bioimagingmcp_servers._common import ScienceServer
from bioimagingmcp_servers._common import optional


def _molecule(smiles: str) -> Any:
    if not smiles.strip() or len(smiles) > 5000:
        raise ValueError("SMILES must be 1 to 5000 characters")
    chem = optional("rdkit.Chem", "chemistry")
    molecule = chem.MolFromSmiles(smiles)
    if molecule is None:
        raise ValueError("Invalid SMILES")
    return molecule


def create_server() -> MCPServer:
    mcp = ScienceServer("BioImagingMCP-Chemistry")

    @mcp.tool()
    def molecule_descriptors(smiles: str) -> dict[str, Any]:
        """Formula, weight, logP, TPSA, H-bond counts and Lipinski violations."""
        molecule = _molecule(smiles)
        chem = optional("rdkit.Chem", "chemistry")
        descriptors = optional("rdkit.Chem.Descriptors", "chemistry")
        formula = optional("rdkit.Chem.rdMolDescriptors", "chemistry")
        lipinski = optional("rdkit.Chem.Lipinski", "chemistry")
        weight = float(descriptors.MolWt(molecule))
        logp = float(descriptors.MolLogP(molecule))
        donors = int(lipinski.NumHDonors(molecule))
        acceptors = int(lipinski.NumHAcceptors(molecule))
        return {
            "canonical_smiles": chem.MolToSmiles(molecule),
            "formula": formula.CalcMolFormula(molecule),
            "molecular_weight": weight,
            "logp": logp,
            "tpsa": float(descriptors.TPSA(molecule)),
            "h_bond_donors": donors,
            "h_bond_acceptors": acceptors,
            "rotatable_bonds": int(lipinski.NumRotatableBonds(molecule)),
            "lipinski_violations": sum((weight > 500, logp > 5, donors > 5, acceptors > 10)),
        }

    @mcp.tool()
    def substructure_match(smiles: str, smarts: str) -> dict[str, Any]:
        """Find a SMARTS pattern in a molecule and return matching atom indices."""
        molecule = _molecule(smiles)
        chem = optional("rdkit.Chem", "chemistry")
        pattern = chem.MolFromSmarts(smarts) if 0 < len(smarts) <= 1000 else None
        if pattern is None:
            raise ValueError("Invalid SMARTS")
        matches = molecule.GetSubstructMatches(pattern, maxMatches=100)
        return {"matched": bool(matches), "matches": [list(match) for match in matches]}

    @mcp.tool()
    def tanimoto_similarity(smiles_a: str, smiles_b: str) -> dict[str, Any]:
        """Tanimoto similarity of Morgan fingerprints (radius 2, 2048 bits)."""
        first, second = _molecule(smiles_a), _molecule(smiles_b)
        generator = optional("rdkit.Chem.rdFingerprintGenerator", "chemistry").GetMorganGenerator(radius=2, fpSize=2048)
        data = optional("rdkit.DataStructs", "chemistry")
        value = data.TanimotoSimilarity(generator.GetFingerprint(first), generator.GetFingerprint(second))
        return {"tanimoto": float(value), "fingerprint": "Morgan radius 2, 2048 bits"}

    return mcp


def create_http_app() -> Any:
    return create_streamable_http_app(create_server())


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
