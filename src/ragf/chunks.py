"""Chunking naïf : découpage du texte d'un DEU en fenêtres de taille fixe."""
from pathlib import Path

from ragf.jsonl import ecrire_jsonl, lire_jsonl


def fenetres(n_mots: int, taille: int, recouvrement: int) -> list[tuple[int, int]]:
    """Renvoie les intervalles [debut, fin) des chunks sur une séquence de n_mots mots.

    Deux fenêtres consécutives partagent `recouvrement` mots. On s'arrête dès
    qu'une fenêtre atteint la fin du texte. Le dernier chunk peut donc être plus
    court que `taille` : on le garde tel quel (choix simple pour la baseline).

    Exemple : fenetres(10, 4, 1) -> [(0, 4), (3, 7), (6, 10)]
    """
    if taille <= 0:
        raise ValueError(f"taille doit être > 0 (reçu {taille})")
    if not 0 <= recouvrement < taille:
        raise ValueError(
            f"recouvrement doit être dans [0, taille[ (reçu {recouvrement}, taille {taille})"
        )

    pas = taille - recouvrement
    intervalles = []
    debut = 0

    while debut < n_mots:
        fin = min(debut + taille, n_mots)
        intervalles.append((debut, fin))
        if fin == n_mots:
            break
        debut += pas

    return intervalles


def aplatir_mots(blocs: list[dict]) -> tuple[list[str], list[int]]:
    """Met bout à bout les mots de tous les blocs.

    Renvoie (mots, origines), où origines[i] est l'indice dans `blocs`
    du bloc dont vient mots[i].
    """

    mots = []
    origines = []

    for i, bloc in enumerate(blocs):
        mots_du_bloc = bloc["texte"].split()
        mots.extend(mots_du_bloc)
        for _ in range(len(mots_du_bloc)):
            origines.append(i)
    
    return mots, origines

def construire_chunks(blocs: list[dict], taille: int, recouvrement: int) -> list[dict]:
    """Découpe les blocs d'un DEU en chunks de taille fixe, avec leurs métadonnées.

    `blocs` : les blocs d'un seul DEU, dans l'ordre du fichier JSONL.
    Chunking naïf : on ignore la structure (un chunk peut couper un tableau ou
    chevaucher plusieurs sections). Les mots sont recollés avec des espaces, donc
    les retours à la ligne des tableaux Markdown sont perdus.
    """
    mots, origines = aplatir_mots(blocs)
    chunks = []

    for n, (debut, fin) in enumerate(fenetres(len(mots), taille, recouvrement)):
        texte = " ".join(mots[debut:fin])

        # Numéros des blocs dont viennent les mots du chunk, sans doublons, dans l'ordre
        indices = list(dict.fromkeys(origines[debut:fin]))
        blocs_du_chunk = [blocs[j] for j in indices]
        premier = blocs_du_chunk[0]
        dernier = blocs_du_chunk[-1]

        chunks.append({
            "id": f"{premier['entreprise']}_{premier['annee_rapport']}_c{n:05d}",
            "entreprise": premier["entreprise"],
            "annee_rapport": premier["annee_rapport"],
            "texte": texte,
            "page_debut": premier["page"],
            "page_fin": dernier["page"],
            "sections": list(dict.fromkeys(b["section"] for b in blocs_du_chunk)),
            "ids_blocs": [b["id"] for b in blocs_du_chunk],
        })

    return chunks


def construire_tous_chunks(dossier_blocs, dossier_chunks, taille, recouvrement):
    """Produit un fichier <entreprise>_<annee>.jsonl de chunks par fichier de blocs.

    Renvoie {nom du DEU: liste de ses chunks}, utile pour le rapport de qualité.
    """
    resultats = {}
    for chemin in sorted(Path(dossier_blocs).glob("*.jsonl")):
        chunks = construire_chunks(lire_jsonl(chemin), taille, recouvrement)
        ecrire_jsonl(chunks, Path(dossier_chunks) / chemin.name)
        resultats[chemin.stem] = chunks
    return resultats
