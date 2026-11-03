import json

from ragf.jsonl import ecrire_jsonl, lire_jsonl


def test_ecrire_jsonl(tmp_path):
    # un objet par ligne, accents conservés, dossier parent créé
    blocs = [{"id": "a_1", "texte": "Évolution"}, {"id": "a_2", "texte": "| A |\n| 1 |"}]
    chemin = tmp_path / "sous_dossier" / "test.jsonl"
    ecrire_jsonl(blocs, chemin)
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    assert [json.loads(l) for l in lignes] == blocs
    assert "Évolution" in lignes[0]  # ensure_ascii=False : pas de \u00c9
    assert not chemin.with_suffix(".tmp").exists()  # le fichier temporaire a été renommé


def test_lire_jsonl_relit_ce_qui_a_ete_ecrit(tmp_path):
    objets = [{"texte": "73 Md€", "page": 12, "sections": ["A", "B"]}, {"texte": ""}]
    chemin = tmp_path / "test.jsonl"
    ecrire_jsonl(objets, chemin)
    assert lire_jsonl(chemin) == objets


def test_lire_jsonl_ignore_les_lignes_vides(tmp_path):
    chemin = tmp_path / "test.jsonl"
    chemin.write_text('{"a": 1}\n\n{"a": 2}\n', encoding="utf-8")
    assert lire_jsonl(chemin) == [{"a": 1}, {"a": 2}]
