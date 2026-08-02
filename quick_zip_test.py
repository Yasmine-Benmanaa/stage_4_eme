#!/usr/bin/env python3
"""Quick test of ZIP generation without translation."""

from app.document_reader import extract_text
from app.fiche_extractor import extract_fiche_data
from app.template_renderer import data_to_pdf, render_translated_fiche_docx
from pathlib import Path
import zipfile
import io

pdf_path = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'
raw_text = extract_text(pdf_path)
data = extract_fiche_data(raw_text, pdf_path)

print("=" * 80)
print("Testing ZIP generation (no translation)")
print("=" * 80)

try:
    print("\n1. Generating PDF with data_to_pdf()...")
    pdf_bytes = data_to_pdf(data)
    print(f"   ✓ PDF generated: {len(pdf_bytes):,} bytes")
    if len(pdf_bytes) == 0:
        print("   ✗ ERROR: PDF is empty!")
    elif not pdf_bytes.startswith(b'%PDF'):
        print("   ✗ ERROR: PDF doesn't start with %PDF header!")
        print(f"   First 20 bytes: {pdf_bytes[:20]}")
    else:
        print("   ✓ PDF header is valid")
except Exception as e:
    print(f"   ✗ ERROR: {e}")
    import traceback
    traceback.print_exc()

try:
    print("\n2. Generating DOCX...")
    docx_bytes = render_translated_fiche_docx(raw_text, pdf_path)
    print(f"   ✓ DOCX generated: {len(docx_bytes):,} bytes")
    if len(docx_bytes) == 0:
        print("   ✗ ERROR: DOCX is empty!")
    elif not docx_bytes.startswith(b'PK'):
        print("   ✗ ERROR: DOCX doesn't start with PK header!")
except Exception as e:
    print(f"   ✗ ERROR: {e}")
    import traceback
    traceback.print_exc()

try:
    print("\n3. Creating ZIP...")
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("test_EN_official.pdf", pdf_bytes)
        zf.writestr("test_EN_official.docx", docx_bytes)
    
    zip_bytes = zip_buf.getvalue()
    print(f"   ✓ ZIP created: {len(zip_bytes):,} bytes")
    
    print("\n4. ZIP contents:")
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        for fname in zf.namelist():
            fsize = zf.getinfo(fname).file_size
            print(f"   - {fname}: {fsize:,} bytes")
    
    zip_path = Path("test_zip_no_translate.zip")
    zip_path.write_bytes(zip_bytes)
    print(f"\n   ✓ Saved to: {zip_path}")
    
except Exception as e:
    print(f"   ✗ ERROR: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 80)
