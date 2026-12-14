import numpy as np
import pytest
from qdrant_client import QdrantClient

from ragf.configuration import ConfigRecherche
from ragf.index import construire_points, creer_collection
from ragf.recherche import recherche_vectorielle, rechercher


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


@pytest.mark.parametrize("option", [{"filtres_metadonnees": True}, {"hybride": True}, {"reranker": "r"}])
def test_une_option_pas_encore_codee_echoue_au_lieu_d_etre_ignoree(option):
    with pytest.raises(NotImplementedError):
        rechercher("dette ?", FauxModele(), client_de_test(), config(**option))
