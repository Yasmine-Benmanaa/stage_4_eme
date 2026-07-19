from pathlib import Path

content = r'''import json
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def _normalize_text(text: str) -> str:
    """Normalise un texte pour comparer des verbes Bloom sans se soucier des accents."""
    normalized = unicodedata.normalize("NFKD", text.lower())
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    ascii_text = re.sub(r"[^\w\s]", " ", ascii_text)
    return re.sub(r"\s+", " ", ascii_text).strip()


def _load_bloom_data() -> Dict[int, Dict[str, object]]:
    data_path = Path(__file__).resolve().parent.parent / "bloom_verbs.json"
    with data_path.open("r", encoding="utf-8") as file:
        raw_data = json.load(file)

    bloom_data: Dict[int, Dict[str, object]] = {}
    for level_key, entry in raw_data.items():
        level = int(level_key)
        bloom_data[level] = {
            "nom_niveau": entry.get("niveau", ""),
            "verbes": [_normalize_text(verb) for verb in entry.get("verbes", [])],
        }

    return bloom_data


BLOOM_DATA = _load_bloom_data()


def _find_bloom_level(content: str, bloom_data: Optional[Dict[int, Dict[str, object]]] = None) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    data = bloom_data or BLOOM_DATA
    normalized_content = _normalize_text(content)

    for level in sorted(data):
        verbs = data[level]["verbes"]
        for verb in verbs:
            if re.search(rf"\b{re.escape(verb)}\b", normalized_content):
                return verb, {
                    "niveau": level,
                    "nom_niveau": data[level]["nom_niveau"],
                }

    return None, None


def _parse_learning_outcomes(text: str) -> Dict[str, Dict[str, object]]:
    """Parse les AA et conserve le contenu complet de chaque acquis."""
    results: Dict[str, Dict[str, object]] = {}
    current_id: Optional[str] = None
    current_lines: List[str] = []

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue

        match = re.match(r"^(AA\d+)\s*[:\-]\s*(.+)$", line, flags=re.IGNORECASE)
        if match:
            if current_id is not None:
                results[current_id] = {"content": " ".join(current_lines).strip()}
            current_id = match.group(1)
            current_lines = [match.group(2).strip()]
            continue

        if current_id is not None:
            current_lines.append(line)

    if current_id is not None:
        results[current_id] = {"content": " ".join(current_lines).strip()}

    return results


def classify_learning_outcomes(text: str, bloom_data: Optional[Dict[int, Dict[str, object]]] = None) -> Dict[str, Dict[str, object]]:
    """Analyse une liste d'AA et retourne leur niveau Bloom associé."""
    outcomes = _parse_learning_outcomes(text)

    for aa_id, info in outcomes.items():
        verb, level_info = _find_bloom_level(info["content"], bloom_data)
        info["verbe"] = verb
        info["niveau"] = level_info["niveau"] if level_info else None
        info["nom_niveau"] = level_info["nom_niveau"] if level_info else None

    return outcomes


def build_bloom_code(aa_id: str, niveau: Optional[int]) -> str:
    """Construit le code attendu sous la forme AANiveauAA11."""
    if niveau is None:
        return f"{aa_id}"
    return f"AANiveau{aa_id}{niveau}"


def generate_aa_table(classified_outcomes: Dict[str, Dict[str, object]], include_code: bool = True) -> str:
    """Génère un tableau Markdown des acquis d'apprentissage et de leur niveau Bloom."""
    headers = ["AA", "Acquis d'apprentissage", "Niveau d'approfondissement (*)"]
    if include_code:
        headers.append("Code Bloom")

    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]

    def _escape(text: str) -> str:
        return str(text).replace("|", "\\|")

    def _sort_key(key: str) -> int:
        match = re.search(r"\d+", key)
        return int(match.group()) if match else float('inf')

    for aa_id in sorted(classified_outcomes, key=_sort_key):
        info = classified_outcomes[aa_id]
        content = _escape(info.get("content", ""))
        niveau = info.get("niveau") if info.get("niveau") is not None else ""
        row = [aa_id, content, niveau]
        if include_code:
            row.append(build_bloom_code(aa_id, info.get("niveau")))
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")

    return "\n".join(lines)
'''

path = Path('app/bloom_classifier.py')
path.write_text(content, encoding='utf-8')
print('updated', path)
