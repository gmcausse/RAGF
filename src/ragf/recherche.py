"""Recherche vectorielle : les k chunks les plus proches d'une question.

question ──bge-m3──► vecteur (normalisé) ──Qdrant──► k chunks (payload) + leur score cosinus

La recherche renvoie toujours k résultats, même si aucun n'est pertinent : elle trouve les chunks les
plus proches, pas les bons. L'abstention (« je ne sais pas ») revient à la génération (étape 5).
"""


def rechercher(question: str, modele, client, collection: str, k: int = 5) -> list[dict]:
    """Renvoie les k chunks les plus proches de la question : le payload de chacun, plus son score."""

    vecteur = modele.encode([question], normalize_embeddings=True)[0]
    resultats = client.query_points(collection, query=vecteur.tolist(), limit=k).points
    sortie = []
    for r in resultats:
        sortie.append({**r.payload, "score": r.score})
    return sortie
