"""Recherche lexicale BM25 : les chunks qui contiennent les mots de la question.

Complément de la recherche vectorielle : l'embedding capte le sens (« ventes » ≈ « chiffre d'affaires »)
mais rate les termes exacts des tableaux (« Produits des ventes », « Total actif »), les termes rares et
les noms propres. BM25 fait l'inverse. Les deux classements sont fusionnés par RRF (ragf.fusion).

Score BM25 d'un chunk = somme, sur les mots de la question présents dans le chunk, de
    IDF(mot)  (un mot rare rapporte beaucoup)  ×  fréquence saturée du mot, corrigée par la longueur du chunk.

L'index est construit en mémoire au démarrage, à partir des payloads de la collection Qdrant : BM25 et
recherche vectorielle portent ainsi exactement sur les mêmes chunks.
"""
import re
import unicodedata

import numpy as np
from rank_bm25 import BM25Okapi

# Glyphes de ligatures mal extraits du PDF d'Engie 2025 (« dé˱s » = « défis », « ˳exibilité » = « flexibilité »).
# Corrigés ici, à la tokenisation, et non dans les chunks : corriger les chunks obligerait à recalculer
# les embeddings (~55 min) et changerait deux choses à la fois. Correction à l'ingestion : étape 4.
LIGATURES = {"˱": "fi", "˶": "fi", "˳": "fl", "˸": "fl", "œ": "oe", "æ": "ae"}

# Mots outils : présents partout, ils n'aident pas à départager les chunks (après minuscules et sans accents).
MOTS_VIDES = set("""
    a au aux avec ce ces cet cette combien comment d dans de des du elle en est et il ils l la le les leur
    leurs lui n ou par pas pour qu que quel quelle quelles quels qui s sa se ses son sur t un une y
""".split())


def normaliser(texte: str) -> str:
    """Minuscules, ligatures réparées, césures conditionnelles supprimées, accents retirés."""
    texte = re.sub("­\\s*", "", texte)  # césure conditionnelle (LVMH 2025) : « ralentis\xad sement »
    texte = texte.casefold()
    for glyphe, lettres in LIGATURES.items():
        texte = texte.replace(glyphe, lettres)
    # NFD sépare « é » en « e » + accent combinant ; on retire les accents (catégorie Mn).
    return "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn")


def tokeniser(texte: str) -> list[str]:
    """Les mots (lettres ou chiffres) du texte normalisé, sans les mots outils."""
    return [mot for mot in re.findall(r"[a-z0-9]+", normaliser(texte)) if mot not in MOTS_VIDES]


def conforme(chunk: dict, filtres: dict | None) -> bool:
    """Le chunk respecte-t-il les filtres de ragf.filtres ? (ensemble vide = pas de condition)"""
    if not filtres:
        return True
    return ((not filtres["entreprises"] or chunk["entreprise"] in filtres["entreprises"])
            and (not filtres["annees_rapport"] or chunk["annee_rapport"] in filtres["annees_rapport"]))


class IndexBM25:
    """Index BM25 en mémoire d'une liste de chunks (dicts avec au moins "id" et "texte")."""

    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.bm25 = BM25Okapi([tokeniser(c["texte"]) for c in chunks])

    @classmethod
    def depuis_qdrant(cls, client, collection: str) -> "IndexBM25":
        """Construit l'index à partir de tous les payloads de la collection (triés par id : reproductible)."""
        chunks, suivant = [], None
        while True:
            points, suivant = client.scroll(collection, limit=1000, offset=suivant,
                                            with_payload=True, with_vectors=False)
            chunks.extend(p.payload for p in points)
            if suivant is None:
                break
        return cls(sorted(chunks, key=lambda c: c["id"]))

    def rechercher(self, question: str, limite: int, filtres: dict | None = None) -> list[dict]:
        """Les `limite` meilleurs chunks pour BM25 parmi ceux qui respectent les filtres.

        Le filtre s'applique après le calcul des scores mais sur tout le corpus : c'est équivalent à un
        pré-filtre (on ne tronque pas avant de filtrer). L'IDF reste celle du corpus entier.
        Un chunk sans aucun mot en commun avec la question (score 0) n'est pas renvoyé.
        """
        scores = self.bm25.get_scores(tokeniser(question))
        resultats = []
        for i in np.argsort(-scores, kind="stable"):  # stable : ex æquo dans l'ordre de l'index
            if scores[i] <= 0 or len(resultats) == limite:
                break
            if conforme(self.chunks[i], filtres):
                resultats.append({**self.chunks[i], "score_bm25": float(scores[i])})
        return resultats
