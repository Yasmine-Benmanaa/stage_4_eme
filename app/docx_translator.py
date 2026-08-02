"""
Traducteur DOCX en place — FR → EN.

Principe :
  1. Ouvrir le fichier DOCX avec python-docx (accès aux objets Paragraph / Table / Run).
  2. Collecter TOUS les textes traduisibles (cellules, paragraphes, runs fusionnés
     par paragraphe) en préservant leur position exacte dans le document.
  3. Envoyer tous les textes en un seul lot (batch) au moteur LLM (ask_ollama) afin
     de minimiser les allers-retours réseau.
  4. Réinjecter les traductions dans le document EN REMPLAÇANT UNIQUEMENT le texte
     des runs, sans toucher à aucun attribut XML (police, taille, couleur, bordure,
     espacement, alignement, image, etc.).
  5. Retourner les bytes du DOCX modifié.

Garanties de préservation de mise en page :
  - Tous les <w:rPr> (Run Properties) restent intacts.
  - Tous les <w:pPr> (Paragraph Properties) restent intacts.
  - Tous les <w:tblPr>, <w:trPr>, <w:tcPr> (Table/Row/Cell Properties) restent intacts.
  - Les images (InlineShape / Drawing) ne sont jamais modifiées.
  - Les en-têtes / pieds de page sont aussi traduits.
  - Le nombre de lignes, colonnes, cellules, fusions de cellules (merged cells)
    restent identiques.
  - Les sauts de page, sauts de section, numéros de page sont préservés.

Stratégie runs / paragraphes :
  - Un même paragraphe peut être découpé en plusieurs runs avec des mises en forme
    différentes (ex. : gras, italique). Fusionner les runs avant traduction éviterait
    de perdre la mise en forme intra-paragraphe. On procède donc ainsi :
      a) Concaténer le texte de tous les runs d'un paragraphe → texte_paragraphe.
      b) Traduire texte_paragraphe.
      c) Réécrire le texte traduit dans le PREMIER run non vide du paragraphe,
         effacer le texte des autres runs (mais NE PAS les supprimer afin de
         conserver leur <w:rPr>).
  - Cette approche préserve toutes les propriétés de mise en forme des runs.
  - Si le paragraphe ne contient qu'un seul run, la mise en forme est intégralement
    conservée.
  - Cas spécial : si un paragraphe ne contient QUE des champs (fldChar, instrText,
    bookmarks, etc.), on le laisse tel quel.
"""

import io
import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

from .ollama_service import ask_ollama


# ═══════════════════════════════════════════════════════════════════════════════
# CONSTANTES
# ═══════════════════════════════════════════════════════════════════════════════

# Taille max d'un batch (en nombre de segments de texte).
# Au-delà, on découpe en plusieurs appels LLM.
_BATCH_MAX_SEGMENTS = 80

# Délimiteur interne pour séparer les segments dans le prompt batch.
_SEP = "|||"

# Textes à ne jamais traduire (codes, numéros purs, cellules vides, images alt…)
_SKIP_RE = re.compile(
    r"^\s*$"                          # vide
    r"|^\s*\d[\d\s,./:\-]*\s*$"       # numérique pur
    r"|^\s*[A-Z]{2,10}\d*\s*$"        # codes type AA1, HE, HNE, ECTS, TP…
    r"|^\s*(?:[xX]|[✓✔√]|\[[xX]\]|\(?x\)?|\(?X\)?)\s*$"  # marqueurs X / coches (tableau évaluation)
    r"|^\s*[*_~`#>|\\]+\s*$"          # caractères Markdown/spéciaux seuls
    r"|^\s*https?://\S+\s*$"          # URL
    r"|^\s*\d{1,2}/\d{1,2}/\d{2,4}\s*$"  # dates
    r"|^\s*\d+[hH]\s*(\d+[mM][iI][nN]?)?\s*$"  # durées (3h, 1h30min)
)

# Textes qui sont des métadonnées fixes (labels de tableau) qu'on traduit
# via la map statique pour ne pas surcharger le LLM.
_STATIC_TRANSLATIONS: Dict[str, str] = {
    # En-têtes colonne
    "Code": "Code",
    "HE": "HE",
    "HNE": "HNE",
    "ECTS": "ECTS",
    "Responsable Module": "Module Coordinator",
    "Responsable module": "Module Coordinator",
    "Enseignants – Intervenants": "Instructors – Contributors",
    "Enseignants - Intervenants": "Instructors – Contributors",
    "Enseignants — Intervenants": "Instructors – Contributors",
    "Unité pédagogique": "Pedagogical Unit",
    "Unité Pédagogique": "Pedagogical Unit",
    "Unité d'enseignement": "Teaching Unit",
    "Prérequis": "Prerequisites",
    "Niveaux et Options": "Levels and Options",
    # Titres de sections
    "Fiche Module": "Module Sheet",
    "Objectif du module": "Module Objective",
    "Objectif du Module": "Module Objective",
    "Mode d'évaluation": "Assessment Mode",
    "Mode d'Évaluation": "Assessment Mode",
    "Acquis d'apprentissage": "Learning Outcomes",
    "Acquis d'Apprentissage": "Learning Outcomes",
    "Contenu détaillé": "Detailed Content",
    "Contenu Détaillé": "Detailed Content",
    "Évaluation": "Assessment",
    "Evaluation": "Assessment",
    "Références bibliographiques": "References",
    "Références Bibliographiques": "References",
    "Titre": "Title",
    "Niveau d'approfondissement": "Level of Proficiency",
    # Champs séances
    "Situation(s) d'apprentissage": "Learning Situation(s)",
    "Situation d'apprentissage": "Learning Situation",
    "Cours intégré": "Integrated Lecture",
    "Travaux pratiques": "Practical Work",
    "Durée": "Duration",
    "Durée (H)": "Duration (H)",
    "Rendu(s)": "Deliverable(s)",
    "Rendu": "Deliverable",
    "Non spécifié": "Not specified",
    "Non spécifiée": "Not specified",
    # Séances
    "Séance": "Session",
    "Chapitre": "Chapter",
    # Bloom niveaux
    "Mémoriser": "Remember",
    "Comprendre": "Understand",
    "Appliquer": "Apply",
    "Analyser": "Analyze",
    "Évaluer": "Evaluate",
    "Créer": "Create",
    "Dernière mise à jour": "Last update",
    # Tableau évaluation colonnes
    "Compétence": "Competency",
    "Examen oral": "Oral Assessment",
    "Examen écrit / QCM": "Written Exam / MCQ",
    "Rapport / Devoir": "Report / Homework",
    "Présentation": "Presentation",
    "Projet": "Project",
    "Contrôle continu": "Continuous Assessment",
}


# ═══════════════════════════════════════════════════════════════════════════════
# COLLECTE DES TEXTES DEPUIS LE DOCX
# ═══════════════════════════════════════════════════════════════════════════════

def _para_text(para) -> str:
    """Texte brut d'un paragraphe (concaténation de tous les runs)."""
    return "".join(run.text for run in para.runs)


def _should_skip(text: str) -> bool:
    """True si le texte ne doit pas être envoyé au LLM."""
    t = text.strip()
    if not t:
        return True
    if _SKIP_RE.match(t):
        return True
    # Texte dans la map statique → traduction directe, pas besoin du LLM
    if t in _STATIC_TRANSLATIONS or text.strip() in _STATIC_TRANSLATIONS:
        return True
    # Contient uniquement des caractères non-alpha (ponctuation, chiffres)
    if not re.search(r"[A-Za-zÀ-ÿ]", t):
        return True
    return False


def _static_translate(text: str) -> Optional[str]:
    """Traduction directe depuis la map statique (exact match ou partiel)."""
    t = text.strip()
    # Exact match
    if t in _STATIC_TRANSLATIONS:
        return _STATIC_TRANSLATIONS[t]
    # Essai case-insensitive
    for fr, en in _STATIC_TRANSLATIONS.items():
        if fr.lower() == t.lower():
            return en
    return None


# ── Représentation d'un segment traduisible ──────────────────────────────────

class _Segment:
    """
    Représente un morceau de texte à traduire, lié à un paragraphe DOCX.

    Attributs :
        para        : objet Paragraph python-docx (ou None si cellule spéciale)
        original    : texte original (concaténation runs)
        translated  : traduction (remplie après LLM)
        is_static   : True si la traduction vient de la map statique
    """
    __slots__ = ("para", "original", "translated", "is_static")

    def __init__(self, para, original: str):
        self.para = para
        self.original = original
        self.translated: Optional[str] = None
        self.is_static = False


# ═══════════════════════════════════════════════════════════════════════════════
# COLLECTE
# ═══════════════════════════════════════════════════════════════════════════════

def _collect_paragraphs(doc: Document) -> List[_Segment]:
    """
    Collecte tous les paragraphes traduisibles du document :
      - Corps principal
      - Cellules de tableaux (récursif : tableaux imbriqués)
      - En-têtes et pieds de page

    Retourne une liste de _Segment.
    """
    segments: List[_Segment] = []

    def _process_para(para):
        text = _para_text(para)
        if not text.strip():
            return
        seg = _Segment(para, text)
        st = _static_translate(text)
        if st is not None:
            seg.translated = st
            seg.is_static = True
        elif _should_skip(text):
            seg.translated = text  # on garde tel quel
            seg.is_static = True
        segments.append(seg)

    def _process_table(table):
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    _process_para(para)
                # tableaux imbriqués
                for nested_table in cell.tables:
                    _process_table(nested_table)

    # Corps du document
    body = doc.element.body
    for child in body:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "p":
            # Trouver le paragraphe python-docx correspondant
            para = _find_para_for_element(doc, child)
            if para is not None:
                _process_para(para)
        elif tag == "tbl":
            # Trouver le tableau python-docx correspondant
            tbl = _find_table_for_element(doc, child)
            if tbl is not None:
                _process_table(tbl)

    # En-têtes et pieds de page
    for section in doc.sections:
        for hf in [section.header, section.footer,
                   section.even_page_header, section.even_page_footer,
                   section.first_page_header, section.first_page_footer]:
            if hf is not None:
                try:
                    for para in hf.paragraphs:
                        _process_para(para)
                    for tbl in hf.tables:
                        _process_table(tbl)
                except Exception:
                    pass

    return segments


def _find_para_for_element(doc: Document, elem) -> Optional[object]:
    """Trouve l'objet Paragraph python-docx dont l'élément XML est `elem`."""
    for para in doc.paragraphs:
        if para._element is elem:
            return para
    # Chercher dans les cellules de tableaux
    for table in doc.tables:
        result = _find_para_in_table(table, elem)
        if result is not None:
            return result
    return None


def _find_para_in_table(table, elem) -> Optional[object]:
    for row in table.rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                if para._element is elem:
                    return para
            for nested_table in cell.tables:
                result = _find_para_in_table(nested_table, elem)
                if result is not None:
                    return result
    return None


def _find_table_for_element(doc: Document, elem) -> Optional[object]:
    """Trouve l'objet Table python-docx dont l'élément XML est `elem`."""
    for tbl in doc.tables:
        if tbl._element is elem:
            return tbl
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# TRADUCTION BATCH VIA LLM
# ═══════════════════════════════════════════════════════════════════════════════

_BATCH_PROMPT_TEMPLATE = """\
You are a professional academic translator (French → English). \
Translate each numbered item from French to English.

Rules (CRITICAL):
1. Keep the SAME NUMBER of items. Do NOT merge or split lines.
2. Preserve ALL special tokens exactly as-is: codes like AA1, AA2, INF-01, \
ECTS, HE, HNE, TP — keep them unchanged.
3. Preserve formatting markers like (Bloom : Niveau X) — translate \
"Bloom : Niveau" to "Bloom : Level" but keep the number.
4. Keep numbers, dates, durations, URLs, and proper nouns unchanged.
5. Use standard academic English. For pedagogical terms use:
   Séance → Session | Chapitre → Chapter | Durée → Duration
   Situation d'apprentissage → Learning Situation
   Rendu → Deliverable | Prérequis → Prerequisites
6. Output ONLY the translated lines, one per line, numbered exactly \
like the input: "1. <translation>", "2. <translation>", etc.
7. Do NOT add explanations, notes, or blank lines between items.

Items to translate:
{items}
"""


def _build_batch_prompt(texts: List[str]) -> str:
    items_block = "\n".join(f"{i+1}. {t}" for i, t in enumerate(texts))
    return _BATCH_PROMPT_TEMPLATE.format(items=items_block)


def _parse_batch_response(response: str, expected_count: int) -> List[Optional[str]]:
    """
    Parse la réponse LLM d'un batch de traduction.
    Retourne une liste de taille expected_count (None si non parsé).
    """
    results: List[Optional[str]] = [None] * expected_count
    lines = [l.strip() for l in response.strip().splitlines() if l.strip()]

    for line in lines:
        # Format attendu : "1. texte traduit" ou "1) texte traduit"
        m = re.match(r"^(\d+)[.)]\s*(.*)", line)
        if m:
            idx = int(m.group(1)) - 1
            if 0 <= idx < expected_count:
                results[idx] = m.group(2).strip()

    # Fallback : si le LLM a retourné les lignes sans numéros, on les attribue en ordre
    unnumbered = [l for l in lines if not re.match(r"^\d+[.)]\s*", l)]
    if all(r is None for r in results) and len(unnumbered) == expected_count:
        return unnumbered  # type: ignore

    return results


def _translate_batch(texts: List[str]) -> List[str]:
    """
    Traduit un lot de textes via le LLM.
    Retourne une liste de même taille. En cas d'échec partiel,
    conserve le texte original pour les segments non traduits.
    """
    if not texts:
        return []

    prompt = _build_batch_prompt(texts)
    try:
        raw = ask_ollama(prompt)
    except Exception as exc:
        print(f"[docx_translator] Erreur LLM batch : {exc}")
        return texts  # fallback : retourner les originaux

    parsed = _parse_batch_response(raw, len(texts))

    # Pour les items non parsés, fallback sur l'original
    result = []
    for i, trans in enumerate(parsed):
        if trans and trans.strip():
            result.append(trans)
        else:
            result.append(texts[i])

    return result


def _translate_segments(segments: List[_Segment]) -> None:
    """
    Traduit en batch tous les segments non-statiques.
    Modifie les segments en place (remplit .translated).
    """
    # Séparer les segments à envoyer au LLM
    llm_indices: List[int] = []
    llm_texts: List[str] = []

    for i, seg in enumerate(segments):
        if seg.translated is None:  # pas encore traduit (ni statique ni skip)
            llm_indices.append(i)
            llm_texts.append(seg.original)

    if not llm_texts:
        return

    # Découper en batches
    for batch_start in range(0, len(llm_texts), _BATCH_MAX_SEGMENTS):
        batch_texts = llm_texts[batch_start: batch_start + _BATCH_MAX_SEGMENTS]
        batch_indices = llm_indices[batch_start: batch_start + _BATCH_MAX_SEGMENTS]

        translations = _translate_batch(batch_texts)

        for idx, translation in zip(batch_indices, translations):
            segments[idx].translated = translation


# ═══════════════════════════════════════════════════════════════════════════════
# RÉÉCRITURE DES TEXTES DANS LE DOCX
# ═══════════════════════════════════════════════════════════════════════════════

def _apply_translation_to_para(para, translated_text: str) -> None:
    """
    Réécrit le texte d'un paragraphe en plaçant `translated_text`
    dans le premier run non vide, et en vidant les autres runs.

    La mise en forme (<w:rPr>) de CHAQUE run est intégralement préservée.
    """
    runs = para.runs
    if not runs:
        return

    # Trouver le premier run qui a du texte (ou le premier run tout court)
    first_text_run = None
    for run in runs:
        if run.text.strip():
            first_text_run = run
            break
    if first_text_run is None:
        first_text_run = runs[0]

    # Placer le texte traduit dans le premier run textuel
    first_text_run.text = translated_text

    # Vider les autres runs (conserver leur <w:rPr>)
    for run in runs:
        if run is not first_text_run:
            run.text = ""


# ═══════════════════════════════════════════════════════════════════════════════
# POINT D'ENTRÉE PUBLIC
# ═══════════════════════════════════════════════════════════════════════════════

def translate_docx_bytes(docx_bytes: bytes) -> bytes:
    """
    Traduit un fichier DOCX (fourni en bytes) FR → EN en préservant
    intégralement la mise en page originale.

    Args:
        docx_bytes : contenu binaire du fichier DOCX source (français)

    Returns:
        contenu binaire du DOCX traduit (anglais, même mise en page)
    """
    # Charger le document
    doc = Document(io.BytesIO(docx_bytes))

    # 1. Collecter les paragraphes traduisibles
    segments = _collect_paragraphs(doc)

    print(f"[docx_translator] {len(segments)} segments collectés "
          f"({sum(1 for s in segments if not s.is_static)} à envoyer au LLM)")

    # 2. Traduire via LLM (en batch)
    _translate_segments(segments)

    # 3. Réinjecter les traductions dans le DOCX
    applied = 0
    for seg in segments:
        if seg.translated is not None and seg.translated != seg.original:
            _apply_translation_to_para(seg.para, seg.translated)
            applied += 1

    print(f"[docx_translator] {applied} paragraphes mis à jour.")

    # 4. Sérialiser le document modifié en bytes
    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out.read()


def translate_docx_file(input_path: str, output_path: str) -> None:
    """
    Traduit un fichier DOCX sur disque (chemin en entrée → chemin en sortie).
    """
    input_bytes = Path(input_path).read_bytes()
    output_bytes = translate_docx_bytes(input_bytes)
    Path(output_path).write_bytes(output_bytes)
    print(f"[docx_translator] DOCX traduit enregistré : {output_path}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage : python -m app.docx_translator <input.docx> <output_EN.docx>")
        sys.exit(1)
    translate_docx_file(sys.argv[1], sys.argv[2])
    print("Terminé.")
