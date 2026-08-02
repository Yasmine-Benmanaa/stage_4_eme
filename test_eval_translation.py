from app.document_reader import extract_text
from app.fiche_extractor import extract_fiche_data
from app.template_renderer import translate_fiche_data

src = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'
raw = extract_text(src)
data = extract_fiche_data(raw)

print("=== ORIGINAL EVALUATION ===")
for i, ev in enumerate(data.get('evaluation', [])):
    comp = ev.get('competence', '')[:50]
    flags = [k for k,v in ev.items() if k != 'competence' and v]
    print(f"{i}: '{comp}' → {flags}")

translated = translate_fiche_data(data)

print("\n=== TRANSLATED EVALUATION ===")
for i, ev in enumerate(translated.get('evaluation', [])):
    comp = ev.get('competence', '')[:50]
    flags = [k for k,v in ev.items() if k != 'competence' and v]
    print(f"{i}: '{comp}' → {flags}")

print("\n=== COMPARISON ===")
print(f"Original rows: {len(data.get('evaluation', []))}")
print(f"Translated rows: {len(translated.get('evaluation', []))}")
for i in range(len(data.get('evaluation', []))):
    orig_flags = sorted([k for k,v in data['evaluation'][i].items() if k != 'competence' and v])
    trans_flags = sorted([k for k,v in translated['evaluation'][i].items() if k != 'competence' and v])
    match = "✓" if orig_flags == trans_flags else "✗"
    print(f"Row {i}: {match} {orig_flags} == {trans_flags}")
