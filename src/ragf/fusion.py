"""Reciprocal Rank Fusion (RRF) : fusionner plusieurs classements sans comparer leurs scores.

Un cosinus (0 à 1) et un score BM25 (sans borne, dépend de la longueur de la question) ne sont pas sur la
même échelle : on fusionne les rangs.
    score_RRF(d) = Σ sur les classements où d apparaît de 1 / (k + rang de d)      rangs comptés à partir de 1
k = 60 (valeur de l'article d'origine) atténue l'écart entre les premiers rangs : un chunk présent dans
les deux listes l'emporte en général sur un chunk premier dans une seule. Aucun poids à régler.
"""


def fusion_rrf(classements: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fusionne des classements d'identifiants (chacun du meilleur au moins bon) par RRF.

    Renvoie tous les identifiants rencontrés avec leur score RRF : [(id, score), ...], du meilleur au
    moins bon. Ex æquo : départagés par l'identifiant (ordre alphabétique), pour un résultat reproductible.
    """
    scores = {}
    for classement in classements:
        for rang, identifiant in enumerate(classement, start=1):
            scores[identifiant] = scores.get(identifiant, 0) + 1 / (k + rang)
    return sorted(scores.items(), key=lambda paire: (-paire[1], paire[0]))
