"""
compare_models.py
==================
Compare deux fiches module générées par deux modèles différents
(ex : Mistral vs Qwen2.5), selon des critères spécifiques au projet :

  Structure générale
    - présence de l'objectif, des AA, du contenu détaillé, de l'évaluation
    - nombre de mots, répétitions/placeholders génériques

  Qualité pédagogique (spécifique au projet)
    - troncature de phrases (AA coupés en milieu de mot/idée)
    - cohérence entre le verbe d'un AA et son niveau de Bloom déclaré
      (s'appuie sur bloom_verbs.json déjà présent dans le projet)
    - titres de chapitres dupliqués/génériques
    - anglais résiduel dans un texte censé être en français
    - cohérence entre la liste des AA et le tableau d'évaluation
    - présence de VRAIES références bibliographiques (pas juste le mot
      "référence" -- distingue une vraie citation d'un "aucune référence")

Usage :
    python compare_models.py fiche_modele_a.txt fiche_modele_b.txt
"""

import argparse
import json
import re
from pathlib import Path

from app.document_reader import extract_text

BLOOM_VERBS_PATH = Path(__file__).parent / "bloom_verbs.json"

# Repli si bloom_verbs.json est introuvable (même contenu que le fichier du projet)
DEFAULT_BLOOM_VERBS = {
    "1": {"niveau": "Mémoriser", "verbes": ["définir", "identifier", "nommer", "citer", "rappeler", "énumérer", "reconnaître"]},
    "2": {"niveau": "Comprendre", "verbes": ["expliquer", "décrire", "résumer", "illustrer", "classer", "comparer", "distinguer"]},
    "3": {"niveau": "Appliquer", "verbes": ["appliquer", "utiliser", "exécuter", "implémenter", "calculer", "démontrer", "manipuler"]},
    "4": {"niveau": "Analyser", "verbes": ["analyser", "différencier", "examiner", "organiser", "contraster", "décomposer", "interpréter"]},
    "5": {"niveau": "Évaluer", "verbes": ["évaluer", "justifier", "critiquer", "argumenter", "valider", "juger"]},
    "6": {"niveau": "Créer", "verbes": ["concevoir", "créer", "développer", "planifier", "élaborer", "produire", "proposer"]},
}

ENGLISH_MARKERS = [
    r"\bthe\b", r"\band\b", r"\bwith\b", r"\bof\b", r"\bfor\b", r"\bhow\b",
    r"\bintroduction to\b", r"\bkey features\b",
]



def load_bloom_verbs() -> dict:
    if BLOOM_VERBS_PATH.exists():
        try:
            return json.loads(BLOOM_VERBS_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return DEFAULT_BLOOM_VERBS


BLOOM_VERBS = load_bloom_verbs()
VERB_TO_LEVEL = {}
for level, info in BLOOM_VERBS.items():
    for verbe in info["verbes"]:
        VERB_TO_LEVEL[verbe.lower()] = int(level)


def read_document_text(file_path: str) -> str:
    path = Path(file_path)
    if path.suffix.lower() == ".pdf":
        return extract_text(str(path))
    return path.read_text(encoding="utf-8", errors="ignore")


# ── Nouveaux critères spécifiques au projet ─────────────────────────────────

def extract_aa_rows(text: str):
    """
    Extrait les lignes d'Acquis d'apprentissage sous forme de n-uplets (code, texte, niveau_declare_ou_None).
    S'appuie sur la logique centralisée bloom_utils.
    """
    from app.bloom_utils import parse_aa_units
    units = parse_aa_units(text)
    rows = []
    for u in units:
        code = u.get("sub_id") or u.get("id")
        rows.append((code, u.get("text", ""), u.get("declared_level")))
    return rows


def check_truncation(aa_rows):
    """Retourne le nombre d'AA dont le texte semble coupé en milieu de phrase."""
    from app.bloom_utils import is_aa_truncated
    count = 0
    examples = []
    for code, aa_text, _ in aa_rows:
        stripped = aa_text.strip()
        if is_aa_truncated(stripped):
            count += 1
            examples.append(f"{code}: \"...{stripped[-40:]}\"")
    return count, examples


def check_bloom_coherence(aa_rows):
    """
    Compare les verbes d'action de chaque AA à leur niveau de Bloom déclaré (s'appuie sur bloom_utils).
    Retourne (nb_coherents, nb_incoherents, nb_non_verifiables, details).
    """
    from app.bloom_utils import evaluate_bloom_coherence, parse_declared_levels
    coherent, incoherent, unknown = 0, 0, 0
    details = []
    for code, aa_text, niveau_declare in aa_rows:
        declared_lvls = parse_declared_levels(niveau_declare, aa_text)
        unit = {
            "id": code,
            "sub_id": code,
            "text": aa_text,
            "declared_level": declared_lvls[0] if declared_lvls else None,
            "declared_levels": declared_lvls,
            "is_ambiguous": False
        }
        res = evaluate_bloom_coherence(unit)
        status = res.get("status")
        if status in ("COHERENT", "PARTIALLY_COHERENT"):
            coherent += 1
        elif status == "INCOHERENT":
            incoherent += 1
            details.append(res.get("details", f"{code}: incohérence Bloom"))
        else:
            unknown += 1
            details.append(res.get("details", f"{code}: vérification manuelle"))

    return coherent, incoherent, unknown, details


def extract_chapter_titles(text: str):
    return re.findall(r"(?:Séance|Session)\s*\d+\s*[–\-]\s*Chapitre\s*\d+\s*:\s*(.+)", text)


def check_duplicate_titles(titles):
    seen, duplicates = {}, []
    for t in titles:
        key = re.sub(r"\s+", " ", t).strip().lower()
        seen[key] = seen.get(key, 0) + 1
    duplicates = [k for k, v in seen.items() if v > 1]
    return len(duplicates), duplicates


def check_leftover_english(titles):
    flagged = []
    for t in titles:
        for pattern in ENGLISH_MARKERS:
            if re.search(pattern, t, re.IGNORECASE):
                flagged.append(t.strip())
                break
    return len(flagged), flagged


def check_aa_eval_coherence(text: str, aa_rows):
    """
    Vérifie que chaque AA de la liste principale a une entrée correspondante
    dans le tableau d'évaluation (par comparaison des 30 premiers caractères).
    """
    eval_section_match = re.search(r"Évaluation\s*Compétence(.+?)(Références|$)", text, re.DOTALL)
    if not eval_section_match or not aa_rows:
        return 0, len(aa_rows), []

    eval_section = eval_section_match.group(1)
    missing = []
    matched = 0
    for code, aa_text, _ in aa_rows:
        signature = re.sub(r"\s+", " ", aa_text[:30]).strip().lower()
        if signature and signature in re.sub(r"\s+", " ", eval_section).lower():
            matched += 1
        else:
            missing.append(code)
    return matched, len(missing), missing


def check_real_references(text: str):
    has_ref_keyword = bool(re.search(r"(?i)(références|references|bibliographie|bibliographic)", text))
    no_ref_disclaimer = bool(re.search(
        r"(?i)(aucune référence|pas de référence|no references?\b|non mentionnée)", text
    ))
    has_real_citations = bool(re.search(r"\(\d{4}\)|https?://|www\.", text))
    return has_ref_keyword and has_real_citations and not no_ref_disclaimer


# ── Scoring global ───────────────────────────────────────────────────────────

def score_module_file(file_path: str):
    text = read_document_text(file_path)
    lower = text.lower()

    aa_rows = extract_aa_rows(text)
    chapter_titles = extract_chapter_titles(text)

    truncation_count, truncation_examples = check_truncation(aa_rows)
    bloom_coherent, bloom_incoherent, bloom_unknown, bloom_details = check_bloom_coherence(aa_rows)
    dup_count, dup_titles = check_duplicate_titles(chapter_titles)
    english_count, english_titles = check_leftover_english(chapter_titles)
    eval_matched, eval_missing_count, eval_missing = check_aa_eval_coherence(text, aa_rows)
    has_real_references = check_real_references(text)

    details = {
        "title": bool(re.search(r"^#\s+.+", text, flags=re.MULTILINE)) or bool(re.search(r"Fiche Module", text, re.IGNORECASE)),
        "sections": len(re.findall(r"^#+\s+.+", text, flags=re.MULTILINE)),
        "chapters": len(chapter_titles) or len(re.findall(r"(?i)(chapitre|séance|session)", text)),
        "objectives": bool(re.search(r"(?i)(objectif|objectifs|acquis|compétence|competence)", text)),
        "evaluation": bool(re.search(r"(?i)(évaluation|evaluation|assessment)", text)),
        "references": has_real_references,
        "word_count": len(re.findall(r"\b\w+\b", text)),
        "generic_placeholders": 0,
        # nouveaux critères
        "aa_count": len(aa_rows),
        "truncated_aa": truncation_count,
        "truncation_examples": truncation_examples,
        "bloom_coherent": bloom_coherent,
        "bloom_incoherent": bloom_incoherent,
        "bloom_unknown": bloom_unknown,
        "bloom_details": bloom_details,
        "duplicate_titles": dup_count,
        "duplicate_title_examples": dup_titles,
        "leftover_english": english_count,
        "leftover_english_examples": english_titles,
        "eval_coherence_matched": eval_matched,
        "eval_coherence_missing": eval_missing_count,
        "eval_coherence_missing_codes": eval_missing,
    }

    score = 0

    # STRUCTURE
    if details["title"]:
        score += 2
    score += min(details["sections"], 12) * 0.7
    if details["chapters"]:
        score += 3
    if details["objectives"]:
        score += 3
    if details["evaluation"]:
        score += 2
    if details["references"]:
        score += 6
    else:
        score -= 8

    # CONTENU
    if details["word_count"] > 500:
        score += 2
    elif details["word_count"] < 200:
        score -= 3

    reference_count = len(re.findall(r"(?i)(référence|reference|bibliographie|citation|source)", text))
    score += min(reference_count, 6)

    placeholders = [
        "tbd", "to be defined", "à compléter", "à préciser",
        "non spécifiée", "non specifiee", "inconnu",
        "lorem ipsum", "xxx", "n/a", "aucune référence",
        "pas de référence", "aucune bibliographie"
    ]
    for placeholder in placeholders:
        if placeholder in lower:
            details["generic_placeholders"] += 1
            score -= 4

    concrete_terms = [
        "objectif", "compétence", "competence", "chapitre",
        "évaluation", "evaluation", "référence", "reference",
        "bibliographie", "droit", "propriété", "propriete",
        "intellectuelle", "licence", "copyright", "brevet",
        "contrat", "obligation", "jurisprudence", "publicité"
    ]
    concrete_hits = sum(1 for term in concrete_terms if term in lower)
    score += min(concrete_hits, 10) * 0.7

    if re.search(r"(\b\w+\b\s+){20,}\1", text):
        score -= 2

    # NOUVEAUX CRITÈRES — pondération volontairement forte car ce sont
    # les défauts qui rendent une fiche réellement inutilisable
    score -= details["truncated_aa"] * 5          # phrase coupée = grave
    score -= details["bloom_incoherent"] * 2       # niveau Bloom faux
    score -= details["duplicate_titles"] * 2       # titres non informatifs
    score -= details["leftover_english"] * 2       # incohérence linguistique
    score -= details["eval_coherence_missing"] * 1.5  # AA absent du tableau

    return round(score, 2), details


def _print_block(label, score, d):
    print(f"\n{label}")
    print(f"  score global: {score:.2f}")
    print(f"  --- structure ---")
    print(f"  titre: {'oui' if d['title'] else 'non'}")
    print(f"  chapitres détectés: {d['chapters']}")
    print(f"  objectifs: {'oui' if d['objectives'] else 'non'}")
    print(f"  evaluation: {'oui' if d['evaluation'] else 'non'}")
    print(f"  références réelles: {'oui' if d['references'] else 'non'}")
    print(f"  mots: {d['word_count']}")
    print(f"  placeholders génériques: {d['generic_placeholders']}")
    print(f"  --- qualité pédagogique (spécifique au projet) ---")
    print(f"  AA détectés: {d['aa_count']}")
    print(f"  AA tronqués: {d['truncated_aa']}")
    for ex in d["truncation_examples"]:
        print(f"      -> {ex}")
    print(f"  cohérence Bloom (verbe/niveau): {d['bloom_coherent']} ok / {d['bloom_incoherent']} incohérents / {d['bloom_unknown']} non vérifiables")
    for ex in d["bloom_details"]:
        print(f"      -> {ex}")
    print(f"  titres de chapitres dupliqués: {d['duplicate_titles']}")
    for ex in d["duplicate_title_examples"]:
        print(f"      -> \"{ex}\"")
    print(f"  anglais résiduel dans les titres: {d['leftover_english']}")
    for ex in d["leftover_english_examples"]:
        print(f"      -> \"{ex}\"")
    print(f"  cohérence AA <-> tableau d'évaluation: {d['eval_coherence_matched']} présents / {d['eval_coherence_missing']} manquants")
    if d["eval_coherence_missing_codes"]:
        print(f"      -> manquants: {', '.join(d['eval_coherence_missing_codes'])}")


def compare_files(file_a: str, file_b: str):
    score_a, details_a = score_module_file(file_a)
    score_b, details_b = score_module_file(file_b)

    print("=" * 70)
    print("COMPARAISON DES FICHES MODULE GÉNÉRÉES")
    print("=" * 70)

    _print_block(Path(file_a).name, score_a, details_a)
    _print_block(Path(file_b).name, score_b, details_b)

    winner, loser = (file_a, file_b) if score_a >= score_b else (file_b, file_a)
    print("\n" + "=" * 70)
    print(f"MEILLEURE FICHE: {Path(winner).name}")
    print(f"score: {max(score_a, score_b):.2f} vs {min(score_a, score_b):.2f}")
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="Compare deux fiches module générées par deux modèles.")
    parser.add_argument("file1", help="Chemin de la première fiche module")
    parser.add_argument("file2", help="Chemin de la seconde fiche module")
    args = parser.parse_args()

    compare_files(args.file1, args.file2)


if __name__ == "__main__":
    main()