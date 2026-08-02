#!/usr/bin/env python3
"""Simulate the exact endpoint behavior with full error handling."""

from app.document_reader import extract_text
from app.template_renderer import render_translated_fiche_pdf, render_translated_fiche_docx
from pathlib import Path
import zipfile
import io

pdf_path = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'

print("=" * 80)
print("ENDPOINT SIMULATION TEST")
print("=" * 80)

# Read file
print(f"\n1. Reading file: {pdf_path}")
raw_bytes = Path(pdf_path).read_bytes()
print(f"   ✓ File read: {len(raw_bytes):,} bytes")

# Extract text
print(f"\n2. Extracting text...")
raw_text = extract_text(pdf_path)
print(f"   ✓ Text extracted: {len(raw_text):,} chars")

# Generate PDF with error handling
print(f"\n3. Generating PDF...")
try:
    pdf_bytes = render_translated_fiche_pdf(raw_text, pdf_path)
    print(f"   ✓ PDF generated: {len(pdf_bytes):,} bytes")
    if not pdf_bytes.startswith(b'%PDF'):
        print(f"   ✗ ERROR: Invalid PDF header! First bytes: {pdf_bytes[:20]}")
except Exception as e:
    print(f"   ✗ ERROR: {e}")
    import traceback
    traceback.print_exc()
    pdf_bytes = b''

# Generate DOCX with error handling  
print(f"\n4. Generating DOCX...")
try:
    docx_bytes = render_translated_fiche_docx(raw_text, pdf_path)
    print(f"   ✓ DOCX generated: {len(docx_bytes):,} bytes")
    if not docx_bytes.startswith(b'PK'):
        print(f"   ✗ ERROR: Invalid DOCX header! First bytes: {docx_bytes[:20]}")
except Exception as e:
    print(f"   ✗ ERROR: {e}")
    import traceback
    traceback.print_exc()
    docx_bytes = b''

# Verify both files exist
if not pdf_bytes or not docx_bytes:
    print(f"\n✗ ABORT: PDF or DOCX is empty!")
    print(f"   PDF: {len(pdf_bytes)} bytes")
    print(f"   DOCX: {len(docx_bytes)} bytes")
else:
    # Create ZIP
    print(f"\n5. Creating ZIP...")
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("test_EN_official.pdf", pdf_bytes)
        zf.writestr("test_EN_official.docx", docx_bytes)
    
    zip_bytes = zip_buf.getvalue()
    print(f"   ✓ ZIP created: {len(zip_bytes):,} bytes")
    
    # Verify ZIP
    print(f"\n6. Verifying ZIP contents...")
    with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zf:
        files = zf.namelist()
        print(f"   ✓ ZIP contains {len(files)} files:")
        for fname in files:
            fsize = zf.getinfo(fname).file_size
            print(f"     - {fname}: {fsize:,} bytes")
    
    # Save for inspection
    zip_path = Path("endpoint_simulation.zip")
    zip_path.write_bytes(zip_bytes)
    print(f"\n   ✓ ZIP saved: {zip_path}")
    
    print("\n" + "=" * 80)
    print("✅ SUCCESS: Both PDF and DOCX in ZIP")
    print("=" * 80)
