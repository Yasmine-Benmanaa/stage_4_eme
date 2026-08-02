import fitz

files = [
    r'data/base_de_donne/Fiche module DBA 2024-2025.pdf',
    r'data/droit/Fiche Module Droit de la propriété intellectuelle MAJ  25-26 .pdf',
    r'data/big_data/Fiche module Advanced bigdata.pdf'
]

with open('coordinates_analysis.txt', 'w', encoding='utf-8') as out:
    for src in files:
        out.write(f"\n=========================================\nFILE: {src}\n=========================================\n")
        doc = fitz.open(src)
        for page_num, page in enumerate(doc):
            text = page.get_text()
            if any(w in text.lower() for w in ['evaluation', 'assessment']):
                out.write(f"--- PAGE {page_num + 1} HAS EVALUATION ---\n")
                
                # Get blocks
                blocks = page.get_text("blocks")
                # Sort blocks by y0, then x0
                blocks.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
                out.write("Blocks sorted by Y, X:\n")
                for b in blocks:
                    # b: (x0, y0, x1, y1, "text", block_no, block_type)
                    text_clean = b[4].replace('\n', ' | ').strip()
                    out.write(f"  Rect: ({b[0]:.1f}, {b[1]:.1f}, {b[2]:.1f}, {b[3]:.1f}) -> {repr(text_clean)}\n")
                    
                # Also get words
                words = page.get_text("words")
                # words: list of (x0, y0, x1, y1, "word", block_no, line_no, word_no)
                out.write("\nWords on this page:\n")
                # Let's group words that are close in Y
                words.sort(key=lambda w: (round(w[1], 1), round(w[0], 1)))
                for w in words[:150]:
                    out.write(f"  Word: ({w[0]:.1f}, {w[1]:.1f}, {w[2]:.1f}, {w[3]:.1f}) -> {repr(w[4])}\n")
                    
        doc.close()
