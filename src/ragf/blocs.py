import re
from collections import Counter
from pathlib import Path

from docling_core.transforms.serializer.markdown import MarkdownDocSerializer
from docling_core.types.doc import ContentLayer, DocItemLabel, DoclingDocument

from ragf.jsonl import ecrire_jsonl

MOTIF_NUMERO = r"^(\d+(?:\.\d+)*)\.?(?=\s|[A-Za-zÀ-ÿ])"
MOTIF_NOTE = r"^(?:NOTE|Note) (\d+)"
TITRES = {DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE}
TEXTES = {DocItemLabel.TEXT, DocItemLabel.LIST_ITEM, DocItemLabel.FOOTNOTE}
BANDEAUX = {DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER}

# Un texte répété plus de SEUIL_REPETITION fois dans un même DEU est un artefact de mise en page
# (ex. « CH1 » 12 922 fois dans Engie 2025). Le texte légitime le plus répété en fait 27 (« PRINCIPES COMPTABLES »).
SEUIL_REPETITION = 50

# Glyphes de ligatures mal extraits du PDF d'Engie 2025 (« dé˱s » = « défis », « ˳exibilité » = « flexibilité »).
LIGATURES = {"˱": "fi", "˶": "fi", "˳": "fl", "˸": "fl"}
LONGUEUR_MAX_CONTEXTE = 120  # caractères : le contexte de page sert d'en-tête de chunk, il doit rester court
MAX_CHAPITRE = 20            # un nombre plus grand dans un bandeau est un numéro de page, pas un chapitre


def numero_titre(texte):
    """Numéro d'un titre : ("note", (14,)) pour « NOTE 14 … », ("num", (14, 3, 1)) pour « 14.3.1 … »,
    ou None si le titre n'est pas numéroté (« DESCRIPTION », « 48 Mt CO2 »)."""
    texte = texte.strip()
    m = re.match(MOTIF_NOTE, texte)
    if m:
        return "note", (int(m.group(1)),)
    m = re.match(MOTIF_NUMERO, texte)
    if m is None:
        return None
    morceaux = tuple(int(x) for x in m.group(1).split("."))
    # Un seul morceau sans point après -> pas un titre (« 48 Mt CO2 »)
    if len(morceaux) == 1 and texte[m.end(1)] != ".":
        return None
    return "num", morceaux


def est_prefixe(court, long):
    """(6,) et (6, 2) sont des préfixes de (6, 2, 1) ; (4,) n'en est pas un."""
    return len(court) < len(long) and long[:len(court)] == court


class FilDesSections:
    """Chemin des titres ouverts (« 6.2 COMPTES CONSOLIDÉS > NOTE 14 … > 14.3 … »), mis à jour titre par titre.

    Deux règles :
    - un titre numéroté n'est rattaché qu'aux titres dont le numéro est un préfixe du sien : « 3.2 » ferme
      « 4. Fournisseurs transactionnels » (un élément de liste pris pour un titre de niveau 1), qui
      restait sinon en tête du chemin pendant des centaines de pages ;
    - une note (« NOTE 14 ») est l'enfant de la section numérotée en cours (« 6.2 Comptes consolidés »)
      au lieu de l'effacer ; « 14.3 » est une sous-partie de la note 14 ; un titre numéroté qui ne
      suit pas le numéro de la note (« 6.4 ») ferme la note.
    """

    def __init__(self):
        self.sections = []        # [(numéro, titre)] : chaîne de titres numérotés du document
        self.note = None          # (numéro de note, titre) ou None
        self.sous_parties = []    # [(numéro, titre)] : sous-parties de la note en cours

    def titre(self, texte):
        """Prend en compte un titre ; renvoie False s'il n'est pas numéroté (il reste alors un bloc)."""
        numero = numero_titre(texte)
        if numero is None:
            return False
        genre, n = numero
        if genre == "note":
            self.note, self.sous_parties = (n[0], texte), []
        elif self.note is not None and len(n) >= 2 and n[0] == self.note[0]:
            self.sous_parties = [(m, x) for m, x in self.sous_parties if est_prefixe(m, n)] + [(n, texte)]
        else:
            self.note, self.sous_parties = None, []
            self.sections = [(m, x) for m, x in self.sections if est_prefixe(m, n)] + [(n, texte)]
        return True

    @property
    def chemin(self):
        titres = [x for _, x in self.sections]
        if self.note is not None:
            titres += [self.note[1]] + [x for _, x in self.sous_parties]
        return " > ".join(titres)


def contextes_par_page(entetes, pieds, pages):
    """Contexte et chapitre de chaque page, lus dans les bandeaux.

    entetes, pieds : {page: [textes des en-têtes / pieds de page]} ; pages : numéros de toutes les pages.
    Renvoie {page: (contexte, chapitre)} :
    - contexte : « Informations financières › Comptes sociaux… ». On garde les en-têtes qui contiennent
      des lettres (chez TotalEnergies, l'en-tête n'est que le numéro du chapitre), sans numéro de chapitre
      en tête, et les pieds « Chapitre 5 / Titre » (TotalEnergies). Une page sans contexte hérite de la
      précédente, sauf si son numéro de chapitre a changé : elle reçoit alors « Chapitre N ».
    - chapitre : clé qui change quand on change de chapitre (sert à vider le fil des sections). Le numéro
      de chapitre (≤ MAX_CHAPITRE : au-delà, c'est un numéro de page) si le document en affiche. Sinon
      (LVMH), un compteur qui avance quand la première partie du contexte change vraiment :
      « Rapport de durabilité » et « Rapport de durabilité Environnement » sont le même chapitre
      (le bandeau s'écrit tantôt en un morceau, tantôt en deux).
    """
    lus = {}
    for page in sorted(pages):
        hauts = [nettoyer(x) for x in entetes.get(page, [])]
        bas = [nettoyer(x) for x in pieds.get(page, [])]
        morceaux = [re.sub(r"^\d+\s+", "", x) for x in hauts if re.search(r"[A-Za-zÀ-ÿ]", x)]
        morceaux += [x for x in bas if re.match(r"Chapitre \d+\s*/", x)]
        numeros = [int(m.group(1)) for x in hauts if (m := re.match(r"(\d+)\b", x))]
        numeros += [int(m.group(1)) for x in bas if (m := re.match(r"Chapitre\s+(\d+)\b", x))]
        numero = next((n for n in numeros if n <= MAX_CHAPITRE), None)
        lus[page] = (" › ".join(dict.fromkeys(morceaux))[:LONGUEUR_MAX_CONTEXTE] or None, numero)

    avec_numeros = any(numero is not None for _, numero in lus.values())
    resultat, contexte_prec, numero_prec = {}, None, None
    compteur, reference = 0, None  # documents sans numéros : n° de chapitre et titre de référence
    for page, (contexte, numero) in lus.items():
        change = numero is not None and numero_prec is not None and numero != numero_prec
        if contexte is None:
            contexte = f"Chapitre {numero}" if change else contexte_prec
        if avec_numeros:
            chapitre = numero if numero is not None else numero_prec
        else:
            tete = contexte.split(" › ")[0].casefold() if contexte else None  # « DE L'EXERCICE » = « de l'exercice »
            if tete is not None and reference is not None and not (
                    tete.startswith(reference) or reference.startswith(tete)):
                compteur += 1  # vrai changement de chapitre
            if tete is not None:
                reference = min(tete, reference or tete, key=len)  # la forme courte du titre
                if not (tete.startswith(reference) or reference.startswith(tete)):
                    reference = tete
            chapitre = compteur if reference is not None else None
        resultat[page] = (contexte, chapitre)
        contexte_prec = contexte
        numero_prec = numero if numero is not None else numero_prec
    return resultat


def reparer_glyphes(texte):
    """Ligatures mal extraites (Engie 2025) et césures conditionnelles (LVMH 2025 : « ralentis\xad sement »).

    La césure n'avale que les espaces et tabulations qui suivent, pas un retour à la ligne : un tableau
    Markdown garde ses lignes.
    """
    for glyphe, lettres in LIGATURES.items():
        texte = texte.replace(glyphe, lettres)
    return re.sub("\u00ad[ \t]*", "", texte)


def retirer_controles(texte):
    """Supprime les caractères de contrôle invisibles (ex. \x07 dans les titres de LVMH).

    Garde la tabulation et le retour à la ligne : utilisable sur un tableau en Markdown,
    dont chaque ligne doit rester sur sa propre ligne.
    """
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", texte)


def nettoyer(texte):
    """Nettoie un texte ou un titre : caractères de contrôle supprimés, glyphes réparés (ligatures,
    césures, y compris en fin de ligne), espaces multiples et retours à la ligne remplacés par un seul
    espace, espaces en début et fin retirés.

    Ne pas utiliser sur un tableau (il perdrait ses retours à la ligne) : voir retirer_controles().
    """
    texte = re.sub("\u00ad\\s*", "", retirer_controles(texte))  # césure suivie d'un retour à la ligne
    return " ".join(reparer_glyphes(texte).split())


def extraire_blocs(doc, entreprise, annee_rapport):
    """Parcourt un DoclingDocument et renvoie la liste de ses blocs (texte ou tableau),
    chacun avec sa section, le contexte de sa page, sa page, l'entreprise et l'année du rapport."""
    fil = FilDesSections()
    blocs = []
    serialiseur = MarkdownDocSerializer(doc=doc)  # construit une seule fois, réutilisé pour chaque tableau

    # Textes des en-têtes et pieds de page (couche « furniture ») : certains fuient dans le
    # contenu principal ; on écarte tout bloc de texte identique à l'un d'eux.
    bandeaux = set()
    entetes, pieds = {}, {}
    for item, _ in doc.iterate_items(included_content_layers={ContentLayer.FURNITURE}):
        if item.label in BANDEAUX:
            bandeaux.add(nettoyer(item.text))
            if item.prov:
                cible = entetes if item.label == DocItemLabel.PAGE_HEADER else pieds
                cible.setdefault(item.prov[0].page_no, []).append(item.text)
    contextes = contextes_par_page(entetes, pieds, doc.pages.keys())
    chapitre_en_cours = None

    for item, _ in doc.iterate_items():
        page = item.prov[0].page_no if item.prov else None
        contexte, chapitre = contextes.get(page, (None, None))
        if chapitre is not None and chapitre != chapitre_en_cours:
            if chapitre_en_cours is not None:
                fil = FilDesSections()  # nouveau chapitre : les titres du précédent ne s'appliquent plus
            chapitre_en_cours = chapitre

        if item.label in TITRES:
            titre = nettoyer(item.text)
            if fil.titre(titre):
                continue  # un titre numéroté met à jour la section mais ne devient pas un bloc
            type_bloc, texte = "texte", titre

        elif item.label in TEXTES:
            type_bloc, texte = "texte", nettoyer(item.text)

        elif item.label == DocItemLabel.TABLE:
            type_bloc, texte = "tableau", reparer_glyphes(retirer_controles(serialiseur.serialize(item=item).text))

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
            "section": fil.chemin,
            "contexte": contexte,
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
