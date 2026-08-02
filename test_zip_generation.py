#!/usr/bin/env python3
"""Test PDF generation in the endpoint context."""

from app.document_reader import extract_text
from app.template_renderer import render_translated_fiche_pdf, render_translated_fiche_docx
from pathlib import Path
import zipfile

pdf_path = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'
raw_text = extract_text(pdf_path)

print("=" * 80)
print("Testing PDF and DOCX generation")
print("=" * 80)

try:
    print("\n1. Generating PDF...")
    pdf_bytes = render_translated_fiche_pdf(raw_text, pdf_path)
    print(f"   ✓ PDF generated: {len(pdf_bytes):,} bytes")
    if len(pdf_bytes) == 0:
        print("   ✗ ERROR: PDF is empty!")
    elif not pdf_bytes.startswith(b'%PDF'):
        print("   ✗ ERROR: PDF doesn't start with %PDF header!")
        print(f"   First 10 bytes: {pdf_bytes[:10]}")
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
        print("   ✗ ERROR: DOCX doesn't start with PK header (ZIP)!")
except Exception as e:
    print(f"   ✗ ERROR: {e}")
    import traceback
    traceback.print_exc()

try:
    print("\n3. Creating ZIP like the endpoint does...")
    import io
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("test_EN_official.pdf", pdf_bytes)
        zf.writestr("test_EN_official.docx", docx_bytes)
    
    zip_bytes = zip_buf.getvalue()
    print(f"   ✓ ZIP created: {len(zip_bytes):,} bytes")
    
    # List what's in the ZIP
    print("\n4. Checking ZIP contents...")
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        files = zf.namelist()
        print(f"   Files in ZIP: {files}")
        for fname in files:
            fsize = zf.getinfo(fname).file_size
            print(f"     - {fname}: {fsize:,} bytes")
    
    # Save ZIP for inspection
    zip_path = Path("test_output.zip")
    zip_path.write_bytes(zip_bytes)
    print(f"\n   ✓ ZIP saved to: {zip_path}")
    
except Exception as e:
    print(f"   ✗ ERROR: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 80)
