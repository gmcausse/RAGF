"""Embeddings des chunks avec bge-m3 : calcul et enregistrement sur disque.

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.embeddings
    python -m ragf.embeddings --chunks data/interim/chunks/naif_500_50   (autre configuration)

Sortie : data/processed/embeddings/<configuration de chunks>__<modèle>/, avec pour chaque DEU
    <nom>.ids.json  la liste des identifiants de chunks, dans l'ordre
    <nom>.npy       la matrice des vecteurs (une ligne par chunk, même ordre), en float32
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np

from ragf.jsonl import lire_jsonl


def encoder_chunks(chunks: list[dict], modele, batch_size: int = 16) -> tuple[list[str], np.ndarray]:
    """Encode le texte de chaque chunk. Renvoie (ids, vecteurs) dans le même ordre."""

    textes = []
    ids = []
    for chunk in chunks :
        textes.append(chunk["texte"])
        ids.append(chunk["id"])
        
    vecteurs = modele.encode(
        textes,
        batch_size=batch_size,
        normalize_embeddings=True,   # norme 1 : cosinus = produit scalaire
        show_progress_bar=True,      # barre de progression, utile pour 1 000 chunks
    )

    return (ids, vecteurs)


def construire_embeddings(dossier_chunks, dossier_sortie, modele, batch_size: int = 16) -> list[str]:
    """Encode chaque fichier de chunks et enregistre <nom>.ids.json puis <nom>.npy.

    Un DEU déjà encodé (fichier .npy présent) est sauté : on peut relancer après une interruption.
    Renvoie les noms des DEU encodés pendant cet appel.
    """
    dossier_sortie = Path(dossier_sortie)
    dossier_sortie.mkdir(parents=True, exist_ok=True)
    encodes = []

    for chemin in sorted(Path(dossier_chunks).glob("*.jsonl")):
        chemin_npy = dossier_sortie / f"{chemin.stem}.npy"
        if chemin_npy.exists():  # déjà fait lors d'un lancement précédent
            continue

        ids, vecteurs = encoder_chunks(lire_jsonl(chemin), modele, batch_size)

        # Ordre d'écriture : les ids d'abord, le .npy en dernier. La présence du .npy veut dire
        # « ce DEU est terminé » : si le programme s'arrête entre les deux, le .npy n'existe pas
        # et le DEU sera recalculé au prochain lancement.
        (dossier_sortie / f"{chemin.stem}.ids.json").write_text(json.dumps(ids), encoding="utf-8")
        tmp = dossier_sortie / f"{chemin.stem}.npy.tmp"
        with open(tmp, "wb") as f:  # fichier temporaire puis renommage, comme ecrire_jsonl
            np.save(f, vecteurs.astype(np.float32))
        tmp.replace(chemin_npy)
        encodes.append(chemin.stem)

    return encodes


def charger_embeddings(dossier_sortie, nom: str) -> tuple[list[str], np.ndarray]:
    """Relit (ids, vecteurs) d'un DEU et vérifie qu'ils sont alignés."""
    dossier_sortie = Path(dossier_sortie)
    ids = json.loads((dossier_sortie / f"{nom}.ids.json").read_text(encoding="utf-8"))
    vecteurs = np.load(dossier_sortie / f"{nom}.npy")
    if len(ids) != len(vecteurs):
        raise ValueError(f"{nom} : {len(ids)} identifiants pour {len(vecteurs)} vecteurs")
    return ids, vecteurs


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--chunks", type=Path, default=Path("data/interim/chunks/naif_350_35"))
    parser.add_argument("--sortie", type=Path, default=Path("data/processed/embeddings"))
    parser.add_argument("--modele", default="BAAI/bge-m3")
    parser.add_argument("--device", default="mps", help="mps (GPU du Mac) ou cpu")
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()

    # Import ici et pas en haut du module : les tests et les autres modules peuvent importer
    # ragf.embeddings sans charger sentence-transformers (lent).
    from sentence_transformers import SentenceTransformer

    # Un dossier par couple (chunks, modèle) : impossible de mélanger des vecteurs et les mauvais chunks
    dossier_sortie = args.sortie / f"{args.chunks.name}__{args.modele.split('/')[-1]}"
    print(f"Chunks : {args.chunks}\nSortie : {dossier_sortie}")

    t0 = time.time()
    modele = SentenceTransformer(args.modele, device=args.device)
    encodes = construire_embeddings(args.chunks, dossier_sortie, modele, args.batch_size)
    print(f"{len(encodes)} DEU encodés ({', '.join(encodes) or 'aucun, tout était déjà fait'}) "
          f"en {(time.time() - t0) / 60:.1f} min.")


if __name__ == "__main__":
    main()
