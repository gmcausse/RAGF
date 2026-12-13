"""Métriques d'évaluation : recherche (Recall@k, MRR) et génération (abstention, exactitude numérique).

Fonctions pures : elles prennent des chunks (payloads renvoyés par rechercher()), des preuves
(lues dans eval/questions.jsonl) et des réponses enregistrées, sans appel à Qdrant ni au LLM.
Conventions (pages, règle de pertinence) : voir eval/README.md.
"""
import re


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


# Un nombre écrit à la française, suivi éventuellement d'un mot d'échelle.
#   (?<![\d,])                  pas collé à un chiffre ou une virgule avant (on ne commence pas au milieu d'un nombre)
#   \d{1,3}(?:[   ]\d{3})+   1 à 3 chiffres puis des groupes de 3 séparés par une espace
#                               (normale, insécable ou fine insécable) : « 27 263 », « 195 610 »
#   |\d+                        ou des chiffres sans séparateur : « 2025 », « 57 »
#   (?:,\d+)?                   partie décimale éventuelle : « ,2 » dans « 57,2 »
#   (?!\d)                      pas suivi d'un chiffre
#   \s*(milliards?|Mds?|G|millions?|M)(?![a-zA-Z])   mot d'échelle éventuel, pas suivi d'une lettre
#                               (« G$ » et « M€ » oui ; « GW » et « Mt » non : ce sont des unités, pas des échelles)
#   puis devise éventuelle : « d'euros », « de dollars », « € », « $ », « EUR », « USD »
#                               (ajouté le 13 déc. : « 27 263 millions d'euros » était compté juste pour des dollars, q011)
MOTIF_NOMBRE = re.compile(
    r"(?<![\d,])(?P<nombre>(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:,\d+)?)(?!\d)"
    r"(?:\s*(?P<echelle>milliards?|Mds?|G|millions?|M)(?![a-zA-Z]))?"
    r"(?:\s*(?:d['’]|de\s+)?\s*(?P<devise>euros?|dollars?|€|\$|EUR|USD)(?![a-zA-Z]))?"
)
DEVISE = {"euro": "EUR", "euros": "EUR", "€": "EUR", "EUR": "EUR",
          "dollar": "USD", "dollars": "USD", "$": "USD", "USD": "USD"}


def extraire_nombres(texte):
    """Nombres présents dans un texte, avec leur mot d'échelle éventuel.

    Renvoie une liste de triplets (nombre, echelle, devise) : nombre est un float, echelle une chaîne
    (« milliards », « M »…) ou None, devise "EUR", "USD" ou None.
    Exemple : "**4,4 milliards d'euros** en 2024 [1]" -> [(4.4, "milliards", "EUR"), (2024.0, None, None), (1.0, None, None)]
    """
    nombres = []
    for correspondance in MOTIF_NOMBRE.finditer(texte):
        brut = correspondance.group("nombre")          # ex. "27\u202f263,5"
        for espace in (" ", "\u00a0", "\u202f"):     # espace normale, insécable, fine insécable
            brut = brut.replace(espace, "")             # "27263,5"
        nombre = float(brut.replace(",", "."))         # 27263.5
        devise = DEVISE.get(correspondance.group("devise"))   # None si aucune devise écrite
        nombres.append((nombre, correspondance.group("echelle"), devise))
    return nombres


ECHELLES_MILLIARD = {"milliard", "milliards", "Md", "Mds", "G"}
UNITES_EN_MILLIONS = {"MEUR", "MUSD"}
DEVISE_ATTENDUE = {"MEUR": "EUR", "EUR": "EUR", "MUSD": "USD", "USD": "USD"}


def valeur_retrouvee(nombres, valeur, unite, tolerance):
    """Indique si la valeur attendue figure parmi les nombres extraits d'une réponse.

    nombres   : liste de triplets (nombre, echelle, devise) renvoyée par extraire_nombres().
    valeur    : valeur attendue, dans l'unité `unite` (ex. 195610 pour 195 610 M$).
    unite     : unité de la valeur attendue ("MUSD", "MEUR", "EUR", "GW", ...).
    tolerance : écart relatif accepté (0.005 = 0,5 %).

    Pour une valeur en millions, un nombre suivi de « milliards » (ou Md, G) est multiplié par 1 000 :
    « 195,6 milliards » est retrouvé pour 195 610 millions.
    Une devise écrite et contraire à celle attendue (« euros » pour des MUSD) est refusée ;
    sans devise écrite, on ne peut pas trancher : le nombre est accepté.
    """
    attendue = DEVISE_ATTENDUE.get(unite)
    for nombre, echelle, devise in nombres:
        if attendue and devise and devise != attendue:
            continue                                     # mauvaise devise : ce nombre ne compte pas
        if unite in UNITES_EN_MILLIONS and echelle in ECHELLES_MILLIARD:
            nombre = nombre * 1000                       # milliards -> millions
        if abs(nombre - valeur) <= tolerance * abs(valeur):
            return True                                  # un seul nombre suffit
    return False


def exactitude(question, reponse):
    """Part des valeurs attendues (non dérivées) retrouvées dans la réponse.

    question : la ligne de questions.jsonl ("valeurs", chacune avec "valeur", "unite", "tolerance", "derivee").
    reponse  : le texte de la réponse du LLM.

    Renvoie un float entre 0 et 1, ou None si la question n'a aucune valeur à vérifier
    (question piège ou qualitative). Une abstention ne contient pas la valeur : elle compte 0.
    Les valeurs dérivées (écart, variation, %) sont ignorées : elles testent le calcul du LLM, pas le RAG.
    """
    attendues = [v for v in question["valeurs"] if not v.get("derivee")]
    if not attendues:
        return None
    nombres = extraire_nombres(reponse)                  # une seule extraction pour toutes les valeurs
    trouvees = 0
    for v in attendues:
        if valeur_retrouvee(nombres, v["valeur"], v["unite"], v["tolerance"]):
            trouvees += 1
    return trouvees / len(attendues)


def precision_citations(question, passages, numeros):
    """Part des passages cités qui couvrent au moins une preuve de la question.

    question : la ligne de questions.jsonl ("preuves", ...).
    passages : les passages envoyés au LLM, dans l'ordre (le passage [1] est passages[0]).
    numeros  : les numéros cités dans la réponse (renvoyés par generation.numeros_cites).

    Un numéro hors limites (ex. [7] avec 5 passages) est une citation inventée : il compte comme non pertinent.
    Renvoie None si la question n'a aucune preuve (piège) ou si la réponse ne cite rien.
    """
    if not question["preuves"] or not numeros:
        return None
    pertinents = 0
    for n in numeros:
        if not 1 <= n <= len(passages):
            continue                                     # citation inventée : comptée comme non pertinente
        passage = passages[n - 1]                        # [1] = passages[0]
        if any(chunk_couvre_preuve(passage, preuve) for preuve in question["preuves"]):
            pertinents += 1
    return pertinents / len(numeros)                     # dénominateur : TOUS les numéros cités, invalides compris
