"""Génération : réponse du LLM à partir des seuls passages trouvés, avec citations et abstention.

passages (sortie de rechercher) ──formater_passages──► texte numéroté [1], [2]…
question + texte numéroté ──construire_messages──► messages system + user ──generer──► réponse

Le LLM est appelé au format OpenAI (Groq, offre gratuite). Changer de fournisseur = changer
l'adresse, le modèle et la clé, pas le code.

Sécurité : la clé d'API est lue dans ~/.config/ragf/.env, hors du dépôt. Elle n'est jamais
affichée, ni dans un message d'erreur, ni dans un notebook.
"""
import os
import re
from pathlib import Path

CHEMIN_ENV = Path.home() / ".config" / "ragf" / ".env"
URL_GROQ = "https://api.groq.com/openai/v1"
MODELE_PAR_DEFAUT = "openai/gpt-oss-120b"  # modèle « production » de Groq (vérifié le 17 nov. 2026)

MESSAGE_ABSTENTION = "Je ne trouve pas cette information dans les documents fournis."

PROMPT_SYSTEME = f"""Tu es un assistant d'analyse financière. Tu réponds à des questions sur des entreprises \
du CAC 40 à partir d'extraits de leurs documents d'enregistrement universel (DEU).

Règles :
1. Réponds uniquement à partir des passages fournis. N'utilise jamais tes propres connaissances.
2. Après chaque affirmation, cite le ou les passages qui la justifient avec leur numéro entre crochets, par exemple [2] ou [1][3].
3. Si les passages ne permettent pas de répondre, réponds exactement : « {MESSAGE_ABSTENTION} »
4. Donne chaque chiffre avec son unité et son année ou sa période (par exemple « 195 610 millions de dollars en 2024 »).
5. Réponds en français, de façon concise."""


def formater_passages(passages: list[dict]) -> str:
    """Numérote les passages à partir de 1, avec leur source, pour le prompt.

    Exemple de bloc :
        [1] (totalenergies, DEU 2024, p. 49)
        troisième année consécutive. TotalEnergies a poursuivi...
    Les blocs sont séparés par une ligne vide.
    """
    
    blocs = []
    for n, passage in enumerate(passages, start=1):
        bloc = f"[{n}] ({passage['entreprise']}, DEU {passage['annee_rapport']}, p. {passage['page_debut']})\n{passage['texte']}"
        blocs.append(bloc)
    return "\n\n".join(blocs)


def construire_messages(question: str, passages: list[dict]) -> list[dict]:
    """Messages à envoyer au LLM : les règles (system), puis les passages et la question (user)."""

    texte_passages = formater_passages(passages)
    return [
        {"role": "system", "content": PROMPT_SYSTEME},
        {"role": "user", "content": f"Passages :\n\n{texte_passages}\n\nQuestion : {question}"}
    ]


def creer_client():
    """Client OpenAI pointé vers Groq, avec la clé lue dans ~/.config/ragf/.env.

    Lève une erreur claire si la clé est absente, sans jamais l'afficher.
    """
    from dotenv import load_dotenv
    from openai import OpenAI

    load_dotenv(CHEMIN_ENV)
    cle = os.environ.get("GROQ_API_KEY")
    if not cle:
        raise RuntimeError(f"GROQ_API_KEY introuvable : vérifier le fichier {CHEMIN_ENV}")
    return OpenAI(api_key=cle, base_url=URL_GROQ)


def generer(question: str, passages: list[dict], client, modele: str = MODELE_PAR_DEFAUT) -> str:
    """Envoie la question et les passages au LLM et renvoie le texte de sa réponse.

    Température 0 : le modèle choisit toujours les mots les plus probables, donc la même question
    donne (presque) toujours la même réponse. Indispensable pour une évaluation reproductible.
    """
    reponse = client.chat.completions.create(
        model=modele,
        messages=construire_messages(question, passages),
        temperature=0,
    )
    return reponse.choices[0].message.content


def numeros_cites(reponse: str) -> list[int]:
    """Numéros des passages cités dans la réponse, sans doublons, dans l'ordre d'apparition.

    Exemple : "La dette baisse [2]. Les ventes montent [1][2]." -> [2, 1]
    Formats reconnus : [n] (celui du prompt), et 【n】 ou 【n†L1-L4】 (crochets pleine largeur, que
    gpt-oss utilise souvent malgré la consigne : 17 citations sur 38 dans les réponses de la baseline).
    "[1, 2]" n'est pas compté.
    Sert à afficher les sources citées (ragf.ask) et à mesurer la précision des citations (semaine 4).
    """
    # crochet ouvrant droit ou pleine largeur, numéro capturé, « †… » facultatif (non capturé), crochet fermant
    trouves = re.findall(r"[\[【](\d+)(?:†[^\]】]*)?[\]】]", reponse)
    numeros = [int(t) for t in trouves]
    return list(dict.fromkeys(numeros))

