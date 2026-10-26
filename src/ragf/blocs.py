import re

MOTIF_NUMERO = r"^(\d+(?:\.\d+)*)\.?(?=\s|[A-Za-zÀ-ÿ])"
MOTIF_NOTE = r"^(?:NOTE|Note) \d+"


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
    while pile and pile[-1][0] >= niveau :
        pile.pop()
    pile.append((niveau, texte))