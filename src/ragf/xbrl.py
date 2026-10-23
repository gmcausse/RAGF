import json
from datetime import datetime, timedelta

import pandas as pd

# Clés de "dimensions" qui décrivent le contexte de base d'un fait ; toutes les autres sont des axes.
DIMS_DE_BASE = {"concept", "entity", "period", "unit", "language", "noteId"}


def exercice(periode):
    """Exercice comptable d'une période XBRL.

    La date de fin est exclusive (minuit le 1er janvier = fin du 31 décembre),
    donc on recule d'un jour avant de prendre l'année.
    Marche pour les durées ("début/fin") comme pour les instants ("date").
    """
    if pd.isna(periode):
        return None
    fin = periode.split("/")[-1]
    date_fin = datetime.fromisoformat(fin)
    return (date_fin - timedelta(days=1)).year


def type_periode(periode):
    """Type d'une période XBRL : "duree" ("début/fin") ou "instant" (une seule date).

    Une durée correspond à un flux sur l'exercice (ex. chiffre d'affaires),
    un instant à une photo à une date (ex. total de l'actif au 31/12).
    Renvoie None si la période est absente (certains faits xbrl:note).
    """
    if pd.isna(periode):
        return None
    return "duree" if "/" in periode else "instant"


def aplatir(faits):
    """Transforme le dictionnaire "facts" d'un xBRL-JSON en DataFrame, un fait par ligne.

    Colonnes produites :
        concept   nom XBRL du concept (ex. "ifrs-full:Revenue")
        valeur    valeur brute telle que dans le JSON (texte)
        unite     devise ou unité (ex. "iso4217:EUR"), None pour les faits textuels
        periode   période brute ("début/fin" ou "date")
        decimals  précision (-6 = au million près), None pour les faits textuels
        axes      None pour un total ; sinon les axes et leurs membres en JSON trié
        montant   valeur convertie en nombre, NaN si ce n'en est pas un

    Les colonnes entreprise, annee_rapport, exercice et type_periode sont ajoutées ensuite.
    """
    lignes = []
    for fait in faits.values():
        dims = fait["dimensions"]
        axes = {k: v for k, v in dims.items() if k not in DIMS_DE_BASE}
        lignes.append({
            "concept": dims["concept"],
            "valeur": fait.get("value"),
            "unite": dims.get("unit"),
            "periode": dims.get("period"),
            "decimals": fait.get("decimals"),
            "axes": None if not axes else json.dumps(axes, sort_keys=True),
        })
    df = pd.DataFrame(lignes)
    df["montant"] = pd.to_numeric(df["valeur"], errors="coerce")
    return df


def charger(chemin, entreprise, annee_rapport):
    """Lit un fichier xBRL-JSON et renvoie ses faits sous forme de DataFrame.

    Appelle aplatir(), puis ajoute les colonnes entreprise, annee_rapport,
    exercice (calculé depuis la période de chaque fait, jamais depuis le nom
    du dossier) et type_periode ("duree" ou "instant").
    Seuls les faits numériques sont conservés : les blocs de texte
    (notes annexes, xbrl:note) sont écartés.
    """
    with open(chemin, encoding="utf-8") as f:
        df = aplatir(json.load(f)["facts"])

    df = df[df["montant"].notna()]
    df["entreprise"] = entreprise
    df["annee_rapport"] = annee_rapport
    df["exercice"] = df["periode"].apply(exercice).astype("Int64")
    df["type_periode"] = df["periode"].apply(type_periode)
    return df
