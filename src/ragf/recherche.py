"""Recherche : les chunks les plus pertinents pour une question, selon une configuration nommée.

rechercher(question, …, config)     point d'entrée unique (ask, run_eval, generer_reponses)
  ├─ extraire_filtres(question)       si config.filtres_metadonnees : entreprise et années de rapport
  ├─ recherche_vectorielle            question ──bge-m3──► vecteur (normalisé) ──Qdrant──► chunks + score cosinus
  ├─ si config.hybride :
  │    IndexBM25.rechercher           mêmes filtres, PROFONDEUR_FUSION chunks
  │    fusion_rrf                     fusion des deux classements (rangs, pas scores)
  └─ si config.reranker :
       reordonner                     cross-encodeur sur les config.n_candidats premiers (ragf.reranker)

La recherche renvoie toujours le nombre de chunks demandé, même si aucun n'est pertinent : elle trouve
les chunks les plus proches, pas les bons. L'abstention (« je ne sais pas ») revient à la génération.
"""
from qdrant_client import models

from ragf.bm25 import IndexBM25
from ragf.configuration import ConfigRecherche
from ragf.filtres import extraire_filtres
from ragf.fusion import fusion_rrf
from ragf.reranker import charger_reranker, reordonner

# Chunks demandés à chaque méthode avant la fusion. Plus profond que le top 20 final : un chunk classé
# 30e par les deux méthodes doit pouvoir remonter grâce à la fusion.
PROFONDEUR_FUSION = 50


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


def preparer_index_bm25(client, config: ConfigRecherche) -> IndexBM25 | None:
    """L'index BM25 de la collection si la configuration est hybride, sinon None.

    À appeler une fois au démarrage (quelques secondes pour ~11 000 chunks), puis à passer à rechercher.
    """
    return IndexBM25.depuis_qdrant(client, config.collection) if config.hybride else None


def preparer_reranker(config: ConfigRecherche, device: str):
    """Le cross-encodeur de la configuration, chargé une fois au démarrage ; None sans reranker."""
    return charger_reranker(config.reranker, device) if config.reranker else None


def rechercher(question: str, modele, client, config: ConfigRecherche, limite: int | None = None,
               index_bm25: IndexBM25 | None = None, reranker=None) -> list[dict]:
    """Les chunks les plus pertinents selon `config`, du meilleur au moins bon.

    modele     : le modèle d'embedding config.modele_embedding, déjà chargé (le charger coûte ~10 s).
    limite     : nombre de chunks renvoyés ; par défaut config.k (ce que verra le LLM).
                 run_eval demande 20, pour mesurer R@20 avec exactement la même chaîne de recherche.
    index_bm25 : obligatoire si config.hybride (voir preparer_index_bm25).
    reranker   : obligatoire si config.reranker (voir preparer_reranker).
    Chaque chunk renvoyé a un "score" : cosinus (vectorielle seule), score RRF (hybride) ou score du reranker.

    Avec reranker : on réordonne toujours exactement les config.n_candidats premiers candidats, puis on
    complète avec la suite de la première étape si limite > n_candidats. Le top k est donc le même
    quelle que soit la limite demandée (run_eval demande 20, le LLM reçoit k).
    """
    limite = config.k if limite is None else limite
    if config.hybride and index_bm25 is None:
        raise ValueError(f"configuration « {config.nom} » hybride : passer index_bm25 (preparer_index_bm25)")
    if config.reranker and reranker is None:
        raise ValueError(f"configuration « {config.nom} » avec reranker : passer reranker (preparer_reranker)")

    if not config.reranker:
        return premiere_etape(question, modele, client, config, limite, index_bm25)
    candidats = premiere_etape(question, modele, client, config, max(limite, config.n_candidats), index_bm25)
    tete = reordonner(question, candidats[:config.n_candidats], reranker)
    return (tete + candidats[config.n_candidats:])[:limite]


def premiere_etape(question: str, modele, client, config: ConfigRecherche, limite: int,
                   index_bm25: IndexBM25 | None) -> list[dict]:
    """Première étape : recherche vectorielle (filtres éventuels), ou hybride BM25 + vectorielle par RRF."""
    filtres = extraire_filtres(question) if config.filtres_metadonnees else None
    filtre = filtre_qdrant(filtres) if filtres else None
    if not config.hybride:
        return recherche_vectorielle(question, modele, client, config.collection, limite, filtre)

    profondeur = max(limite, PROFONDEUR_FUSION)
    vectoriels = recherche_vectorielle(question, modele, client, config.collection, profondeur, filtre)
    lexicaux = index_bm25.rechercher(question, profondeur, filtres)
    rangs_v = {c["id"]: r for r, c in enumerate(vectoriels, start=1)}
    rangs_l = {c["id"]: r for r, c in enumerate(lexicaux, start=1)}
    par_id = {c["id"]: c for c in lexicaux} | {c["id"]: c for c in vectoriels}  # même payload des deux côtés

    fusion = fusion_rrf([[c["id"] for c in vectoriels], [c["id"] for c in lexicaux]])
    # rang_vectoriel / rang_bm25 (None = absent de la liste) : pour analyser ce qu'apporte chaque méthode.
    return [{**par_id[i], "score": score, "rang_vectoriel": rangs_v.get(i), "rang_bm25": rangs_l.get(i)}
            for i, score in fusion[:limite]]
