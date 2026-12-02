"""Métriques d'évaluation de la recherche (Recall@k, MRR).

Fonctions pures : elles prennent des chunks (payloads renvoyés par rechercher())
et des preuves (lues dans eval/questions.jsonl), sans appel à Qdrant ni au LLM.
Conventions (pages, règle de pertinence) : voir eval/README.md.
"""


def chunk_couvre_preuve(chunk, preuve):
    """Indique si un chunk contient une des pages attendues pour une preuve.

    chunk  : dict avec au moins "entreprise", "annee_rapport", "page_debut", "page_fin"
             (le payload renvoyé par rechercher()).
    preuve : dict {"element": ..., "sources": [{"entreprise", "annee_rapport", "pages"}, ...]}
             Les sources sont des alternatives : une seule suffit.

    Renvoie True si le chunk a la bonne entreprise, la bonne année de rapport,
    et si son intervalle [page_debut, page_fin] contient au moins une page de la source.
    """

    for source in preuve['sources']:
        if chunk["entreprise"] != source["entreprise"] or chunk["annee_rapport"] != source["annee_rapport"] :
            continue
        for page in source["pages"]:
            if page >= chunk["page_debut"] and page <= chunk["page_fin"]:
                return True
    return False


def recall(chunks, preuves, k):
    """Part des preuves couvertes par au moins un des k premiers chunks.

    chunks  : liste de chunks triés par score décroissant (résultat de rechercher()).
    preuves : liste des preuves de la question.
    k       : nombre de chunks considérés (seuls chunks[:k] comptent).

    Renvoie un float entre 0 et 1, ou None si la question n'a aucune preuve
    (question piège : le Recall n'a pas de sens).
    """

    if not preuves:
        return None
    top_k = chunks[:k]
    count = 0
    for preuve in preuves:
        for chunk in top_k:
            if chunk_couvre_preuve(chunk, preuve):
                count += 1
                break
    return count / len(preuves)


def rang_reciproque(chunks, preuves, k):
    """1 / position du premier chunk (parmi les k premiers) qui couvre une des preuves.

    chunks  : liste de chunks triés par score décroissant (résultat de rechercher()).
    preuves : liste des preuves de la question.
    k       : nombre de chunks considérés.

    Les positions commencent à 1 : premier chunk pertinent en tête -> 1.0, en 2e -> 0.5, etc.
    Renvoie 0.0 si aucun des k premiers chunks ne couvre de preuve,
    et None si la question n'a aucune preuve (question piège).
    La moyenne de cette valeur sur les questions est le MRR.
    """
    
    if not preuves:
        return None
    top_k = chunks[:k]
    for position, chunk in enumerate(top_k, start=1):
        for preuve in preuves:
            if chunk_couvre_preuve(chunk, preuve):
                return 1 / position
    return 0.0


def moyenne(valeurs):
    """Moyenne des valeurs qui ne sont pas None ; None s'il n'en reste aucune.

    Les None viennent des questions pièges (aucune preuve) : on les ignore,
    au lieu de les compter comme des 0 qui feraient baisser le score à tort.
    """
    somme = 0
    nombre = 0
    for v in valeurs:
        if v is None:
            continue  # question piège : pas de score
        somme += v
        nombre += 1
    if nombre == 0:  # aucune valeur gardée (liste vide ou que des None)
        return None
    return somme / nombre


# ---------------------------------------------------------------------------
# Métriques de génération (calculées sur les réponses enregistrées, sans appel au LLM)
# ---------------------------------------------------------------------------

def est_abstention(reponse, message_abstention):
    """Indique si la réponse du LLM est le message d'abstention (à la mise en forme près).

    Le LLM peut entourer le message de guillemets (« », "), de gras (**), d'espaces ou de
    retours à la ligne, ou oublier le point final : on compare après normalisation.
    Exemple : '« Je ne trouve pas cette information dans les documents fournis. »' -> True
    """

    def normalize(texte):
        texte = texte.replace("«", "")
        texte = texte.replace("»", "")
        texte = texte.replace('"', "")
        texte = texte.replace("*", "")
        texte = texte.strip()
        texte = texte.rstrip(".")
        return texte

    return normalize(reponse) == normalize(message_abstention)

                


def classer_reponse(question, passages, reponse, message_abstention):
    """Range une réponse du LLM dans une des six catégories de l'abstention.

    question : la ligne de questions.jsonl ("type", "preuves", ...).
    passages : les passages envoyés au LLM (enregistrés avec la réponse).
    reponse  : le texte de la réponse du LLM.

    Questions pièges : "piege_abstention" (réussite) ou "piege_reponse" (à classer à la main).
    Autres questions, selon que TOUTES les preuves étaient dans les passages et que le LLM s'est abstenu :
        toutes les preuves + réponse     -> "reponse_avec_preuves"
        toutes les preuves + abstention  -> "faux_refus"
        preuves manquantes + abstention  -> "abstention_justifiee"
        preuves manquantes + réponse     -> "reponse_sans_preuves"
    """

    abstention = est_abstention(reponse, message_abstention)
    if question["type"] == "piege":
        if abstention :
            return "piege_abstention"
        return "piege_reponse"
    preuves_completes = recall(passages, question["preuves"], len(passages)) == 1.0
    if preuves_completes and not abstention:
        return "reponse_avec_preuves"
    if preuves_completes and abstention:
        return "faux_refus"
    if not preuves_completes and not abstention:
        return "reponse_sans_preuves"
    return "abstention_justifiee"
