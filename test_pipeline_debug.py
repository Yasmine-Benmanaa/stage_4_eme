#!/usr/bin/env python3
"""Test the full pipeline to see what gets rendered in the evaluation table."""

from app.document_reader import extract_text
from app.fiche_extractor import extract_fiche_data
from app.template_renderer import translate_fiche_data
from pathlib import Path
import json

pdf_path = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'
raw_text = extract_text(pdf_path)

print("=" * 80)
print("STEP 1: Extract structured data")
print("=" * 80)
data = extract_fiche_data(raw_text, pdf_path)

print(f"Evaluation rows: {len(data.get('evaluation', []))}")
for i, ev in enumerate(data.get('evaluation', [])):
    print(f"  {i+1}. {ev.get('competence', '[NO TEXT]')[:70]}")

print(f"\nReferences: {len(data.get('references', []))}")
for i, ref in enumerate(data.get('references', [])):
    print(f"  {i+1}. {ref[:70]}")

print("\n" + "=" * 80)
print("STEP 2: Translate the data")
print("=" * 80)
translated = translate_fiche_data(data)

print(f"Evaluation rows after translation: {len(translated.get('evaluation', []))}")
for i, ev in enumerate(translated.get('evaluation', [])):
    print(f"  {i+1}. {ev.get('competence', '[NO TEXT]')[:70]}")

print(f"\nReferences after translation: {len(translated.get('references', []))}")
for i, ref in enumerate(translated.get('references', [])):
    print(f"  {i+1}. {ref[:70]}")

# Check if evaluation got corrupted
expected_eval_count = len(data.get('evaluation', []))
actual_eval_count = len(translated.get('evaluation', []))
if expected_eval_count != actual_eval_count:
    print(f"\n⚠️  ISSUE DETECTED: evaluation rows changed from {expected_eval_count} to {actual_eval_count}")
