import sys
from app.document_reader import extract_text
from app.fiche_extractor import extract_fiche_data

files = [
    r'data/base_de_donne/Fiche module DBA 2024-2025.pdf',
    r'data/droit/Fiche Module Droit de la propriété intellectuelle MAJ  25-26 .pdf',
    r'data/big_data/Fiche module Advanced bigdata.pdf'
]

with open('extraction_analysis.txt', 'w', encoding='utf-8') as out:
    for src in files:
        out.write(f"\n=========================================\nFILE: {src}\n=========================================\n")
        raw = extract_text(src)
        
        # Let's save raw lines around evaluation
        lines = raw.split('\n')
        eval_idx = -1
        for idx, l in enumerate(lines):
            if any(w in l.lower() for w in ['evaluation', 'assessment']):
                eval_idx = idx
                break
                
        if eval_idx != -1:
            out.write("--- RAW LINES AROUND EVALUATION ---\n")
            for idx in range(max(0, eval_idx - 5), min(len(lines), eval_idx + 45)):
                out.write(f"{idx}: {repr(lines[idx])}\n")
                
        # And references section
        ref_idx = -1
        for idx, l in enumerate(lines):
            if any(w in l.lower() for w in ['reference', 'bibliograph']):
                ref_idx = idx
                break
        if ref_idx != -1:
            out.write("--- RAW LINES AROUND REFERENCES ---\n")
            for idx in range(max(0, ref_idx - 5), min(len(lines), ref_idx + 35)):
                out.write(f"{idx}: {repr(lines[idx])}\n")

        data = extract_fiche_data(raw, file_path=src)

        out.write("--- EXTRACTED EVALUATION ---\n")
        for i, ev in enumerate(data.get('evaluation', [])):
            comp = ev.get('competence', '')
            flags = [k for k,v in ev.items() if k != 'competence' and v]
            out.write(f"{i}: '{comp}' -> {flags}\n")

        out.write("--- EXTRACTED REFERENCES ---\n")
        for i, ref in enumerate(data.get('references', [])):
            out.write(f"{i}: '{ref}'\n")
