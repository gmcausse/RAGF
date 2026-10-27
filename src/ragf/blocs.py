import json
import re
from collections import Counter
from pathlib import Path

from docling_core.transforms.serializer.markdown import MarkdownDocSerializer
from docling_core.types.doc import ContentLayer, DocItemLabel, DoclingDocument

MOTIF_NUMERO = r"^(\d+(?:\.\d+)*)\.?(?=\s|[A-Za-zÀ-ÿ])"
MOTIF_NOTE = r"^(?:NOTE|Note) \d+"
TITRES = {DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE}
TEXTES = {DocItemLabel.TEXT, DocItemLabel.LIST_ITEM, DocItemLabel.FOOTNOTE}
BANDEAUX = {DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER}

# Un texte répété plus de SEUIL_REPETITION fois dans un même DEU est un artefact de mise en page
# (ex. « CH1 » 12 922 fois dans Engie 2025). Le texte légitime le plus répété en fait 27 (« PRINCIPES COMPTABLES »).
SEUIL_REPETITION = 50


def niveau_titre(texte):
    """Niveau d'un titre numéroté (« 14.3.1 Détail » -> 3), ou None s'il n'est pas numéroté."""
    texte = texte.strip()

    # Une note annexe est de niveau 1
    if re.match(MOTIF_NOTE, texte):
        return 1

    # Chercher un numéro en début de titre
    m = re.match(MOTIF_NUMERO, texte)
    if m is None:
        return None
    numero = m.group(1)

    # Découper le numéro en morceaux
    morceaux = numero.split(".")

    # Un seul morceau sans point après -> pas un titre ("48 Mt CO2")
    if len(morceaux) == 1 and texte[m.end(1)] != ".":
        return None

    return len(morceaux)


def empiler(pile, niveau, texte):
    """Met à jour la pile des titres ouverts quand on rencontre un titre de ce niveau."""
    while pile and pile[-1][0] >= niveau:
        pile.pop()
    pile.append((niveau, texte))


def retirer_controles(texte):
    """Supprime les caractères de contrôle invisibles (ex. \x07 dans les titres de LVMH).

    Garde la tabulation et le retour à la ligne : utilisable sur un tableau en Markdown,
    dont chaque ligne doit rester sur sa propre ligne.
    """
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", texte)


def nettoyer(texte):
    """Nettoie un texte ou un titre : caractères de contrôle supprimés, espaces multiples
    et retours à la ligne remplacés par un seul espace, espaces en début et fin retirés.

    Ne pas utiliser sur un tableau (il perdrait ses retours à la ligne) : voir retirer_controles().
    """
    return " ".join(retirer_controles(texte).split())


def extraire_blocs(doc, entreprise, annee_rapport):
    """Parcourt un DoclingDocument et renvoie la liste de ses blocs (texte ou tableau),
    chacun avec sa section, sa page, l'entreprise et l'année du rapport."""
    pile = []
    blocs = []
    serialiseur = MarkdownDocSerializer(doc=doc)  # construit une seule fois, réutilisé pour chaque tableau

    # Textes des en-têtes et pieds de page (couche « furniture ») : certains fuient dans le
    # contenu principal ; on écarte tout bloc de texte identique à l'un d'eux.
    bandeaux = {
        nettoyer(item.text)
        for item, _ in doc.iterate_items(included_content_layers={ContentLayer.FURNITURE})
        if item.label in BANDEAUX
    }

    for item, _ in doc.iterate_items():
        page = item.prov[0].page_no if item.prov else None

        if item.label in TITRES:
            titre = nettoyer(item.text)
            niveau = niveau_titre(titre)
            if niveau is not None:
                empiler(pile, niveau, titre)
                continue  # un titre numéroté met à jour la section mais ne devient pas un bloc
            type_bloc, texte = "texte", titre

        elif item.label in TEXTES:
            type_bloc, texte = "texte", nettoyer(item.text)

        elif item.label == DocItemLabel.TABLE:
            type_bloc, texte = "tableau", retirer_controles(serialiseur.serialize(item=item).text)

        else:
            continue  # images, sommaires… : ignorés

        if not texte:
            continue  # rien d'utile après nettoyage
        if type_bloc == "texte" and texte in bandeaux:
            continue  # bandeau de page qui a fui dans le contenu principal

        blocs.append({
            "entreprise": entreprise,
            "annee_rapport": annee_rapport,
            "type": type_bloc,
            "section": " > ".join(t for _, t in pile),
            "page": page,
            "texte": texte,
        })

    blocs = filtrer_parasites(blocs)
    for i, bloc in enumerate(blocs):  # numérotation après filtrage : identifiants continus
        bloc["id"] = f"{entreprise}_{annee_rapport}_{i:05d}"
    return blocs


def filtrer_parasites(blocs):
    """Retire les blocs de texte qui ne sont que des artefacts de mise en page :
    - sans aucune lettre ni chiffre (ex. « - », « • ») ;
    - répétés plus de SEUIL_REPETITION fois dans le document (ex. « CH1 » chez Engie 2025).
    Les tableaux ne sont jamais retirés.
    """
    repetitions = Counter(b["texte"] for b in blocs if b["type"] == "texte")
    return [
        b for b in blocs
        if b["type"] == "tableau"
        or (any(c.isalnum() for c in b["texte"]) and repetitions[b["texte"]] <= SEUIL_REPETITION)
    ]


def ecrire_jsonl(blocs, chemin):
    """Écrit les blocs dans un fichier JSONL (un objet JSON par ligne).

    Écriture dans un fichier temporaire puis renommage : un arrêt en cours d'écriture
    ne laisse jamais un fichier à moitié écrit.
    """
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for bloc in blocs:
            f.write(json.dumps(bloc, ensure_ascii=False) + "\n")
    tmp.replace(chemin)


def construire_blocs(dossier_docling, dossier_blocs):
    """Produit un fichier <entreprise>_<annee>.jsonl par DEU converti par Docling.

    Lit dossier_docling/<entreprise>_<annee>.json et renvoie un dictionnaire
    {nom du DEU: liste de ses blocs}, utile pour le rapport de qualité.
    """
    resultats = {}
    for chemin in sorted(Path(dossier_docling).glob("*.json")):
        entreprise, annee = chemin.stem.rsplit("_", 1)
        doc = DoclingDocument.load_from_json(chemin)
        blocs = extraire_blocs(doc, entreprise, int(annee))
        ecrire_jsonl(blocs, Path(dossier_blocs) / f"{chemin.stem}.jsonl")
        resultats[chemin.stem] = blocs
    return resultats
