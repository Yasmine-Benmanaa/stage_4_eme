#!/usr/bin/env python3
"""Diagnose extraction issues with evaluation vs references."""

from app.document_reader import extract_text
from app.fiche_extractor import extract_fiche_data
import json

pdf_path = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'
raw_text = extract_text(pdf_path)
data = extract_fiche_data(raw_text, pdf_path)

print('=' * 80)
print('EVALUATION ROWS:')
print('=' * 80)
for i, ev in enumerate(data.get('evaluation', [])):
    comp = ev.get("competence", "[NO COMPETENCE]")
    print(f'{i+1}. {comp[:100]}')
    print(f'   Flags: oral={ev.get("oral")}, written={ev.get("written")}, homework={ev.get("homework")}')
    print(f'          presentation={ev.get("presentation")}, tp={ev.get("tp")}, project={ev.get("project")}')

print(f'\nTotal: {len(data.get("evaluation", []))} evaluation rows')

print('\n' + '=' * 80)
print('REFERENCES:')
print('=' * 80)
for i, ref in enumerate(data.get('references', [])):
    print(f'{i+1}. {ref[:100]}')

print(f'\nTotal: {len(data.get("references", []))} references')

# Check if any evaluation rows look like references
print('\n' + '=' * 80)
print('CHECK: Do any evaluation rows contain reference-like text?')
print('=' * 80)
ref_keywords = ['isbn', 'edition', 'editions', 'author', 'auteur', 'press', 'presses', 'university', 'université']
for i, ev in enumerate(data.get('evaluation', [])):
    comp = ev.get("competence", "").lower()
    for kw in ref_keywords:
        if kw in comp:
            print(f'⚠️  Row {i+1} contains "{kw}": {ev.get("competence", "")}')
