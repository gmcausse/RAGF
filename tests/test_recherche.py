import numpy as np
from qdrant_client import QdrantClient

from ragf.index import construire_points, creer_collection
from ragf.recherche import rechercher


class FauxModele:
    """Encode « dette » vers l'axe 0 et tout le reste vers l'axe 1 (vecteurs déjà normalisés)."""
    def encode(self, textes, normalize_embeddings):
        return np.array([[1.0, 0.0] if "dette" in t else [0.0, 1.0] for t in textes], dtype=np.float32)


def test_rechercher_renvoie_les_plus_proches_avec_leur_score():
    chunks = [{"id": "a", "texte": "dette nette"}, {"id": "b", "texte": "risques"}, {"id": "c", "texte": "dette brute"}]
    vecteurs = np.array([[1.0, 0.0], [0.0, 1.0], [0.8, 0.6]], dtype=np.float32)
    client = QdrantClient(":memory:")
    creer_collection(client, "test", dimension=2)
    client.upsert("test", points=construire_points(chunks, vecteurs, premier_id=0))

    resultats = rechercher("Quelle est la dette ?", FauxModele(), client, "test", k=2)

    assert [r["id"] for r in resultats] == ["a", "c"]           # les 2 plus proches, dans l'ordre
    assert resultats[0]["texte"] == "dette nette"               # le payload complet est renvoyé
    assert abs(resultats[0]["score"] - 1.0) < 1e-6              # même direction : cosinus = 1
    assert abs(resultats[1]["score"] - 0.8) < 1e-6
