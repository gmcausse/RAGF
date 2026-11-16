import json

import numpy as np
import pytest

from ragf.embeddings import charger_embeddings, construire_embeddings, encoder_chunks
from ragf.jsonl import ecrire_jsonl


class FauxModele:
    """Remplace bge-m3 dans les tests : même méthode encode(), résultat instantané.

    Le vecteur d'un texte encode sa longueur, ce qui permet de vérifier l'alignement
    entre identifiants et vecteurs. Compte aussi les appels.
    """
    def __init__(self):
        self.appels = 0

    def encode(self, textes, batch_size, normalize_embeddings, show_progress_bar):
        self.appels += 1
        return np.array([[len(t), 1.0, 0.0] for t in textes], dtype=np.float32)


CHUNKS = [
    {"id": "engie_2024_c00000", "texte": "a"},
    {"id": "engie_2024_c00001", "texte": "abc"},
    {"id": "engie_2024_c00002", "texte": "ab"},
]


def test_encoder_chunks_aligne_ids_et_vecteurs():
    ids, vecteurs = encoder_chunks(CHUNKS, FauxModele())
    assert ids == ["engie_2024_c00000", "engie_2024_c00001", "engie_2024_c00002"]
    assert vecteurs.shape == (3, 3)
    assert list(vecteurs[:, 0]) == [1, 3, 2]  # ligne i = vecteur du texte du chunk ids[i]


def test_construire_embeddings_ecrit_et_relit(tmp_path):
    ecrire_jsonl(CHUNKS, tmp_path / "chunks" / "engie_2024.jsonl")
    sortie = tmp_path / "emb"

    encodes = construire_embeddings(tmp_path / "chunks", sortie, FauxModele())

    assert encodes == ["engie_2024"]
    ids, vecteurs = charger_embeddings(sortie, "engie_2024")
    assert ids == [c["id"] for c in CHUNKS]
    assert vecteurs.dtype == np.float32
    assert list(vecteurs[:, 0]) == [1, 3, 2]
    assert not list(sortie.glob("*.tmp"))  # fichier temporaire bien renommé


def test_construire_embeddings_saute_les_deu_deja_faits(tmp_path):
    ecrire_jsonl(CHUNKS, tmp_path / "chunks" / "engie_2024.jsonl")
    ecrire_jsonl(CHUNKS[:1], tmp_path / "chunks" / "lvmh_2024.jsonl")
    sortie = tmp_path / "emb"

    modele = FauxModele()
    assert construire_embeddings(tmp_path / "chunks", sortie, modele) == ["engie_2024", "lvmh_2024"]
    assert construire_embeddings(tmp_path / "chunks", sortie, modele) == []  # relance : rien à refaire
    assert modele.appels == 2                                                # 2 DEU encodés, une seule fois


def test_construire_embeddings_refait_un_deu_interrompu(tmp_path):
    """Arrêt entre l'écriture des ids et celle du .npy : le DEU doit être recalculé."""
    ecrire_jsonl(CHUNKS, tmp_path / "chunks" / "engie_2024.jsonl")
    sortie = tmp_path / "emb"
    sortie.mkdir()
    (sortie / "engie_2024.ids.json").write_text(json.dumps(["vieux"]), encoding="utf-8")

    assert construire_embeddings(tmp_path / "chunks", sortie, FauxModele()) == ["engie_2024"]
    assert charger_embeddings(sortie, "engie_2024")[0] == [c["id"] for c in CHUNKS]


def test_charger_embeddings_detecte_un_desalignement(tmp_path):
    (tmp_path / "x.ids.json").write_text(json.dumps(["a", "b"]), encoding="utf-8")
    np.save(tmp_path / "x.npy", np.zeros((3, 4), dtype=np.float32))
    with pytest.raises(ValueError):
        charger_embeddings(tmp_path, "x")
