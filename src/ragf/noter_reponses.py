"""Métriques de génération calculées sur les réponses enregistrées (aucun appel au LLM).

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.noter_reponses                 (configuration « baseline », lot dev)

Entrées : eval/questions.jsonl et eval/reponses/<configuration>_<lot>.jsonl (ragf.generer_reponses).
Abstention (six catégories, voir evaluation.classer_reponse), exactitude numérique (valeurs non dérivées),
précision des citations, fidélité (si eval/jugements/<configuration>_<lot>.jsonl existe, voir ragf.juge), latence.
Les scores du lot dev sont écrits dans eval/ablation.csv.
"""
import argparse
from collections import Counter
from pathlib import Path

from ragf.evaluation import classer_reponse, exactitude, moyenne, precision_citations
from ragf.generation import MESSAGE_ABSTENTION, numeros_cites
from ragf.jsonl import lire_jsonl
from ragf.juge import SCORE_VERDICT, lire_verdict
from ragf.run_eval import maj_ablation

ORDRE = ["piege_abstention", "piege_reponse",
         "reponse_avec_preuves", "faux_refus", "abstention_justifiee", "reponse_sans_preuves"]
BONNE_DECISION = {"piege_abstention", "reponse_avec_preuves", "abstention_justifiee"}


def taux(n, total):
    return f"{n}/{total} ({n / total:.0%})" if total else "-"


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--configuration", default="baseline")
    parser.add_argument("--lot", choices=["dev", "test"], default="dev")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    args = parser.parse_args()

    questions = {q["id"]: q for q in lire_jsonl(args.questions)}
    reponses = lire_jsonl(Path("eval/reponses") / f"{args.configuration}_{args.lot}.jsonl")

    categories = {}
    for r in reponses:
        categories[r["id"]] = classer_reponse(questions[r["id"]], r["passages"], r["reponse"], MESSAGE_ABSTENTION)
    compte = Counter(categories.values())

    print(f"{len(reponses)} réponses ({args.configuration}, lot {args.lot})\n")
    for cat in ORDRE:
        ids = sorted(i for i, c in categories.items() if c == cat)
        print(f"{cat:<22}{compte[cat]:>3}   {' '.join(ids)}")

    n_pieges = compte["piege_abstention"] + compte["piege_reponse"]
    n_completes = compte["reponse_avec_preuves"] + compte["faux_refus"]
    n_incompletes = compte["abstention_justifiee"] + compte["reponse_sans_preuves"]
    print(f"\nPièges : abstention {taux(compte['piege_abstention'], n_pieges)}")
    print(f"Preuves présentes dans les passages : faux refus {taux(compte['faux_refus'], n_completes)}")
    print(f"Preuves absentes ou incomplètes : réponse quand même {taux(compte['reponse_sans_preuves'], n_incompletes)}")
    bonnes = sum(compte[c] for c in BONNE_DECISION)
    print(f"Bonne décision répondre / s'abstenir : {taux(bonnes, len(reponses))}"
          " (avant classement manuel des piege_reponse)")

    # --- Exactitude numérique (questions qui ont des valeurs non dérivées) ---
    exact = {r["id"]: exactitude(questions[r["id"]], r["reponse"]) for r in reponses}
    notees = [i for i, e in exact.items() if e is not None]
    repondues = [i for i in notees if categories[i] not in ("abstention_justifiee", "faux_refus")]
    bout_en_bout = moyenne([exact[i] for i in notees])
    print(f"\nExactitude numérique ({len(notees)} questions chiffrées ou de comparaison)")
    print(f"  de bout en bout (abstention = 0)       : {bout_en_bout:.3f}")
    print(f"  sur les {len(repondues)} réponses données          : {moyenne([exact[i] for i in repondues]):.3f}")
    for cat in ("reponse_avec_preuves", "reponse_sans_preuves"):
        ids = [i for i in repondues if categories[i] == cat]
        if ids:
            print(f"  {cat:<22} ({len(ids):>2}) : {moyenne([exact[i] for i in ids]):.3f}   "
                  + " ".join(f"{i}={exact[i]:.1f}" for i in sorted(ids)))

    # --- Précision des citations (réponses données à une question qui a des preuves) ---
    print("\nPrécision des citations (passages cités qui couvrent une preuve)")
    precisions, sans_citation, inventees = {}, [], 0
    for r in reponses:
        q = questions[r["id"]]
        if categories[r["id"]] in ("abstention_justifiee", "faux_refus") or not q["preuves"]:
            continue                                     # abstention ou piège : rien à mesurer
        numeros = numeros_cites(r["reponse"])
        inventees += sum(1 for n in numeros if not 1 <= n <= len(r["passages"]))
        if not numeros:
            sans_citation.append(r["id"])
            continue
        precisions[r["id"]] = precision_citations(q, r["passages"], numeros)
    precision_moyenne = moyenne(list(precisions.values()))
    print(f"  moyenne sur {len(precisions)} réponses citées          : {precision_moyenne:.3f}")
    for cat in ("reponse_avec_preuves", "reponse_sans_preuves"):
        ids = sorted(i for i in precisions if categories[i] == cat)
        if ids:
            print(f"  {cat:<22} ({len(ids):>2}) : {moyenne([precisions[i] for i in ids]):.3f}   "
                  + " ".join(f"{i}={precisions[i]:.2f}" for i in ids))
    print(f"  réponses sans aucune citation : {len(sans_citation)} {' '.join(sans_citation)}")
    print(f"  citations vers un passage inexistant : {inventees}")

    # --- Fidélité (LLM-juge, voir ragf.juge) ---
    fidelite = None
    chemin_jugements = Path("eval/jugements") / f"{args.configuration}_{args.lot}.jsonl"
    if chemin_jugements.exists():
        verdicts = {j["id"]: lire_verdict(j["justification"]) for j in lire_jsonl(chemin_jugements)}
        scores = {i: SCORE_VERDICT[v] for i, v in verdicts.items() if v is not None}
        fidelite = moyenne(list(scores.values()))
        compte_v = Counter(verdicts.values())
        print(f"\nFidélité (juge, {len(verdicts)} réponses jugées) : {fidelite:.3f}   "
              f"fidele {compte_v['fidele']}, partiel {compte_v['partiel']}, infidele {compte_v['infidele']}, "
              f"illisible {compte_v[None]}")
        for cat in ("reponse_avec_preuves", "reponse_sans_preuves"):
            ids = sorted(i for i in scores if categories.get(i) == cat)
            if ids:
                print(f"  {cat:<22} ({len(ids):>2}) : {moyenne([scores[i] for i in ids]):.3f}   "
                      + " ".join(f"{i}={verdicts[i]}" for i in ids if verdicts[i] != "fidele"))
        print("  (juge validé : accord 8/10 avec l'humain, erreurs toutes dans le sens indulgent -> score = plafond)")
    else:
        print(f"\nFidélité : pas de jugements ({chemin_jugements} absent, lancer python -m ragf.juge)")

    latence = moyenne([r["latence_s"] for r in reponses])
    print(f"\nLatence moyenne (recherche + génération) : {latence:.1f} s")

    if args.lot == "dev":
        maj_ablation(Path("eval/ablation.csv"), args.configuration,
                     {"exactitude_num": round(bout_en_bout, 3),
                      "precision_citations": round(precision_moyenne, 3),
                      **({"fidelite": round(fidelite, 3)} if fidelite is not None else {}),
                      "abstention_correcte": round(bonnes / len(reponses), 3),
                      "latence_s": round(latence, 1)})
        print(f"eval/ablation.csv : ligne « {args.configuration} » mise à jour")

    a_lire = [r for r in reponses if categories[r["id"]] in ("piege_reponse", "reponse_sans_preuves")]
    if a_lire:
        print("\n--- Réponses à lire (piège non refusé, ou réponse sans les preuves dans les passages) ---")
        for r in a_lire:
            print(f"\n[{r['id']}] {categories[r['id']]} — {r['question']}\n{r['reponse'].strip()}")


if __name__ == "__main__":
    main()
