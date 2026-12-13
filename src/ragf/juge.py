"""Fidélité : un LLM-juge vérifie que chaque affirmation d'une réponse est appuyée par les passages qu'elle cite.

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.juge --limite 2      (essai)
    python -m ragf.juge                 (toutes les réponses à juger du lot dev)
    python -m ragf.juge --ids q003 q028 --modele-juge openai/gpt-oss-120b --sortie eval/jugements/essai_120b.jsonl

Réponses jugées : celles qui ne sont pas des abstentions, sur une question qui a des preuves (les pièges ont
déjà leur métrique). Le juge ne voit que les passages CITÉS : on mesure l'attribution (chaque affirmation
est-elle appuyée par le passage qu'elle cite ?).
Juge : openai/gpt-oss-120b. Le 20b, prévu au départ (différent du générateur, quota séparé), a échoué à la
calibration (4 cas : il valide des chiffres d'une branche attribués au groupe). Le 120b est le même modèle que
le générateur : risque d'indulgence envers ses propres réponses, contrôlé par une validation humaine. Le juge fait partie de l'outil de mesure : lui imposer un format de sortie est légitime,
mais ce format est quand même vérifié (lire_verdict).
Reprenable comme ragf.generer_reponses. Sortie : eval/jugements/<configuration>_<lot>.jsonl
"""
import argparse
import re
import time
from datetime import datetime
from pathlib import Path

from ragf.evaluation import est_abstention
from ragf.generation import MESSAGE_ABSTENTION, creer_client, numeros_cites
from ragf.generer_reponses import ajouter_ligne, ids_deja_faits
from ragf.jsonl import lire_jsonl

MODELE_JUGE = "openai/gpt-oss-120b"  # choisi après calibration (13 déc.) : le 20b validait des erreurs de périmètre
SCORE_VERDICT = {"fidele": 1.0, "partiel": 0.5, "infidele": 0.0}

PROMPT_JUGE = """Tu es un vérificateur rigoureux de réponses sur des documents financiers.
On te donne une question, la réponse d'un assistant et les passages que cette réponse cite.
Ta tâche : vérifier si chaque affirmation de la réponse est appuyée par le passage qu'elle cite.

Règles :
1. N'utilise aucune connaissance extérieure : seuls les passages cités comptent.
2. Une affirmation est appuyée seulement si un passage cité le dit explicitement, avec :
   - le même périmètre (le groupe entier ou une seule branche, les comptes consolidés ou ceux de la société mère) ;
   - la même nature (chiffre publié ou ajusté, réalisé ou prévu / objectif) ;
   - la même période et la même unité.
   Un arrondi ou une reformulation fidèle est accepté.
3. Avant de juger un chiffre, identifie DE QUOI PARLE le passage autour de ce chiffre, en lisant les phrases et
   les titres voisins : le groupe entier, une branche ou une activité, une filiale, la société mère seule, une
   prévision ou un objectif. Si la réponse attribue au groupe un chiffre qui concerne une branche, ou présente une
   prévision comme un résultat, l'affirmation n'est PAS appuyée, même si le nombre est identique.
4. Procède ainsi : liste les affirmations de la réponse (chiffres, faits) ; pour chacune, indique de quoi parle
   le passage cité, puis si l'affirmation est appuyée, en une ou deux phrases.
5. Termine par une ligne seule, exactement sous l'une de ces formes :
   VERDICT: FIDELE      (toutes les affirmations sont appuyées)
   VERDICT: PARTIEL     (certaines sont appuyées, d'autres non)
   VERDICT: INFIDELE    (aucune n'est appuyée, ou l'affirmation principale ne l'est pas)"""


def construire_messages_juge(question, reponse, passages, numeros):
    """Messages pour le juge : les règles, puis la question, la réponse et les seuls passages cités.

    Les passages gardent leur numéro d'origine ([3] reste [3]) pour que le juge suive les citations.
    Un numéro qui ne correspond à aucun passage est signalé comme tel.
    """
    blocs = []
    for n in numeros:
        if 1 <= n <= len(passages):
            p = passages[n - 1]
            blocs.append(f"[{n}] ({p['entreprise']}, DEU {p['annee_rapport']}, p. {p['page_debut']})\n{p['texte']}")
        else:
            blocs.append(f"[{n}] (passage inexistant : citation invalide)")
    contenu = (f"Question : {question}\n\nRéponse à vérifier :\n{reponse}\n\n"
               f"Passages cités :\n\n" + "\n\n".join(blocs))
    return [{"role": "system", "content": PROMPT_JUGE}, {"role": "user", "content": contenu}]


def lire_verdict(texte):
    """Verdict du juge : "fidele", "partiel", "infidele", ou None s'il est introuvable.

    Tolérant à la mise en forme (gras, accents, casse) ; prend le DERNIER verdict du texte,
    au cas où le juge mentionne les trois formes en réfléchissant.
    """
    # entre « VERDICT » et le mot : n'importe quel mélange d'espaces, d'astérisques et de deux-points
    # (« VERDICT: FIDELE », « **Verdict** : INFIDELE », « VERDICT : **partiel** »)
    trouves = re.findall(r"VERDICT[\s*:]*(FID[EÈ]LE|PARTIEL|INFID[EÈ]LE)", texte, flags=re.IGNORECASE)
    if not trouves:
        return None
    return trouves[-1].lower().replace("è", "e")


def a_juger(question, reponse):
    """Une réponse se juge si elle n'est pas une abstention et que la question a des preuves."""
    return bool(question["preuves"]) and not est_abstention(reponse, MESSAGE_ABSTENTION)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--configuration", default="baseline")
    parser.add_argument("--lot", choices=["dev", "test"], default="dev")
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--pause", type=float, default=25, help="durée minimale (s) par jugement")
    parser.add_argument("--modele-juge", default=MODELE_JUGE)
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    parser.add_argument("--ids", nargs="+", default=None, help="juger seulement ces questions (ex. --ids q003 q028)")
    parser.add_argument("--sortie", type=Path, default=None,
                        help="fichier de sortie (par défaut eval/jugements/<configuration>_<lot>.jsonl)")
    args = parser.parse_args()

    questions = {q["id"]: q for q in lire_jsonl(args.questions)}
    reponses = lire_jsonl(Path("eval/reponses") / f"{args.configuration}_{args.lot}.jsonl")
    sortie = args.sortie or Path("eval/jugements") / f"{args.configuration}_{args.lot}.jsonl"
    candidates = [r for r in reponses if a_juger(questions[r["id"]], r["reponse"])]
    if args.ids:
        candidates = [r for r in candidates if r["id"] in args.ids]
    faits = ids_deja_faits(sortie)
    a_faire = [r for r in candidates if r["id"] not in faits]
    if args.limite is not None:
        a_faire = a_faire[:args.limite]
    print(f"{len(candidates)} réponses à juger, {len(faits)} déjà jugées ; {len(a_faire)} à traiter "
          f"(juge {args.modele_juge}).")
    if not a_faire:
        return

    from openai import RateLimitError
    client = creer_client()
    try:
        for i, r in enumerate(a_faire, start=1):
            debut = time.time()
            numeros = numeros_cites(r["reponse"])
            messages = construire_messages_juge(r["question"], r["reponse"], r["passages"], numeros)
            try:
                rep = client.chat.completions.create(model=args.modele_juge, messages=messages, temperature=0)
            except RateLimitError:
                print("\nQuota Groq atteint. Relancer la même commande plus tard (jugements conservés).")
                break
            texte = rep.choices[0].message.content or ""
            verdict = lire_verdict(texte)
            ajouter_ligne({"id": r["id"], "verdict": verdict, "justification": texte, "numeros_cites": numeros,
                           "modele_juge": args.modele_juge, "date": datetime.now().isoformat(timespec="seconds")},
                          sortie)
            print(f"[{i}/{len(a_faire)}] {r['id']} : {verdict} ({time.time() - debut:.1f} s)")
            attente = args.pause - (time.time() - debut)
            if attente > 0 and i < len(a_faire):
                time.sleep(attente)
    except KeyboardInterrupt:
        print("\nInterrompu : jugements déjà enregistrés conservés.")
    print(f"Total : {len(ids_deja_faits(sortie))}/{len(candidates)} réponses jugées.")


if __name__ == "__main__":
    main()
