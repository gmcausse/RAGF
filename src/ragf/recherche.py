"""Recherche : les chunks les plus pertinents pour une question, selon une configuration nommée.

rechercher(question, …, config)     point d'entrée unique (ask, run_eval, generer_reponses)
  └─ recherche_vectorielle           question ──bge-m3──► vecteur (normalisé) ──Qdrant──► chunks + score cosinus
Les améliorations de la semaine 5 (filtres, BM25 + RRF, reranker) s'ajoutent dans rechercher,
activées par la configuration (voir ragf.configuration).

La recherche renvoie toujours le nombre de chunks demandé, même si aucun n'est pertinent : elle trouve
les chunks les plus proches, pas les bons. L'abstention (« je ne sais pas ») revient à la génération.
"""
from ragf.configuration import ConfigRecherche


def recherche_vectorielle(question: str, modele, client, collection: str, limite: int) -> list[dict]:
    """Les `limite` chunks les plus proches de la question : le payload de chacun, plus son score."""
    vecteur = modele.encode([question], normalize_embeddings=True)[0]
    resultats = client.query_points(collection, query=vecteur.tolist(), limit=limite).points
    return [{**r.payload, "score": r.score} for r in resultats]


def rechercher(question: str, modele, client, config: ConfigRecherche, limite: int | None = None) -> list[dict]:
    """Les chunks les plus pertinents selon `config`, du meilleur au moins bon.

    modele : le modèle d'embedding config.modele_embedding, déjà chargé (le charger coûte ~10 s).
    limite : nombre de chunks renvoyés ; par défaut config.k (ce que verra le LLM).
             run_eval demande 20, pour mesurer R@20 avec exactement la même chaîne de recherche.
    """
    limite = config.k if limite is None else limite
    # Une option activée mais pas encore codée doit échouer, pas être ignorée en silence.
    pas_encore = [nom for nom, actif in [("filtres_metadonnees", config.filtres_metadonnees),
                                         ("hybride", config.hybride),
                                         ("reranker", config.reranker)] if actif]
    if pas_encore:
        raise NotImplementedError(f"configuration « {config.nom} » : {', '.join(pas_encore)} pas encore implémenté")
    return recherche_vectorielle(question, modele, client, config.collection, limite)
