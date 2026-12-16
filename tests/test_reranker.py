from ragf.reranker import reordonner


class FauxCrossEncodeur:
    """Score = nombre de mots de la question présents dans le texte."""
    def __init__(self):
        self.tailles_lot = []

    def predict(self, paires, batch_size=8):
        self.tailles_lot.append(batch_size)
        return [sum(m in texte for m in question.split()) for question, texte in paires]


def test_reordonner_trie_par_score_et_garde_la_trace_du_rang_initial():
    chunks = [{"id": "a", "texte": "risques"}, {"id": "b", "texte": "dette nette"}, {"id": "c", "texte": "dette"}]
    resultats = reordonner("dette nette", chunks, FauxCrossEncodeur())
    assert [r["id"] for r in resultats] == ["b", "c", "a"]
    assert [r["rang_premiere_etape"] for r in resultats] == [2, 3, 1]
    assert resultats[0]["score"] == resultats[0]["score_reranker"] == 2.0
    assert resultats[0]["texte"] == "dette nette"                       # payload conservé


def test_reordonner_ex_aequo_garde_l_ordre_de_la_premiere_etape():
    chunks = [{"id": "x", "texte": "dette"}, {"id": "y", "texte": "dette"}]
    assert [r["id"] for r in reordonner("dette", chunks, FauxCrossEncodeur())] == ["x", "y"]


def test_reordonner_liste_vide_sans_appel_au_modele():
    modele = FauxCrossEncodeur()
    assert reordonner("dette", [], modele) == []
    assert modele.tailles_lot == []
