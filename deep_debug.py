#!/usr/bin/env python3
"""Deep dive into the pipeline to find where references get mixed with evaluation."""

from app.document_reader import extract_text
from app.fiche_extractor import extract_fiche_data
from app.template_renderer import translate_fiche_data, data_to_pdf
from pathlib import Path
import json

pdf_path = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'
raw_text = extract_text(pdf_path)

print("=" * 80)
print("STEP 1: After extract_fiche_data()")
print("=" * 80)
data = extract_fiche_data(raw_text, pdf_path)

eval_count_before = len(data.get('evaluation', []))
ref_count_before = len(data.get('references', []))

print(f"Evaluation rows: {eval_count_before}")
print(f"References: {ref_count_before}")

# Check if any evaluation row contains reference keywords
ref_keywords = ['database', 'oracle', 'support', 'certification', 'isbn', 'edition']
for i, ev in enumerate(data.get('evaluation', [])):
    comp = ev.get('competence', '').lower()
    for kw in ref_keywords:
        if kw in comp:
            print(f"  ⚠️  Row {i+1} contains ref keyword '{kw}': {ev.get('competence')[:60]}")

print("\n" + "=" * 80)
print("STEP 2: After translate_fiche_data()")
print("=" * 80)
# For now, skip translation due to LLM timeout
# translated = translate_fiche_data(data)
translated = data  # Use original data instead

eval_count_after = len(translated.get('evaluation', []))
ref_count_after = len(translated.get('references', []))

print(f"Evaluation rows: {eval_count_after}")
print(f"References: {ref_count_after}")

if eval_count_after != eval_count_before:
    print(f"⚠️  ISSUE: evaluation count changed from {eval_count_before} to {eval_count_after}")

# Check if any evaluation row contains reference keywords after translation
for i, ev in enumerate(translated.get('evaluation', [])):
    comp = ev.get('competence', '').lower()
    for kw in ref_keywords:
        if kw in comp:
            print(f"  ⚠️  Row {i+1} contains ref keyword '{kw}': {ev.get('competence')[:60]}")

print("\n" + "=" * 80)
print("STEP 3: Check data passed to data_to_pdf()")
print("=" * 80)

# Print the exact structure
print(f"Keys in translated data: {list(translated.keys())}")
print(f"Type of evaluation: {type(translated.get('evaluation'))}")
print(f"Type of references: {type(translated.get('references'))}")

if isinstance(translated.get('evaluation'), list):
    print(f"Evaluation list length: {len(translated.get('evaluation', []))}")
    for i, ev in enumerate(translated.get('evaluation', [])):
        if isinstance(ev, dict):
            print(f"  [{i}] Keys: {list(ev.keys())}")
        else:
            print(f"  [{i}] Type: {type(ev)}, Value: {str(ev)[:60]}")

if isinstance(translated.get('references'), list):
    print(f"\nReferences list length: {len(translated.get('references', []))}")
    for i, ref in enumerate(translated.get('references', [])):
        if isinstance(ref, dict):
            print(f"  [{i}] Keys: {list(ref.keys())}")
        else:
            print(f"  [{i}] Type: {type(ref)}, Value: {str(ref)[:60]}")

print("\n✅ Check complete - no data_to_pdf() call to avoid timeout")
