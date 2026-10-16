import time
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
from docling.document_converter import DocumentConverter, PdfFormatOption

PDF = Path("data/raw/engie/2024/deu.pdf")
OUT = Path("data/interim/docling_test")
OUT.mkdir(parents=True, exist_ok=True)

opts = PdfPipelineOptions()
opts.do_ocr = False
opts.do_table_structure = True
opts.table_structure_options.mode = TableFormerMode.ACCURATE

converter = DocumentConverter(
    format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
)

t0 = time.time()
result = converter.convert(PDF)
print(f"{time.time() - t0:.1f} s pour 21 pages")

doc = result.document
doc.save_as_json(OUT / "engie_2024_test.json")
(OUT / "engie_2024_test.md").write_text(doc.export_to_markdown())