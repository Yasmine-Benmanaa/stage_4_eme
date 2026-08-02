#!/usr/bin/env python3
"""Check what's in the generated ZIP."""

import zipfile
from pathlib import Path

zip_path = Path("test_zip_no_translate.zip")
if not zip_path.exists():
    print("ZIP file not found")
else:
    print(f"ZIP file size: {zip_path.stat().st_size:,} bytes")
    print("\nContents:")
    with zipfile.ZipFile(zip_path, 'r') as zf:
        for fname in zf.namelist():
            fsize = zf.getinfo(fname).file_size
            print(f"  - {fname}: {fsize:,} bytes")
