
from pdfplumber import open as pdf_open

pdf_path = r"data/fiche_module_big_data_en (10).pdf"

with pdf_open(pdf_path) as pdf:
    all_text = ""
    for page in pdf.pages:
        all_text += page.extract_text() + "\n"
    print("=== PDF TEXT ===")
    print(repr(all_text))
    print("\n=== END PDF TEXT ===")
