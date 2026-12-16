"""Découpage des DEU en chunks.

Deux stratégies, comparées dans eval/ablation.csv :
- naïve (construire_chunks) : fenêtres glissantes de taille fixe sur le texte mis bout à bout ;
- par structure (construire_chunks_structures) : un chunk ne mélange jamais deux sections, ne coupe
  jamais un bloc (paragraphe, tableau) sauf s'il est trop long à lui seul, et peut commencer par un
  titre de contexte (entreprise, DEU, contexte de page, derniers titres de section).
La taille maximale (en mots, comptés comme dans le découpage naïf) est la même pour les deux : des
chunks plus gros couvriraient plus de pages et feraient monter le rappel sans meilleure recherche.
"""
import re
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


# ---------------------------------------------------------------------------------------------------
# Découpage par structure
# ---------------------------------------------------------------------------------------------------

NOMS_ENTREPRISES = {"totalenergies": "TotalEnergies", "engie": "Engie", "lvmh": "LVMH"}
TITRES_DANS_ENTETE = 3       # on ne garde que les derniers titres du fil (les plus précis)
LONGUEUR_MAX_TITRE = 80      # caractères par titre dans l'en-tête
MOTIF_SEPARATEUR = r"^\|?[\s:|-]*-{3,}[\s:|-]*$"  # ligne « |---|---| » d'un tableau Markdown


def nb_mots(texte: str) -> int:
    return len(texte.split())


def entete_chunk(bloc: dict) -> str:
    """Titre de contexte d'un chunk, construit à partir de son premier bloc :
    « [Engie — DEU 2024 — Informations financières › Comptes sociaux — NOTE 9 CAPITAUX PROPRES > 9.2 …] »."""
    morceaux = [NOMS_ENTREPRISES.get(bloc["entreprise"], bloc["entreprise"]), f"DEU {bloc['annee_rapport']}"]
    if bloc.get("contexte"):
        morceaux.append(bloc["contexte"])
    if bloc.get("section"):
        titres = bloc["section"].split(" > ")[-TITRES_DANS_ENTETE:]
        morceaux.append(" > ".join(titre[:LONGUEUR_MAX_TITRE] for titre in titres))
    return "[" + " — ".join(morceaux) + "]"


def couper_tableau(texte: str, taille: int) -> list[str]:
    """Coupe un tableau Markdown trop long par lignes, en répétant son en-tête dans chaque morceau.

    L'en-tête = les lignes jusqu'au séparateur « |---| » inclus (s'il est dans les 3 premières lignes et
    ne prend pas plus de la moitié de la taille). Une ligne plus longue que la taille est coupée en mots.
    """
    lignes = [ligne for ligne in texte.split("\n") if ligne.strip()]
    i_sep = next((i for i, ligne in enumerate(lignes[:3]) if re.match(MOTIF_SEPARATEUR, ligne)), None)
    entete = lignes[:i_sep + 1] if i_sep is not None else []
    if nb_mots("\n".join(entete)) > taille // 2:
        entete = []
    place = taille - nb_mots("\n".join(entete))

    morceaux, courant, mots_courant = [], [], 0
    for ligne in lignes[len(entete):]:
        sous_lignes = [ligne] if nb_mots(ligne) <= place else [
            " ".join(ligne.split()[d:f]) for d, f in fenetres(nb_mots(ligne), place, 0)]
        for sous in sous_lignes:
            if courant and mots_courant + nb_mots(sous) > place:
                morceaux.append("\n".join(entete + courant))
                courant, mots_courant = [], 0
            courant.append(sous)
            mots_courant += nb_mots(sous)
    if courant:
        morceaux.append("\n".join(entete + courant))
    return morceaux


def morceaux_de_bloc(bloc: dict, taille: int, recouvrement: int) -> list[str]:
    """Le texte du bloc, en un seul morceau s'il tient dans la taille, sinon coupé :
    par lignes pour un tableau (en-tête répété), en fenêtres de mots pour un texte."""
    texte = bloc["texte"]
    if nb_mots(texte) <= taille:
        return [texte]
    if bloc["type"] == "tableau":
        return couper_tableau(texte, taille)
    mots = texte.split()
    return [" ".join(mots[d:f]) for d, f in fenetres(len(mots), taille, recouvrement)]


def grouper_par_section(blocs: list[dict]) -> list[list[dict]]:
    """Regroupe les blocs consécutifs qui ont la même section."""
    groupes = []
    for bloc in blocs:
        if not bloc["texte"].strip():
            continue
        if groupes and groupes[-1][0]["section"] == bloc["section"]:
            groupes[-1].append(bloc)
        else:
            groupes.append([bloc])
    return groupes


def construire_chunks_structures(blocs: list[dict], taille: int, recouvrement: int,
                                 avec_entete: bool) -> list[dict]:
    """Découpe les blocs d'un DEU section par section, en chunks d'au plus `taille` mots (hors en-tête).

    Dans une section, les morceaux de blocs sont ajoutés tant que la taille n'est pas dépassée.
    recouvrement : seulement pour couper un paragraphe trop long (les chunks d'une section ne se recouvrent
    pas : leurs frontières sont celles des blocs).
    avec_entete : True pour mettre le titre de contexte en tête du texte (embedding, BM25, reranker, LLM).
    Le titre est aussi toujours rangé dans le champ "entete".
    """
    chunks = []

    def emettre(morceaux):
        blocs_du_chunk = list({id(b): b for b, _ in morceaux}.values())  # sans doublons, dans l'ordre
        premier = blocs_du_chunk[0]
        pages = [b["page"] for b in blocs_du_chunk if b["page"] is not None]
        entete = entete_chunk(premier)
        corps = "\n".join(m for _, m in morceaux)
        chunks.append({
            "id": f"{premier['entreprise']}_{premier['annee_rapport']}_s{len(chunks):05d}",
            "entreprise": premier["entreprise"],
            "annee_rapport": premier["annee_rapport"],
            "texte": f"{entete}\n{corps}" if avec_entete else corps,
            "entete": entete,
            "page_debut": min(pages) if pages else None,
            "page_fin": max(pages) if pages else None,
            "sections": [premier["section"]],
            "contexte": premier.get("contexte"),
            "ids_blocs": [b["id"] for b in blocs_du_chunk],
        })

    for groupe in grouper_par_section(blocs):
        courant, mots_courant = [], 0
        for bloc in groupe:
            for morceau in morceaux_de_bloc(bloc, taille, recouvrement):
                n = nb_mots(morceau)
                if courant and mots_courant + n > taille:
                    emettre(courant)
                    courant, mots_courant = [], 0
                courant.append((bloc, morceau))
                mots_courant += n
        if courant:
            emettre(courant)
    return chunks


def construire_tous_chunks_structures(dossier_blocs, dossier_chunks, taille, recouvrement, avec_entete):
    """Comme construire_tous_chunks, avec le découpage par structure."""
    resultats = {}
    for chemin in sorted(Path(dossier_blocs).glob("*.jsonl")):
        chunks = construire_chunks_structures(lire_jsonl(chemin), taille, recouvrement, avec_entete)
        ecrire_jsonl(chunks, Path(dossier_chunks) / chemin.name)
        resultats[chemin.stem] = chunks
    return resultats
