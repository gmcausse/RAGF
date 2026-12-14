# RAGF — RAG d'analyse financière sur le CAC 40

Assistant qui répond à des questions sur des entreprises du CAC 40 à partir de leurs documents
d'enregistrement universel (DEU, PDF de 300 à 500 pages) et de leurs données financières ESEF/XBRL.
Chaque affirmation de la réponse cite le passage qui la justifie, et l'assistant répond qu'il ne sait pas
quand les documents ne contiennent pas l'information. Chaque amélioration est mesurée sur un jeu d'évaluation.

Toutes les briques (chunking, indexation, recherche, prompt) sont codées à la main, sans LangChain ni LlamaIndex.

> **État du projet** : la baseline fonctionne de bout en bout sur 3 entreprises (TotalEnergies, Engie, LVMH),
> rapports 2023 à 2025 (9 DEU). Prochaine étape : le jeu d'évaluation et le premier score mesuré.

## Exemple

```bash
python -m ragf.ask "Quels sont les principaux facteurs de risque cités par LVMH ?"
```

```
Les principaux facteurs de risque identifiés par LVMH se regroupent en trois grandes catégories : ...
- Produits ou communication en inadéquation avec l'image des Maisons [1][4]
- Gestion des talents et perte de compétences stratégiques [1][4]
...
Sources citées :
  [1] lvmh, DEU 2023, p. 149-150 : « Gestion des risques financiers et opérationnels, contrôle interne… »
  [4] lvmh, DEU 2024, p. 25-28 : « … »
```

Sur une question dont la réponse n'est pas dans les documents :

```
❓ Quel est le chiffre d'affaires de Danone en 2024 ?
Je ne trouve pas cette information dans les documents fournis.
```

## Architecture

**Baseline actuelle**

```
question ─► bge-m3 ─► Qdrant (5 chunks les plus proches) ─► prompt numéroté ─► LLM ─► réponse + sources citées
```

| Brique | Choix | Pourquoi |
|---|---|---|
| Extraction des PDF | Docling | tableaux et titres de sections bien extraits |
| Données chiffrées | ESEF / XBRL → DuckDB | chiffres officiels balisés, vérité terrain pour l'évaluation |
| Chunking | taille fixe : 350 mots, recouvrement 35 | point de départ simple, à comparer au chunking structuré |
| Embeddings | bge-m3 (local) | multilingue, gratuit, tourne sur Mac |
| Base vectorielle | Qdrant (mode local) | métadonnées et filtres par entreprise et année |
| LLM | `openai/gpt-oss-120b` via Groq (offre gratuite), température 0 | gratuit ; appel au format OpenAI, donc fournisseur interchangeable |

**Architecture cible** : un routeur envoie les questions chiffrées vers DuckDB (text-to-SQL contrôlé) et les questions
textuelles vers une recherche hybride (BM25 + vecteurs, filtres par entreprise et année, reranker).

## Installation

Python 3.11, sur Mac (le calcul des embeddings utilise le GPU Apple via `mps`).

```bash
python -m venv ~/venvs/ragf && source ~/venvs/ragf/bin/activate
pip install -e ".[dev]"
```

**Clé d'API du LLM** (gratuite, sur [console.groq.com](https://console.groq.com)). Elle est rangée hors du dépôt :

```bash
mkdir -p ~/.config/ragf
echo "GROQ_API_KEY=ta_cle" > ~/.config/ragf/.env
chmod 600 ~/.config/ragf/.env
```

## Données

Les données ne sont pas versionnées. Structure attendue :

```
data/raw/<entreprise>/<annee>/deu.pdf      DEU, sur le site investisseurs de l'entreprise ou info-financiere.fr (AMF)
data/raw/<entreprise>/<annee>/esef.json    rapport ESEF au format xBRL-JSON (filings.xbrl.org, ou Arelle)
```

## Construire l'index puis interroger

Depuis la racine du dépôt, venv activé, dans l'ordre :

| Étape | Commande | Durée (MacBook Air) | Produit |
|---|---|---|---|
| 1. Conversion des PDF (une seule fois) | `python scripts/convert_deu.py` | ~1 h | `data/interim/docling/` |
| 2. Ingestion | `python -m ragf.ingest` | ~20 s | base DuckDB des faits XBRL, blocs de texte, chunks |
| 3. Embeddings | `python -m ragf.embeddings` | ~55 min | vecteurs bge-m3 des 11 144 chunks |
| 4. Indexation | `python -m ragf.index` | ~10 s | collection Qdrant locale |
| 5. Question | `python -m ragf.ask "…"` | ~15 s (dont 10 s de chargement du modèle) | réponse + sources |

Options utiles : `--configuration nom` (réglages de recherche, dont k, lus dans `configurations.toml`), `--tous` (afficher aussi les passages non cités).
Chaque commande accepte `--help`.

## Évaluation

Les configurations testées et leurs scores sont suivis dans [`eval/ablation.csv`](eval/ablation.csv) : une ligne par
configuration, une seule chose qui change d'une ligne à l'autre. Métriques prévues : Recall@5, MRR, exactitude
numérique (comparée aux faits XBRL), fidélité (LLM-juge validé à la main), précision des citations, taux d'abstention
correcte sur des questions pièges, latence.

| Configuration | Recall@5 | Exactitude num. | Fidélité | Latence |
|---|---|---|---|---|
| Baseline (chunking fixe, vecteurs) | *à mesurer* | | | |

## Structure du dépôt

```
src/ragf/
  xbrl.py, load_duckdb.py   faits XBRL → base DuckDB
  blocs.py                  DoclingDocument → blocs de texte avec métadonnées (section, page)
  chunks.py, jsonl.py       chunking et lecture/écriture JSONL
  ingest.py                 commande d'ingestion
  embeddings.py, index.py   vecteurs bge-m3 et indexation Qdrant
  recherche.py              recherche top-k
  generation.py             prompt (citations, abstention) et appel au LLM
  ask.py                    commande question → réponse
scripts/convert_deu.py      conversion des PDF avec Docling
tests/                      tests unitaires (python -m pytest)
notebooks/                  explorations, une par étape
eval/ablation.csv           tableau d'ablation
NOTES.md                    journal de bord : choix, problèmes rencontrés, résultats
```

## Tests

```bash
python -m pytest
```

## Limites connues (baseline)

- La recherche trouve souvent le bon document mais pas le bon passage, en particulier pour les chiffres présentés
  dans des tableaux. Exemple : le chiffre d'affaires de TotalEnergies figure sous « Produits des ventes ».
- Pas de filtre par année : des passages de rapports différents peuvent être mélangés.
- Offre gratuite de Groq : environ une question par minute et 35 par jour.

Le détail des choix et des résultats est dans [`NOTES.md`](NOTES.md).
