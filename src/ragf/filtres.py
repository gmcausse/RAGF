"""Filtres par métadonnées : l'entreprise et les années de rapport visées par une question.

Pourquoi : pour un embedding, « résultat net d'Engie 2023 » et « … 2025 » sont presque la même phrase
(l'année n'est qu'un token parmi d'autres). Or 25 % du top 5 de la baseline vient d'une autre année.
L'entreprise et l'année sont des faits, pas du sens : on les tire de la question par des règles,
puis Qdrant ne cherche que parmi les chunks dont le payload correspond (voir ragf.recherche).

Un filtre faux rend le bon passage introuvable : en cas de doute, ne pas filtrer (ensemble vide).
Ce module ne dépend pas de Qdrant : la traduction en filtre Qdrant est dans ragf.recherche.
"""
import re

ANNEES_CORPUS = {2023, 2024, 2025}  # années des DEU indexés (à étendre en semaine 7)

# Façons d'écrire chaque entreprise (en minuscules) -> nom dans le payload des chunks.
# Pas d'alias « total » : il reconnaîtrait « le total de l'actif ». Pas de maisons (Dior, Louis Vuitton) :
# trop ambigu pour un filtre strict, qui rendrait introuvable tout ce qui ne vient pas du bon DEU.
ALIAS_ENTREPRISES = {
    "totalenergies": "totalenergies",
    "total energies": "totalenergies",
    "engie": "engie",
    "lvmh": "lvmh",
    "moët hennessy": "lvmh",
}


def extraire_filtres(question: str) -> dict:
    """Entreprises et années de rapport visées par la question.

    Renvoie {"entreprises": set[str], "annees_rapport": set[int]} ; un ensemble vide = pas de filtre
    sur ce champ. Les entreprises s'écrivent comme dans le payload : "totalenergies", "engie", "lvmh".

    Règles pour les années (voir tests/test_filtres.py) :
      - « DEU N » écrit dans la question → {N} seulement (prioritaire sur les autres années) ;
      - sinon chaque année N citée → {N, N+1} (le DEU N+1 reprend les chiffres de N en comparatif) ;
      - on ne garde que les années de ANNEES_CORPUS ; s'il ne reste rien, pas de filtre.
    """
    texte = question.casefold()  # « ENGIE », « Engie », « engie » -> même chose

    # \b = frontière de mot : « engie » est trouvé dans « d'Engie », mais un alias ne peut pas
    # être reconnu au milieu d'un autre mot.
    entreprises = {nom for alias, nom in ALIAS_ENTREPRISES.items()
                   if re.search(rf"\b{re.escape(alias)}\b", texte)}

    deu = {int(a) for a in re.findall(r"\bdeu\s+(20\d{2})\b", texte)}
    if deu:
        candidates = deu  # le rapport est désigné explicitement : les autres années sont des cibles
    else:
        candidates = set()
        for annee in map(int, re.findall(r"\b(20\d{2})\b", texte)):
            candidates |= {annee, annee + 1}  # chiffres de N : dans le DEU N et, en comparatif, le DEU N+1

    return {"entreprises": entreprises, "annees_rapport": candidates & ANNEES_CORPUS}
