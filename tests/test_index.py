import json

import numpy as np
import pytest
from qdrant_client import QdrantClient

from ragf.index import construire_points, creer_collection, indexer
from ragf.jsonl import ecrire_jsonl


def _chunks(nom, n):
    return [{"id": f"{nom}_c{i:05d}", "texte": f"texte {i}", "entreprise": nom.split("_")[0]} for i in range(n)]


def _ecrire_deu(dossier, nom, n, dimension=4):
    """Écrit les chunks d'un faux DEU et ses embeddings (vecteurs aléatoires normalisés)."""
    chunks = _chunks(nom, n)
    ecrire_jsonl(chunks, dossier / "chunks" / f"{nom}.jsonl")
    emb = dossier / "emb"
    emb.mkdir(exist_ok=True)
    vecteurs = np.random.default_rng(0).normal(size=(n, dimension)).astype(np.float32)
    vecteurs /= np.linalg.norm(vecteurs, axis=1, keepdims=True)
    (emb / f"{nom}.ids.json").write_text(json.dumps([c["id"] for c in chunks]), encoding="utf-8")
    np.save(emb / f"{nom}.npy", vecteurs)
    return chunks, vecteurs


def test_construire_points():
    chunks = _chunks("engie_2024", 3)
    vecteurs = np.eye(3, dtype=np.float32)
    points = construire_points(chunks, vecteurs, premier_id=10)
    assert [p.id for p in points] == [10, 11, 12]
    assert points[1].payload == chunks[1]
    assert points[1].vector == [0.0, 1.0, 0.0]


def test_construire_points_refuse_un_desalignement():
    with pytest.raises(ValueError):  # strict=True dans zip
        construire_points(_chunks("engie_2024", 3), np.eye(2, dtype=np.float32), premier_id=0)


def test_creer_collection_repart_de_zero():
    client = QdrantClient(":memory:")
    creer_collection(client, "c", dimension=3)
    client.upsert("c", points=construire_points(_chunks("x", 2), np.eye(2, 3, dtype=np.float32), 0))
    creer_collection(client, "c", dimension=3)  # recréée : les anciens points disparaissent
    assert client.count("c", exact=True).count == 0


def test_indexer_identifiants_globaux_et_payload(tmp_path):
    _ecrire_deu(tmp_path, "engie_2024", 5)
    chunks_lvmh, vecteurs_lvmh = _ecrire_deu(tmp_path, "lvmh_2024", 3)
    client = QdrantClient(":memory:")

    resultats = indexer(client, "test", tmp_path / "chunks", tmp_path / "emb", taille_paquet=2)

    assert resultats == {"engie_2024": 5, "lvmh_2024": 3}
    assert client.count("test", exact=True).count == 8           # aucun DEU n'a écrasé l'autre
    point = client.retrieve("test", ids=[5])[0]                  # 1er chunk de LVMH = id 5
    assert point.payload["id"] == "lvmh_2024_c00000"
    # La recherche avec le vecteur d'un chunk le retrouve en premier
    meilleur = client.query_points("test", query=vecteurs_lvmh[2].tolist(), limit=1).points[0]
    assert meilleur.payload["id"] == chunks_lvmh[2]["id"]


def test_indexer_refuse_des_embeddings_decales(tmp_path):
    _ecrire_deu(tmp_path, "engie_2024", 3)
    (tmp_path / "emb" / "engie_2024.ids.json").write_text(
        json.dumps(["engie_2024_c00001", "engie_2024_c00000", "engie_2024_c00002"]), encoding="utf-8")
    with pytest.raises(ValueError):
        indexer(QdrantClient(":memory:"), "test", tmp_path / "chunks", tmp_path / "emb")
