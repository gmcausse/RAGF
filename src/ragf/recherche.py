"""Recherche : les chunks les plus pertinents pour une question, selon une configuration nommée.

rechercher(question, …, config)     point d'entrée unique (ask, run_eval, generer_reponses)
  ├─ filtre_qdrant(extraire_filtres(question))   si config.filtres_metadonnees : entreprise et année
  └─ recherche_vectorielle           question ──bge-m3──► vecteur (normalisé) ──Qdrant──► chunks + score cosinus
Les améliorations suivantes (BM25 + RRF, reranker) s'ajoutent dans rechercher, activées par la
configuration (voir ragf.configuration).

La recherche renvoie toujours le nombre de chunks demandé, même si aucun n'est pertinent : elle trouve
les chunks les plus proches, pas les bons. L'abstention (« je ne sais pas ») revient à la génération.
"""
from qdrant_client import models

from ragf.configuration import ConfigRecherche
from ragf.filtres import extraire_filtres


def filtre_qdrant(filtres: dict) -> models.Filter | None:
    """Traduit {"entreprises": …, "annees_rapport": …} en filtre Qdrant ; None s'il n'y a rien à filtrer.

    Chaque ensemble non vide devient une condition « le champ du payload vaut l'une de ces valeurs »
    (MatchAny, un OU dans le champ) ; les conditions de `must` se combinent par un ET.
    """
    conditions = [
        models.FieldCondition(key=champ, match=models.MatchAny(any=sorted(filtres[cle])))
        for champ, cle in [("entreprise", "entreprises"), ("annee_rapport", "annees_rapport")]
        if filtres[cle]
    ]
    return models.Filter(must=conditions) if conditions else None


def recherche_vectorielle(question: str, modele, client, collection: str, limite: int,
                          filtre: models.Filter | None = None) -> list[dict]:
    """Les `limite` chunks les plus proches de la question : le payload de chacun, plus son score.

    filtre : pré-filtre Qdrant, appliqué pendant la recherche (et non après) ; Qdrant renvoie donc
             toujours `limite` chunks qui respectent le filtre, s'il en existe assez.
    """
    vecteur = modele.encode([question], normalize_embeddings=True)[0]
    resultats = client.query_points(collection, query=vecteur.tolist(), query_filter=filtre,
                                    limit=limite).points
    return [{**r.payload, "score": r.score} for r in resultats]


def rechercher(question: str, modele, client, config: ConfigRecherche, limite: int | None = None) -> list[dict]:
    """Les chunks les plus pertinents selon `config`, du meilleur au moins bon.

    modele : le modèle d'embedding config.modele_embedding, déjà chargé (le charger coûte ~10 s).
    limite : nombre de chunks renvoyés ; par défaut config.k (ce que verra le LLM).
             run_eval demande 20, pour mesurer R@20 avec exactement la même chaîne de recherche.
    """
    limite = config.k if limite is None else limite
    # Une option activée mais pas encore codée doit échouer, pas être ignorée en silence.
    pas_encore = [nom for nom, actif in [("hybride", config.hybride), ("reranker", config.reranker)] if actif]
    if pas_encore:
        raise NotImplementedError(f"configuration « {config.nom} » : {', '.join(pas_encore)} pas encore implémenté")
    filtre = filtre_qdrant(extraire_filtres(question)) if config.filtres_metadonnees else None
    return recherche_vectorielle(question, modele, client, config.collection, limite, filtre)
