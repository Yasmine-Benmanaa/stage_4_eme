#!/usr/bin/env python3
"""Generate PDF without translation to test rendering."""

from app.document_reader import extract_text
from app.fiche_extractor import extract_fiche_data
from app.template_renderer import data_to_pdf
from pathlib import Path

pdf_path = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'
raw_text = extract_text(pdf_path)
data = extract_fiche_data(raw_text, pdf_path)

print(f"Extracted evaluation rows: {len(data.get('evaluation', []))}")
for i, ev in enumerate(data.get('evaluation', []), 1):
    print(f"  {i}. {ev.get('competence', 'N/A')[:70]}")

print(f"\nExtracted references: {len(data.get('references', []))}")
for i, ref in enumerate(data.get('references', []), 1):
    print(f"  {i}. {ref[:70]}")

print("\nGenerating PDF...")
try:
    pdf_bytes = data_to_pdf(data)
    print(f"✓ PDF generated successfully: {len(pdf_bytes):,} bytes")
    
    output_path = Path("test_output_no_translation.pdf")
    output_path.write_bytes(pdf_bytes)
    print(f"✓ Saved to: {output_path}")
except Exception as e:
    print(f"✗ Error generating PDF: {e}")
    import traceback
    traceback.print_exc()
