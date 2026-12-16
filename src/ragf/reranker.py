"""Reranker (cross-encodeur) : réordonne les meilleurs candidats de la première étape.

Deux étages :
    1. première étape (vectorielle ou hybride) : rapide, vise le rappel parmi ~11 000 chunks ;
    2. reranker : lent, vise la précision sur une poignée de candidats.
Le bi-encodeur (bge-m3) encode question et chunk séparément ; les vecteurs des chunks sont calculés à
l'avance, la recherche est donc quasi instantanée, mais la comparaison se fait entre deux résumés.
Le cross-encodeur lit la paire (question, chunk) d'un seul tenant : chaque mot de la question « voit »
chaque mot du chunk (attention), d'où un jugement plus fin (2023 contre 2024, groupe contre branche).
Rien n'est précalculable : une passe complète du modèle par paire, d'où la limite à quelques dizaines.

Un reranker ne crée pas de candidats : il ne peut faire monter que les métriques mesurées à l'intérieur
de l'ensemble qu'on lui donne (R@5, MRR), jamais au-delà du rappel de la première étape.
"""

# Longueur maximale d'une paire (question + chunk), en tokens. Au-delà, la fin du chunk est tronquée :
# un chunk de 350 mots fait ~450-600 tokens, la fin des plus longs n'est donc pas lue.
LONGUEUR_MAX = 512


def charger_reranker(nom: str, device: str):
    """Charge le cross-encodeur `nom` (ex. "BAAI/bge-reranker-v2-m3"), une fois au démarrage."""
    from sentence_transformers import CrossEncoder  # import lourd : seulement si un reranker est utilisé
    return CrossEncoder(nom, device=device, max_length=LONGUEUR_MAX)


def reordonner(question: str, chunks: list[dict], modele, taille_lot: int = 8) -> list[dict]:
    """Les mêmes chunks, triés par score du reranker (du plus pertinent au moins pertinent).

    modele : objet avec predict(liste de paires (question, texte)) -> scores (CrossEncoder ou bouchon).
    Chaque chunk renvoyé reçoit "score_reranker" et "rang_premiere_etape" (sa place avant reranking),
    et son "score" devient celui du reranker.
    """
    if not chunks:
        return []
    scores = modele.predict([(question, c["texte"]) for c in chunks], batch_size=taille_lot)
    notes = [{**c, "score_reranker": float(s), "score": float(s), "rang_premiere_etape": rang}
             for rang, (c, s) in enumerate(zip(chunks, scores), start=1)]
    # sorted est stable : à score égal, l'ordre de la première étape est conservé.
    return sorted(notes, key=lambda c: -c["score_reranker"])
