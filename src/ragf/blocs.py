import re

from docling_core.transforms.serializer.markdown import MarkdownDocSerializer
from docling_core.types.doc import DocItemLabel

MOTIF_NUMERO = r"^(\d+(?:\.\d+)*)\.?(?=\s|[A-Za-zÀ-ÿ])"
MOTIF_NOTE = r"^(?:NOTE|Note) \d+"
TITRES = {DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE}
TEXTES = {DocItemLabel.TEXT, DocItemLabel.LIST_ITEM, DocItemLabel.FOOTNOTE}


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

    for item, _ in doc.iterate_items():
        page = item.prov[0].page_no if item.prov else None

        if item.label in TITRES:
            titre = nettoyer(item.text)
            niveau = niveau_titre(titre)
            if niveau is not None:
                empiler(pile, niveau, titre)
                continue
            type_bloc, texte = "texte", titre

        elif item.label in TEXTES:
            type_bloc, texte = "texte", nettoyer(item.text)

        elif item.label == DocItemLabel.TABLE:
            type_bloc, texte = "tableau", retirer_controles(serialiseur.serialize(item=item).text)

        else:
            continue

        if not texte:
            continue

        blocs.append({
            "id": f"{entreprise}_{annee_rapport}_{len(blocs):05d}",
            "entreprise": entreprise,
            "annee_rapport": annee_rapport,
            "type": type_bloc,
            "section": " > ".join(t for _, t in pile),
            "page": page,
            "texte": texte,
        })

    return blocs
