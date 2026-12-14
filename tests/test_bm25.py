import numpy as np
from qdrant_client import QdrantClient

from ragf.bm25 import IndexBM25, normaliser, tokeniser
from ragf.index import construire_points, creer_collection


def test_normaliser_ligatures_cesures_accents_casse():
    assert normaliser("relever les dé˱s") == "relever les defis"
    assert normaliser("solutions de ˳exibilité") == "solutions de flexibilite"
    assert normaliser("ses ˶liales") == "ses filiales"
    assert normaliser("ralentis­ sement") == "ralentissement"
    assert normaliser("Résultat NET") == "resultat net"


def test_tokeniser_retire_ponctuation_et_mots_outils():
    assert tokeniser("Quel est le résultat net d'Engie en 2024 ?") == ["resultat", "net", "engie", "2024"]


CHUNKS = [
    {"id": "engie_2024_c1", "texte": "Produits des ventes du groupe", "entreprise": "engie", "annee_rapport": 2024},
    {"id": "engie_2025_c1", "texte": "Produits des ventes et goodwill", "entreprise": "engie", "annee_rapport": 2025},
    {"id": "lvmh_2024_c1", "texte": "Écarts d'acquisition", "entreprise": "lvmh", "annee_rapport": 2024},
    {"id": "lvmh_2025_c1", "texte": "Stocks et en-cours", "entreprise": "lvmh", "annee_rapport": 2025},
    {"id": "total_2024_c1", "texte": "Production d'hydrocarbures", "entreprise": "totalenergies", "annee_rapport": 2024},
]


def test_rechercher_classe_par_mots_communs_et_ignore_les_scores_nuls():
    resultats = IndexBM25(CHUNKS).rechercher("goodwill", limite=10)
    assert [r["id"] for r in resultats] == ["engie_2025_c1"]   # seul chunk qui contient le mot
    assert resultats[0]["score_bm25"] > 0
    assert resultats[0]["texte"] == "Produits des ventes et goodwill"  # le chunk complet est renvoyé


def test_rechercher_respecte_les_filtres_et_la_limite():
    index = IndexBM25(CHUNKS)
    filtres = {"entreprises": {"engie"}, "annees_rapport": {2024}}
    assert [r["id"] for r in index.rechercher("produits des ventes", 10, filtres)] == ["engie_2024_c1"]
    assert len(index.rechercher("produits des ventes", limite=1)) == 1


def test_depuis_qdrant_relit_tous_les_payloads():
    client = QdrantClient(":memory:")
    creer_collection(client, "test", dimension=2)
    vecteurs = np.zeros((len(CHUNKS), 2), dtype=np.float32) + 0.5
    client.upsert("test", points=construire_points(CHUNKS, vecteurs, premier_id=0))
    index = IndexBM25.depuis_qdrant(client, "test")
    assert [c["id"] for c in index.chunks] == sorted(c["id"] for c in CHUNKS)
