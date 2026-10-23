# RAGF — RAG d'analyse financière CAC 40

Assistant qui répond à des questions sur des entreprises du CAC 40 à partir de leurs
documents d'enregistrement universel (PDF) et de leurs données ESEF/XBRL, avec citations
des sources et évaluation chiffrée. Projet en cours.

## Installation

```bash
python -m venv ~/venvs/ragf && source ~/venvs/ragf/bin/activate
pip install -e ".[dev]"
```

## Construire la base des faits XBRL

```python
from pathlib import Path
from ragf.load_duckdb import construire_base

construire_base(Path("data/raw"), "data/processed/ragf.duckdb")
```

## Tests

```bash
python -m pytest
```
