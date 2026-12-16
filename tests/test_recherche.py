import numpy as np
import pytest
from qdrant_client import QdrantClient

from ragf.configuration import ConfigRecherche
from ragf.index import construire_points, creer_collection
from ragf.bm25 import IndexBM25
from ragf.recherche import filtre_qdrant, recherche_vectorielle, rechercher


class FauxModele:
    """Encode « dette » vers l'axe 0 et tout le reste vers l'axe 1 (vecteurs déjà normalisés)."""
    def encode(self, textes, normalize_embeddings):
        return np.array([[1.0, 0.0] if "dette" in t else [0.0, 1.0] for t in textes], dtype=np.float32)


def client_de_test():
    """Collection « test » de 3 chunks en mémoire : a et c parlent de dette, b non."""
    chunks = [{"id": "a", "texte": "dette nette"}, {"id": "b", "texte": "risques"}, {"id": "c", "texte": "dette brute"}]
    vecteurs = np.array([[1.0, 0.0], [0.0, 1.0], [0.8, 0.6]], dtype=np.float32)
    client = QdrantClient(":memory:")
    creer_collection(client, "test", dimension=2)
    client.upsert("test", points=construire_points(chunks, vecteurs, premier_id=0))
    return client


def config(**options):
    return ConfigRecherche(nom="essai", collection="test", modele_embedding="faux", k=2, **options)


def test_recherche_vectorielle_renvoie_les_plus_proches_avec_leur_score():
    resultats = recherche_vectorielle("Quelle est la dette ?", FauxModele(), client_de_test(), "test", limite=2)

    assert [r["id"] for r in resultats] == ["a", "c"]           # les 2 plus proches, dans l'ordre
    assert resultats[0]["texte"] == "dette nette"               # le payload complet est renvoyé
    assert abs(resultats[0]["score"] - 1.0) < 1e-6              # même direction : cosinus = 1
    assert abs(resultats[1]["score"] - 0.8) < 1e-6


def test_rechercher_renvoie_k_chunks_par_defaut_et_limite_si_demandee():
    client = client_de_test()
    assert [r["id"] for r in rechercher("dette ?", FauxModele(), client, config())] == ["a", "c"]
    assert len(rechercher("dette ?", FauxModele(), client, config(), limite=3)) == 3


def test_reranker_sans_modele_est_refuse():
    with pytest.raises(ValueError, match="preparer_reranker"):
        rechercher("dette ?", FauxModele(), client_de_test(), config(reranker="r", n_candidats=2))


def test_filtre_qdrant_none_quand_rien_a_filtrer():
    assert filtre_qdrant({"entreprises": set(), "annees_rapport": set()}) is None


def test_filtre_qdrant_une_condition_par_champ_non_vide():
    filtre = filtre_qdrant({"entreprises": {"lvmh", "engie"}, "annees_rapport": set()})
    assert len(filtre.must) == 1
    assert filtre.must[0].key == "entreprise"
    assert filtre.must[0].match.any == ["engie", "lvmh"]  # trié : filtre reproductible


def client_multi():
    """4 chunks « dette » identiques sauf l'entreprise et l'année du rapport."""
    chunks = [{"id": f"{e}_{a}", "texte": "dette", "entreprise": e, "annee_rapport": a}
              for e, a in [("engie", 2023), ("engie", 2024), ("lvmh", 2024), ("engie", 2025)]]
    vecteurs = np.array([[1.0, 0.0]] * 4, dtype=np.float32)
    client = QdrantClient(":memory:")
    creer_collection(client, "test", dimension=2)
    client.upsert("test", points=construire_points(chunks, vecteurs, premier_id=0))
    return client


def test_rechercher_avec_filtres_ne_renvoie_que_les_chunks_conformes(monkeypatch):
    # On remplace extraire_filtres pour tester la plomberie indépendamment des règles d'extraction.
    monkeypatch.setattr("ragf.recherche.extraire_filtres",
                        lambda q: {"entreprises": {"engie"}, "annees_rapport": {2024, 2025}})
    resultats = rechercher("dette ?", FauxModele(), client_multi(), config(filtres_metadonnees=True), limite=10)
    assert sorted(r["id"] for r in resultats) == ["engie_2024", "engie_2025"]


def test_rechercher_sans_filtres_ignore_les_metadonnees():
    resultats = rechercher("dette ?", FauxModele(), client_multi(), config(), limite=10)
    assert len(resultats) == 4


def test_hybride_sans_index_bm25_est_refuse():
    with pytest.raises(ValueError, match="index_bm25"):
        rechercher("dette ?", FauxModele(), client_de_test(), config(hybride=True))


def test_hybride_fusionne_vectoriel_et_bm25(monkeypatch):
    # Fusion remplacée par un bouchon (BM25 d'abord, puis le reste) : on teste la plomberie, pas RRF.
    def fausse_fusion(classements):
        vus = []
        for i in classements[1] + classements[0]:
            if i not in vus:
                vus.append(i)
        return [(i, 1.0 / n) for n, i in enumerate(vus, start=1)]
    monkeypatch.setattr("ragf.recherche.fusion_rrf", fausse_fusion)

    client = client_de_test()                        # a « dette nette », b « risques », c « dette brute »
    index = IndexBM25.depuis_qdrant(client, "test")
    # Le faux modèle place b (« risques ») dernier ; BM25 le place premier grâce au mot exact.
    resultats = rechercher("risques de la dette", FauxModele(), client, config(hybride=True),
                           limite=3, index_bm25=index)

    assert [r["id"] for r in resultats] == ["b", "a", "c"]
    assert resultats[0]["texte"] == "risques"                    # payload complet
    assert resultats[0]["score"] == 1.0                          # score de la fusion
    assert (resultats[0]["rang_vectoriel"], resultats[0]["rang_bm25"]) == (3, 1)


class FauxReranker:
    """Score = 1 si le texte contient « brute », 0 sinon : fait passer c (« dette brute ») en tête."""
    def predict(self, paires, batch_size=8):
        return [1.0 if "brute" in texte else 0.0 for _, texte in paires]


def test_reranker_reordonne_les_n_candidats_puis_complete_avec_la_premiere_etape():
    # Première étape vectorielle pour « dette » : a (1,0), c (0,8), b (0).
    # n_candidats = 2 : seuls a et c sont réordonnés -> c, a ; b vient ensuite, non réordonné.
    resultats = rechercher("dette ?", FauxModele(), client_de_test(),
                           config(reranker="faux", n_candidats=2), limite=3, reranker=FauxReranker())
    assert [r["id"] for r in resultats] == ["c", "a", "b"]
    assert resultats[0]["rang_premiere_etape"] == 2
    assert "score_reranker" not in resultats[2]          # b n'est pas passé par le reranker


def test_le_top_k_ne_depend_pas_de_la_limite_demandee():
    # Le LLM (limite = k = 2) et run_eval (limite 3) doivent voir les mêmes premiers passages.
    cfg = config(reranker="faux", n_candidats=2)
    court = rechercher("dette ?", FauxModele(), client_de_test(), cfg, reranker=FauxReranker())
    long = rechercher("dette ?", FauxModele(), client_de_test(), cfg, limite=3, reranker=FauxReranker())
    assert [r["id"] for r in court] == [r["id"] for r in long][:2]
