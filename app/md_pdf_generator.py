
"""
Générateur de PDF à partir de contenu Markdown traduit.

Convertit un document Markdown (titres, tableaux, listes, paragraphes,
blocs de code, séparateurs) en PDF conforme avec reportlab.

Conçu spécifiquement pour les fiches modules traduites (FR→EN) et
préserve les mises en forme Markdown courantes :
  #, ##, ### titres
  | col1 | col2 | tableaux
  - puce / 1. numérotation
  **gras** / *italique*
  ``` blocs de code ```
  --- séparateurs
"""

import io
import re
from pathlib import Path
from typing import List, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable,
    Preformatted, Image,
)

LOGO_CANDIDATES = [
    Path(__file__).parent.parent / "frontend" / "esprit logo.png",
    Path(__file__).parent.parent / "frontend" / "src" / "assets" / "esprit-logo.png",
]

ESPRIT_RED = colors.HexColor("#C20000")


# ═══════════════════════════════════════════════════════════════════════════════
# PARSER MARKDOWN LÉGER
# ═══════════════════════════════════════════════════════════════════════════════

def _inline(text: str) -> str:
    """
    Convertit la mise en forme Markdown inline en HTML reportlab :
    **gras** → <b>gras</b>
    *italique* → <i>italique</i>
    `code` → <font face="Courier">code</font>
    Échappe les & < > pour le HTML de reportlab.
    """
    if not text:
        return ""

    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    text = re.sub(
        r"\*\*(.+?)\*\*",
        lambda m: f"<b>{_unescape_inline(m.group(1))}</b>",
        text,
    )
    text = re.sub(
        r"(?<!\*)\*(?!\s)([^*\n]+?)(?<!\s)\*(?!\*)",
        lambda m: f"<i>{_unescape_inline(m.group(1))}</i>",
        text,
    )
    text = re.sub(
        r"`([^`]+)`",
        lambda m: f'<font face="Courier">{_unescape_inline(m.group(1))}</font>',
        text,
    )
    return text


def _unescape_inline(s: str) -> str:
    """Inverse pour les captures qui ont déjà été échappées."""
    return s


def _parse_markdown(lines: List[str]) -> List[Tuple[str, dict]]:
    """
    Parse un document Markdown (liste de lignes) en une liste de jetons
    (type, metadata).

    Types retournés :
      ('h1'..'h4', {'text': str})
      ('para', {'text': str})
      ('bullet', {'level': int, 'text': str})
      ('numbered', {'level': int, 'text': str, 'num': int})
      ('table', {'headers': list, 'rows': list[list]})
      ('sep', {})
      ('code', {'text': str})
      ('spacer', {'size': float})   — ligne vide
    """
    tokens: List[Tuple[str, dict]] = []

    i = 0
    numbered_counter = {}

    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()

        # Ligne vide
        if not line.strip():
            if tokens and tokens[-1][0] != "spacer":
                tokens.append(("spacer", {"size": 2.5}))
            i += 1
            continue

        # Séparateur ---
        if re.match(r"^\s*---+\s*$", line):
            tokens.append(("sep", {}))
            i += 1
            continue

        # Bloc de code ```
        m = re.match(r"^\s*```", line)
        if m:
            buf: List[str] = []
            i += 1
            while i < len(lines) and not re.match(r"^\s*```", lines[i]):
                buf.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            tokens.append(("code", {"text": "\n".join(buf)}))
            continue

        # Titres #..####
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            tokens.append((f"h{level}", {"text": m.group(2).strip()}))
            i += 1
            continue

        # Tableau : ligne avec | et au moins 2 pipes
        if "|" in line and line.strip().startswith("|") and line.strip().endswith("|"):
            header_cells = _split_table_row(line)
            i += 1
            # Séparateur |---|---| ?
            if i < len(lines) and re.match(r"^\s*\|[\s\-:\|]+\|\s*$", lines[i]):
                i += 1
            rows: List[List[str]] = []
            while i < len(lines):
                nl = lines[i]
                if "|" in nl and nl.strip().startswith("|") and nl.strip().endswith("|"):
                    if not re.match(r"^\s*\|[\s\-:\|]+\|\s*$", nl):
                        rows.append(_split_table_row(nl))
                    i += 1
                else:
                    break
            tokens.append(("table", {"headers": header_cells, "rows": rows}))
            continue

        # Liste à puces - ou * ou •
        m = re.match(r"^(\s*)[-*•]\s+(.*)$", line)
        if m:
            level = max(0, len(m.group(1)) // 2)
            bullets = [("bullet", {"level": level, "text": m.group(2).strip()})]
            i += 1
            while i < len(lines):
                nl = lines[i].rstrip()
                m2 = re.match(r"^(\s*)[-*•]\s+(.*)$", nl)
                if m2:
                    lvl = max(0, len(m2.group(1)) // 2)
                    bullets.append(("bullet", {"level": lvl, "text": m2.group(2).strip()}))
                    i += 1
                elif not nl.strip():
                    break
                else:
                    break
            tokens.extend(bullets)
            continue

        # Liste numérotée 1. / 2) / 1)
        m = re.match(r"^(\s*)(\d+)[\.\)]\s+(.*)$", line)
        if m:
            level = max(0, len(m.group(1)) // 2)
            items = []
            start = int(m.group(2))
            items.append(("numbered", {"level": level, "num": start, "text": m.group(3).strip()}))
            numbered_counter[level] = start + 1
            i += 1
            while i < len(lines):
                nl = lines[i].rstrip()
                m2 = re.match(r"^(\s*)(\d+)[\.\)]\s+(.*)$", nl)
                if m2:
                    lvl = max(0, len(m2.group(1)) // 2)
                    num = int(m2.group(2))
                    items.append(("numbered", {"level": lvl, "num": num, "text": m2.group(3).strip()}))
                    numbered_counter[lvl] = num + 1
                    i += 1
                elif not nl.strip():
                    break
                else:
                    break
            tokens.extend(items)
            continue

        # Paragraphe (regroupe plusieurs lignes continues)
        buf_lines = [line]
        i += 1
        while i < len(lines) and lines[i].strip():
            nl = lines[i].rstrip()
            if (
                re.match(r"^(#{1,4})\s+", nl)
                or re.match(r"^\s*[-*•]\s+", nl)
                or re.match(r"^\s*\d+[\.\)]\s+", nl)
                or (nl.strip().startswith("|") and nl.strip().endswith("|"))
                or re.match(r"^\s*```", nl)
                or re.match(r"^\s*---+\s*$", nl)
            ):
                break
            buf_lines.append(nl)
            i += 1
        tokens.append(("para", {"text": " ".join(b.strip() for b in buf_lines)}))

    return tokens


def _split_table_row(line: str) -> List[str]:
    """Découpe une ligne de tableau Markdown en cellules."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _calculate_col_widths(headers: List[str], rows: List[List[str]], total_width: float = 170 * mm) -> List[float]:
    """
    Calcule des largeurs de colonnes adaptées au design ESPRIT et au contenu des cellules.
    """
    n = len(headers)
    if n == 0:
        return []

    hdr0 = headers[0].lower().strip()

    # 1. Tableau Acquis d'apprentissage / Learning Outcomes (3 colonnes)
    if n == 3 and ("code" in hdr0 or "aa" in hdr0):
        return [22 * mm, total_width - 44 * mm, 22 * mm]

    # 2. Tableau Évaluation / Assessment (7 colonnes)
    if n == 7 and ("compétence" in hdr0 or "competenc" in hdr0 or "competency" in hdr0):
        col0 = 68 * mm
        rest = (total_width - col0) / 6
        return [col0] + [rest] * 6

    # 3. Tableau en-tête Code / HE / HNE / ECTS / Responsable / Enseignants (6 colonnes)
    if n == 6 and hdr0 in ["code", "he"]:
        return [25 * mm, 15 * mm, 15 * mm, 15 * mm, 50 * mm, 50 * mm]

    # 4. Tableau en-tête Unité pédagogique / Teaching unit (4 à 6 colonnes)
    if n == 6 and ("unité" in hdr0 or "unit" in hdr0 or "pedagogical" in hdr0):
        return [35 * mm, 40 * mm, 35 * mm, 40 * mm, 10 * mm, 10 * mm]
    if n == 4 and ("unité" in hdr0 or "unit" in hdr0 or "pedagogical" in hdr0):
        return [35 * mm, 40 * mm, 35 * mm, 60 * mm]

    # 5. Calcul basé sur la longueur maximale du contenu
    col_max_lens = []
    for col_idx in range(n):
        hdr_len = len(headers[col_idx])
        cell_lens = [len(r[col_idx]) for r in rows if col_idx < len(r)]
        max_l = max([hdr_len] + cell_lens) if cell_lens else max(1, hdr_len)
        col_max_lens.append(max_l)

    sum_lens = sum(col_max_lens) or 1
    min_w = 12 * mm
    avail_width = total_width - (n * min_w)
    if avail_width <= 0:
        return [total_width / n] * n

    widths = []
    for col_len in col_max_lens:
        w = min_w + (col_len / sum_lens) * avail_width
        widths.append(w)

    return widths


def _is_key_value_table(headers: List[str], rows: List[List[str]]) -> bool:
    """
    Détermine si un tableau Markdown est un tableau de type Clé-Valeur (2 colonnes
    où la 1ère colonne contient des libellés comme Responsable Module, Situation d'apprentissage, etc.)
    """
    if len(headers) != 2:
        return False

    key_terms = {
        "responsable", "enseignants", "intervenants", "unité", "unite",
        "prérequis", "prerequis", "prerequisite", "niveaux", "options", "levels",
        "situation", "durée", "duree", "duration", "rendu", "deliverable",
        "pedagogical", "teaching",
    }

    hdr0 = headers[0].lower().strip()
    if any(term in hdr0 for term in key_terms):
        return True

    for r in rows:
        if r and len(r) >= 1:
            c0 = r[0].lower().strip()
            if any(term in c0 for term in key_terms):
                return True

    return False


def _is_fiche_header_table(headers: List[str]) -> bool:
    """
    Détecte si le tableau est un en-tête de fiche module ESPRIT :
      - Ligne 1 : Code | HE | HNE | ECTS | Responsable Module | Enseignants...
      - Ligne 2 : Unité pédagogique | Unité d'enseignement | Prérequis | Niveaux...
    Ces tableaux doivent être rendus avec les libellés en gras, pas avec en-tête rouge.
    """
    if len(headers) < 4:
        return False
    hdr0 = headers[0].lower().strip()
    # Tableau ligne 1 : Code, HE, HNE, ECTS...
    if hdr0 == "code" and len(headers) >= 4:
        # Vérifier que parmi les headers on a bien HE, HNE, ECTS
        labels = [h.lower().strip() for h in headers]
        if "he" in labels and "hne" in labels and "ects" in labels:
            return True
    # Tableau ligne 2 : Unité pédagogique / Teaching Unit...
    unit_terms = {"unité pédagogique", "unite pedagogique", "pedagogical unit",
                  "teaching unit", "unité d'enseignement", "unite d'enseignement"}
    if hdr0 in unit_terms:
        return True
    return False


def _make_red_bar(text: str, parent_style) -> Table:
    """Crée une bannière rouge pleine largeur avec texte blanc (titre de section)."""
    style = ParagraphStyle(
        '_red_bar',
        parent=parent_style,
        fontSize=12,
        fontName='Helvetica-Bold',
        textColor=colors.white,
        spaceAfter=0,
        spaceBefore=0,
        leading=16,
    )
    p = Paragraph(_inline(text), style)
    t = Table([[p]], colWidths=[170 * mm])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), ESPRIT_RED),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    return t


# ═══════════════════════════════════════════════════════════════════════════════
# RENDU PDF
# ═══════════════════════════════════════════════════════════════════════════════

def markdown_to_pdf_bytes(
    markdown_text: str,
    title: Optional[str] = None,
    show_logo: bool = True,
    include_header_bar: bool = True,
) -> bytes:
    """
    Convertit un texte Markdown en PDF (bytes).

    Args:
        markdown_text:       Contenu au format Markdown
        title:               Titre affiché en haut (sinon déduit du 1er #)
        show_logo:           Afficher le logo ESPRIT en haut
        include_header_bar:  Colorer le titre principal en barre rouge ESPRIT

    Returns:
        bytes du PDF généré
    """
    lines = markdown_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    tokens = _parse_markdown(lines)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )

    styles = getSampleStyleSheet()

    normal = ParagraphStyle(
        "MdNormal", parent=styles["Normal"], fontSize=10, leading=14,
    )
    code_style = ParagraphStyle(
        "MdCode", parent=styles["Code"], fontSize=8, leading=10,
        fontName="Courier", textColor=colors.HexColor("#222222"),
        backColor=colors.HexColor("#f5f5f5"),
    )
    h1 = ParagraphStyle(
        "MdH1", parent=styles["Heading1"],
        fontSize=18, fontName="Helvetica-Bold", leading=22,
        textColor=ESPRIT_RED, spaceAfter=4 * mm, spaceBefore=4 * mm,
    )
    h2 = ParagraphStyle(
        "MdH2", parent=styles["Heading2"],
        fontSize=14, fontName="Helvetica-Bold", leading=18,
        textColor=colors.HexColor("#1a1a1a"), spaceBefore=5 * mm, spaceAfter=2.5 * mm,
    )
    h3 = ParagraphStyle(
        "MdH3", parent=styles["Heading3"],
        fontSize=12, fontName="Helvetica-Bold", leading=15,
        textColor=colors.HexColor("#333333"), spaceBefore=3 * mm, spaceAfter=1.5 * mm,
    )
    h4 = ParagraphStyle(
        "MdH4", parent=styles["Heading4"],
        fontSize=11, fontName="Helvetica-Bold", leading=14,
        textColor=colors.HexColor("#444444"), spaceBefore=2 * mm, spaceAfter=1 * mm,
    )
    bullet_style = ParagraphStyle(
        "MdBullet", parent=normal,
        leftIndent=8 * mm, bulletIndent=3 * mm, spaceBefore=0.5 * mm, spaceAfter=0.5 * mm,
    )
    numbered_style = ParagraphStyle(
        "MdNumbered", parent=normal,
        leftIndent=10 * mm, firstLineIndent=-5 * mm,
        spaceBefore=0.5 * mm, spaceAfter=0.5 * mm,
    )
    small_italic = ParagraphStyle(
        "MdSmallIt", parent=normal, fontSize=8, leading=10,
        fontName="Helvetica-Oblique", textColor=colors.grey,
    )

    elements = []

    # Logo (centré au sommet)
    if show_logo:
        for p in LOGO_CANDIDATES:
            if p.exists():
                try:
                    img = Image(str(p), width=45 * mm, height=16 * mm)
                    t_logo = Table([[img]], colWidths=[170 * mm])
                    t_logo.setStyle(TableStyle([
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                        ("TOPPADDING", (0, 0), (-1, -1), 0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                    ]))
                    elements.append(t_logo)
                    elements.append(Spacer(1, 4 * mm))
                except Exception:
                    pass
                break

    # Déduire le titre du premier h1 s'il est fourni explicitement
    doc_title = title

    # Parcourir les tokens et produire les flowables reportlab
    first_h1_done = False

    for tok, meta in tokens:
        if tok == "spacer":
            elements.append(Spacer(1, meta.get("size", 2) * mm))

        elif tok == "sep":
            elements.append(Spacer(1, 1 * mm))
            elements.append(HRFlowable(
                width="100%", thickness=0.6,
                color=colors.HexColor("#cccccc"), spaceAfter=2 * mm, spaceBefore=2 * mm,
            ))

        elif tok == "h1":
            elements.append(Spacer(1, 2 * mm))
            elements.append(Paragraph(_inline(meta["text"]), h1))
            elements.append(Spacer(1, 2 * mm))

        elif tok == "h2":
            # Bannière rouge plein composant pour les titres de section (##)
            elements.append(Spacer(1, 3 * mm))
            elements.append(_make_red_bar(meta["text"], normal))
            elements.append(Spacer(1, 2.5 * mm))

        elif tok == "h3":
            elements.append(Spacer(1, 2 * mm))
            elements.append(Paragraph(_inline(meta["text"]), h3))
            elements.append(Spacer(1, 1.5 * mm))

        elif tok == "h4":
            elements.append(Paragraph(_inline(meta["text"]), h4))

        elif tok == "para":
            txt = meta["text"]
            style = small_italic if (
                txt.startswith("*") and txt.endswith("*") and len(txt) < 200
            ) else normal
            elements.append(Paragraph(_inline(txt), style))

        elif tok == "bullet":
            level = meta.get("level", 0)
            indent = 8 + level * 4
            bi = 3 + level * 4
            st = ParagraphStyle(
                f"MdBullet{level}", parent=bullet_style,
                leftIndent=indent * mm, bulletIndent=bi * mm,
            )
            bullet_char = "•" if level == 0 else ("◦" if level == 1 else "▪")
            elements.append(Paragraph(
                f"<bullet>{bullet_char}</bullet>{_inline(meta['text'])}", st,
            ))

        elif tok == "numbered":
            level = meta.get("level", 0)
            indent = 10 + level * 4
            st = ParagraphStyle(
                f"MdNum{level}", parent=numbered_style,
                leftIndent=indent * mm, firstLineIndent=-5 * mm,
            )
            n = meta.get("num", 1)
            elements.append(Paragraph(f"{n}. {_inline(meta['text'])}", st))

        elif tok == "code":
            raw = meta["text"]
            safe = raw.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            elements.append(Spacer(1, 1.5 * mm))
            # pyrefly: ignore [unexpected-keyword]
            pf = Preformatted(safe, code_style, maxLineChars=90)
            elements.append(pf)
            elements.append(Spacer(1, 1.5 * mm))

        elif tok == "table":
            headers = meta["headers"]
            rows = meta["rows"]
            if not headers:
                continue

            n = len(headers)
            total_w = 170 * mm

            # ── Cas 1 : Tableau en-tête de fiche ESPRIT (Code/HE/HNE/ECTS... ou Unité péda...)
            if _is_fiche_header_table(headers):
                lbl_style = ParagraphStyle(
                    "FicheHdrLbl", parent=normal,
                    fontName="Helvetica-Bold", fontSize=8.5, leading=11,
                    textColor=colors.black,
                )
                val_style = ParagraphStyle(
                    "FicheHdrVal", parent=normal,
                    fontSize=9, leading=12,
                    textColor=colors.black,
                )
                col_widths = _calculate_col_widths(headers, rows, total_w)
                # Rangée 1 : labels en gras
                lbl_row = [Paragraph(_inline(h) or "&nbsp;", lbl_style) for h in headers]
                data = [lbl_row]
                # Rangées de valeurs (vides pour les fiches)
                for r in rows:
                    padded = list(r) + [""] * (n - len(r))
                    padded = padded[:n]
                    data.append([
                        Paragraph(_inline(c) or "&nbsp;", val_style) for c in padded
                    ])
                tbl = Table(data, colWidths=col_widths)
                tbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f2f2f2")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("ROWHEIGHT", (0, 1), (-1, -1), 14 * mm),
                ]))
                elements.append(Spacer(1, 1.5 * mm))
                elements.append(tbl)
                elements.append(Spacer(1, 1.5 * mm))

            # ── Cas 2 : Tableau Clé-Valeur (Situation d'apprentissage, Durée, etc.)
            elif _is_key_value_table(headers, rows):
                all_rows = [headers] + rows
                key_style = ParagraphStyle(
                    "MdKeyStyle", parent=normal,
                    fontName="Helvetica-Bold", fontSize=9.5, leading=12,
                    textColor=ESPRIT_RED,
                )
                val_style = ParagraphStyle(
                    "MdValStyle", parent=normal,
                    fontSize=9.5, leading=12, textColor=colors.black,
                )
                data = []
                for r in all_rows:
                    if len(r) >= 2:
                        k_cell = Paragraph(_inline(r[0]), key_style)
                        v_cell = Paragraph(_inline(r[1]), val_style)
                        data.append([k_cell, v_cell])

                if data:
                    col_widths = [55 * mm, 115 * mm]
                    tbl = Table(data, colWidths=col_widths)
                    tbl.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]))
                    elements.append(Spacer(1, 1.5 * mm))
                    elements.append(tbl)
                    elements.append(Spacer(1, 2 * mm))

            # ── Cas 3 : Tableau de Données standard (en-tête rouge, texte blanc)
            else:
                cell_hdr_style = ParagraphStyle(
                    "MdTblHdr", parent=normal,
                    fontName="Helvetica-Bold", fontSize=9.5,
                    textColor=colors.white, leading=12,
                )
                cell_style = ParagraphStyle(
                    "MdTblCell", parent=normal, fontSize=9, leading=11.5,
                )
                col_widths = _calculate_col_widths(headers, rows, total_w)
                hdr_cells = [Paragraph(_inline(h) or "&nbsp;", cell_hdr_style) for h in headers]
                data = [hdr_cells]
                for r in rows:
                    padded = list(r) + [""] * (n - len(r))
                    padded = padded[:n]
                    data.append([
                        Paragraph(_inline(c) or "&nbsp;", cell_style) for c in padded
                    ])
                tbl = Table(data, colWidths=col_widths, repeatRows=1)
                tbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), ESPRIT_RED),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                        colors.white, colors.HexColor("#fafafa"),
                    ]),
                ]))
                elements.append(Spacer(1, 2 * mm))
                elements.append(tbl)
                elements.append(Spacer(1, 2 * mm))

    doc.build(elements)
    return buffer.getvalue()


if __name__ == "__main__":
    sample = """# Advanced BigData
**Last update:** September 2025

| Code | HE | HNE | ECTS |
|---|---|---|---|
| INFABD-01 | 42h |  |  |

## Module Objective
- Define Big Data concepts
- Explain Hadoop architecture

---

## Learning Outcomes

| Code | Learning Outcome | Level (*) |
|---|---|---|
| AA1 | Define the Big Data concept | 1 |
| AA2 | Explain how HDFS works | 2 |

*\\* (1: Remember, 2: Understand, 3: Apply, 4: Analyze, 5: Evaluate, 6: Create)*

## Detailed Content

### Session 1 – Chapter 1: Introduction to Big Data
  - Remember the 5 Vs of Big Data
  - Understand distributed architectures

| **Learning Situation(s)** | Integrated Lecture |
|---|---|
| **Duration** | 1h30min |
| **Deliverable(s)** | Lab Work |

## Assessment
| Competency | Oral assessment | Written exam/MCQ | Report/Homework | Presentation | Lab Work | Project |
|---|---|---|---|---|---|---|
| Define Big Data |  | X | X |  |  |  |

## References
| References |
|---|
| Hadoop: The Definitive Guide, Tom White |
| MongoDB Official Documentation |
"""
    pdf = markdown_to_pdf_bytes(sample, title=None)
    out = Path(__file__).parent.parent / "outputs" / "translations" / "test_md_to_pdf.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pdf)
    print(f"PDF test écrit dans : {out} ({len(pdf):,} bytes)")
