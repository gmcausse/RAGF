"""Convertit les DEU (PDF) en DoclingDocument (JSON).

Structure attendue : data/raw/<entreprise>/<annee>/deu.pdf
Sortie            : data/interim/docling/<entreprise>_<annee>.json

Exemples (depuis la racine du dépôt, venv activé) :
    python scripts/convert_deu.py                          # tous les DEU trouvés
    python scripts/convert_deu.py --entreprises lvmh --annees 2024 2025
    python scripts/convert_deu.py --force                  # reconvertit même si le JSON existe
"""
import argparse
import logging
import time
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
from docling.document_converter import DocumentConverter, PdfFormatOption

log = logging.getLogger("convert_deu")


def lister_deu(raw: Path, entreprises: list[str] | None, annees: list[int] | None):
    """Renvoie les (entreprise, annee, chemin_pdf) présents dans raw/, filtrés si demandé."""
    trouves = []
    for pdf in sorted(raw.glob("*/*/deu.pdf")):
        entreprise, annee = pdf.parent.parent.name, int(pdf.parent.name)
        if entreprises and entreprise not in entreprises:
            continue
        if annees and annee not in annees:
            continue
        trouves.append((entreprise, annee, pdf))
    return trouves


def creer_convertisseur() -> DocumentConverter:
    """Mêmes options que le test validé le 15/10 : pas d'OCR, TableFormer précis."""
    opts = PdfPipelineOptions()
    opts.do_ocr = False                      # PDF natifs : la couche texte suffit
    opts.do_table_structure = True
    opts.table_structure_options.mode = TableFormerMode.ACCURATE
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )


def convertir(converter: DocumentConverter, pdf: Path, sortie: Path) -> None:
    t0 = time.time()
    doc = converter.convert(pdf).document
    # On écrit d'abord dans un fichier temporaire puis on renomme :
    # un plantage en cours d'écriture ne laisse jamais un JSON à moitié écrit.
    tmp = sortie.with_suffix(".tmp.json")
    doc.save_as_json(tmp)
    tmp.replace(sortie)
    log.info("%s : %d pages en %.0f s", sortie.name, len(doc.pages), time.time() - t0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("data/interim/docling"))
    parser.add_argument("--entreprises", nargs="+", help="ex. engie lvmh (défaut : toutes)")
    parser.add_argument("--annees", nargs="+", type=int, help="ex. 2024 2025 (défaut : toutes)")
    parser.add_argument("--force", action="store_true", help="écrase les JSON existants")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args.out.mkdir(parents=True, exist_ok=True)

    a_faire = []
    for entreprise, annee, pdf in lister_deu(args.raw, args.entreprises, args.annees):
        sortie = args.out / f"{entreprise}_{annee}.json"
        if sortie.exists() and not args.force:
            log.info("%s existe déjà, ignoré (--force pour reconvertir)", sortie.name)
            continue
        a_faire.append((pdf, sortie))

    if not a_faire:
        log.info("Rien à convertir.")
        return

    log.info("%d DEU à convertir", len(a_faire))
    converter = creer_convertisseur()          # chargé une seule fois : les modèles sont lourds
    echecs = []
    for pdf, sortie in a_faire:
        try:
            convertir(converter, pdf, sortie)
        except Exception:                      # un PDF qui plante ne doit pas arrêter les autres
            log.exception("Échec sur %s", pdf)
            echecs.append(pdf)

    log.info("Terminé : %d réussis, %d échecs", len(a_faire) - len(echecs), len(echecs))
    if echecs:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
