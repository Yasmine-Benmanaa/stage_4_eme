"""
bloom_utils.py
==============
Module utilitaire centralisé pour le traitement de la taxonomie de Bloom :
- Extraction robuste des verbes d'action (simples et coordonnés / multi-verbes)
- Parsing des niveaux Bloom déclarés (entiers, plages 1-3, composites 1&2, 3&5, etc.)
- Découpage structuré des acquis d'apprentissage (AA simples, sous-lignes, tableaux)
- Évaluation de la cohérence Bloom avec rapport détaillé et gestion des structures ambiguës.
"""

import re
import json
import logging
import unicodedata
from pathlib import Path
from typing import Dict, List, Any, Tuple, Optional, Set

logger = logging.getLogger(__name__)

BLOOM_VERBS_FILE = Path(__file__).resolve().parent.parent / "bloom_verbs.json"

# Verbes pédagogiques généraux / vagues, mappés à leur niveau Bloom canonique
VAGUE_VERBS_MAPPING: Dict[str, Dict[str, Any]] = {
    "comprendre": {"level": 2, "level_name": "Comprendre", "is_vague": True},
    "connaitre": {"level": 1, "level_name": "Mémoriser", "is_vague": True},
    "connaître": {"level": 1, "level_name": "Mémoriser", "is_vague": True},
    "savoir": {"level": 1, "level_name": "Mémoriser", "is_vague": True},
    "etudier": {"level": 2, "level_name": "Comprendre", "is_vague": True},
    "étudier": {"level": 2, "level_name": "Comprendre", "is_vague": True},
    "voir": {"level": 1, "level_name": "Mémoriser", "is_vague": True},
    "aborder": {"level": 2, "level_name": "Comprendre", "is_vague": True},
    "sensibiliser": {"level": 2, "level_name": "Comprendre", "is_vague": True},
}

# Verbes polyvalents ou dépendants du contexte avec leurs niveaux plausibles
AMBIGUOUS_VERBS_MAPPING: Dict[str, Dict[str, Any]] = {
    "utiliser": {"levels": {2, 3}, "primary_level": 3, "level_name": "Appliquer / Comprendre"},
    "manipuler": {"levels": {3, 4}, "primary_level": 3, "level_name": "Appliquer / Analyser"},
    "caracteriser": {"levels": {2, 4}, "primary_level": 4, "level_name": "Comprendre / Analyser"},
    "caractériser": {"levels": {2, 4}, "primary_level": 4, "level_name": "Comprendre / Analyser"},
    "etudier": {"levels": {1, 2, 4}, "primary_level": 2, "level_name": "Comprendre / Mémoriser"},
    "étudier": {"levels": {1, 2, 4}, "primary_level": 2, "level_name": "Comprendre / Mémoriser"},
    "developper": {"levels": {3, 6}, "primary_level": 6, "level_name": "Créer / Appliquer"},
    "développer": {"levels": {3, 6}, "primary_level": 6, "level_name": "Créer / Appliquer"},
    "exploiter": {"levels": {2, 3, 4}, "primary_level": 3, "level_name": "Appliquer / Comprendre"},
    "modeliser": {"levels": {3, 4, 6}, "primary_level": 4, "level_name": "Analyser / Appliquer / Créer"},
    "modéliser": {"levels": {3, 4, 6}, "primary_level": 4, "level_name": "Analyser / Appliquer / Créer"},
    "traiter": {"levels": {2, 3}, "primary_level": 3, "level_name": "Appliquer / Comprendre"},
    "choisir": {"levels": {2, 4, 5}, "primary_level": 5, "level_name": "Évaluer / Analyser"},
    "appliquer": {"levels": {2, 3}, "primary_level": 3, "level_name": "Appliquer / Comprendre"},
    "structurer": {"levels": {4, 6}, "primary_level": 4, "level_name": "Analyser / Créer"},
    "interpreter": {"levels": {2, 4}, "primary_level": 4, "level_name": "Analyser / Comprendre"},
    "interpréter": {"levels": {2, 4}, "primary_level": 4, "level_name": "Analyser / Comprendre"},
    "identifier": {"levels": {1, 2, 4}, "primary_level": 1, "level_name": "Mémoriser / Comprendre"},
    "resoudre": {"levels": {3, 4}, "primary_level": 3, "level_name": "Appliquer / Analyser"},
    "résoudre": {"levels": {3, 4}, "primary_level": 3, "level_name": "Appliquer / Analyser"},
    "adapter": {"levels": {3, 6}, "primary_level": 3, "level_name": "Appliquer / Créer"},
    "initier": {"levels": {1, 2}, "primary_level": 1, "level_name": "Mémoriser / Comprendre"},
    "s'initier": {"levels": {1, 2}, "primary_level": 1, "level_name": "Mémoriser / Comprendre"},
    "s initier": {"levels": {1, 2}, "primary_level": 1, "level_name": "Mémoriser / Comprendre"},
    "s'adapter": {"levels": {3, 6}, "primary_level": 3, "level_name": "Appliquer / Créer"},
    "s adapter": {"levels": {3, 6}, "primary_level": 3, "level_name": "Appliquer / Créer"},
}

COORDINATION_WORDS = {"et", "ou", "ainsi", "que", "qu", "puis", "via"}
STOP_WORDS_NOUNS = {
    "le", "la", "les", "un", "une", "des", "du", "de", "d", "au", "aux", "en",
    "dans", "sur", "pour", "par", "avec", "ce", "cette", "ces", "son", "sa", "ses",
    "leur", "leurs", "plusieurs", "tout", "tous", "toute", "toutes", "chaque"
}


def _normalize_text(text: str) -> str:
    """Normalise un texte pour comparer des verbes Bloom sans se soucier des accents."""
    normalized = unicodedata.normalize("NFKD", text.lower())
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    ascii_text = re.sub(r"[^\w\s]", " ", ascii_text)
    return re.sub(r"\s+", " ", ascii_text).strip()


def _load_bloom_glossary() -> Dict[str, Dict[str, Any]]:
    """Charge le glossaire Bloom avec mapping verbe -> niveau (1 à 6)."""
    glossary: Dict[str, Dict[str, Any]] = {}

    for verb, info in VAGUE_VERBS_MAPPING.items():
        glossary[_normalize_text(verb)] = info

    if BLOOM_VERBS_FILE.exists():
        try:
            with BLOOM_VERBS_FILE.open("r", encoding="utf-8") as f:
                raw_data = json.load(f)
                for lvl_str, data in raw_data.items():
                    lvl_int = int(lvl_str)
                    lvl_name = data.get("niveau", f"Niveau {lvl_int}")
                    for verb in data.get("verbes", []):
                        norm_v = _normalize_text(verb)
                        glossary[norm_v] = {
                            "level": lvl_int,
                            "level_name": lvl_name,
                            "is_vague": False,
                        }
        except Exception as e:
            logger.warning(f"Erreur lors du chargement de bloom_verbs.json: {e}")

    return glossary


BLOOM_GLOSSARY = _load_bloom_glossary()

# Préfixes d'élision qui introduisent un groupe NOMINAL (article élidé), pas un verbe
_ARTICLE_ELISION_PREFIXES = {"l", "d", "n", "j", "c", "m", "qu"}
# Préfixes de verbes réflexifs légitimes
_REFLEXIVE_PREFIXES = {"s", "se"}


def extract_action_verbs(text: str) -> List[Tuple[str, str, str]]:
    """
    Extrait TOUS les verbes d'action initiaux (simples ou coordonnés comme 'Expliquer et Manipuler').
    Seuls les vrais marqueurs de coordination ('et', 'puis', virgule suivie d'un verbe)
    déclenchent l'extraction d'un verbe supplémentaire.
    Un article élidé (l', d', n'...) introduit un groupe nominal et stoppe l'extraction.
    Returns a list of tuples: (raw_verb, norm_core_verb, norm_full_verb)
    """
    clean = text.strip()
    clean = re.sub(r"^[-*•\d\.\s]+", "", clean)
    clean = re.sub(r"^(?:AA\d+|\d+)\s*[:\-\|]?\s*", "", clean, flags=re.IGNORECASE)

    # Tokenise sur espaces, virgules et conjonctions de coordination
    tokens = re.split(r"(\s+|,|\bet\b|\bou\b|\bpuis\b|\bainsi qu['']?\b)", clean, flags=re.IGNORECASE)

    verbs: List[Tuple[str, str, str]] = []
    seen_norm: Set[str] = set()

    for token in tokens:
        t_clean = token.strip()
        if not t_clean:
            continue

        norm_t = _normalize_text(t_clean)
        if norm_t in COORDINATION_WORDS or norm_t in {",", "et", "ou", "puis"}:
            continue

        # Stop sur un article/pronom plein (non élidé) après au moins un verbe
        if norm_t in STOP_WORDS_NOUNS and verbs:
            break

        # Tenter d'extraire le préfixe + noyau du verbe
        # Accepte : s', se, d', de — mais PAS l', n', j', c', m', qu' (articles élidés → groupe nominal)
        match = re.match(
            r"^(?:(s['']|se\s+|d['']|de\s+))?([a-zA-ZÀ-ÿ]+)",
            t_clean,
            re.IGNORECASE
        )
        if not match:
            if verbs:
                break
            continue

        prefix_raw = match.group(1) or ""
        core = match.group(2)

        # Détecter un article élidé : l', n', j', c', m', qu' → groupe nominal → arrêt
        prefix_letter = prefix_raw.rstrip("' ").lower() if prefix_raw else ""
        if prefix_letter in _ARTICLE_ELISION_PREFIXES and verbs:
            break
        # Si l'article élidé est en tête de phrase (pas encore de verbe), c'est aussi un nom propre ou un GN → skip
        if prefix_letter in _ARTICLE_ELISION_PREFIXES and not verbs:
            break

        raw = f"{prefix_raw}{core}"
        norm_core = _normalize_text(core)
        norm_full = _normalize_text(raw)

        # Verbe connu dans le glossaire ou verbe à désinence infinitive
        is_known_verb = (
            norm_core in BLOOM_GLOSSARY
            or norm_full in BLOOM_GLOSSARY
            or norm_core in AMBIGUOUS_VERBS_MAPPING
            or norm_full in AMBIGUOUS_VERBS_MAPPING
            or norm_core in VAGUE_VERBS_MAPPING
        )

        is_infinitive = len(norm_core) > 3 and (
            norm_core.endswith("er")
            or norm_core.endswith("ir")
            or norm_core.endswith("re")
            or norm_core.endswith("iser")
            or norm_core.endswith("ficier")
        )

        if is_known_verb or is_infinitive:
            if norm_core not in seen_norm:
                seen_norm.add(norm_core)
                verbs.append((raw, norm_core, norm_full))
        else:
            if verbs:
                # Mot non-verbe après au moins un verbe → arrêt
                break

    return verbs


def parse_declared_levels(level_val: Any, text: str = "") -> List[int]:
    """
    Extrait la liste de TOUS les niveaux de Bloom déclarés (singuliers, composites '1&2', '3&5', plages '1-3').
    """
    found_levels: Set[int] = set()

    if isinstance(level_val, int) and 1 <= level_val <= 6:
        found_levels.add(level_val)
    elif level_val is not None:
        str_val = str(level_val)
        # Plages "1-3", "1 à 3"
        range_match = re.search(r"\b([1-6])\s*(?:-|à|to)\s*([1-6])\b", str_val, re.IGNORECASE)
        if range_match:
            s_i, e_i = int(range_match.group(1)), int(range_match.group(2))
            if s_i <= e_i:
                found_levels.update(range(s_i, e_i + 1))
        else:
            for d in re.findall(r"[1-6]", str_val):
                found_levels.add(int(d))

    if text:
        # 1. Plages explicites "1-3", "1 à 3" dans le texte
        range_matches = re.findall(r"\b([1-6])\s*(?:-|à|to)\s*([1-6])\b", text, re.IGNORECASE)
        for r_start, r_end in range_matches:
            s_i, e_i = int(r_start), int(r_end)
            if s_i <= e_i:
                found_levels.update(range(s_i, e_i + 1))

        # 2. Composites "Niveau 1&2", "Bloom 3&5", "3 et 4"
        matches = re.findall(r"(?:Niveau|Bloom|\b)\s*([1-6](?:\s*(?:[\&\,\-/]|et|à)\s*[1-6])+)\b", text, re.IGNORECASE)
        for match in matches:
            for d in re.findall(r"[1-6]", match):
                found_levels.add(int(d))

        # 3. Paires "3&5", "1,2", "3 et 4"
        pair_matches = re.findall(r"\b([1-6])\s*(?:[\&\,\-/]|et|à)\s*([1-6])\b", text, re.IGNORECASE)
        for p1, p2 in pair_matches:
            found_levels.add(int(p1))
            found_levels.add(int(p2))

        # 4. Formats "(Niveau X)" ou "| X |" en fin de ligne ou entre parenthèses
        parenthesis_levels = re.findall(r"\((?:Niveau|Bloom\s*:\s*Niveau|Bloom)?\s*([1-6])\)", text, re.IGNORECASE)
        for pl in parenthesis_levels:
            found_levels.add(int(pl))

    return sorted(list(found_levels))


BLOOM_LEVEL_NAMES = {
    "memoriser", "mémoriser", "remember", "se souvenir",
    "comprendre", "understand",
    "appliquer", "apply",
    "analyser", "analyze", "analyse",
    "evaluer", "évaluer", "evaluate",
    "creer", "créer", "create"
}


def is_bloom_legend_line(line: str) -> bool:
    """
    Détecte structurellement une ligne de légende Bloom (ex: '* : (1 : Mémoriser, 2 : Comprendre...)').
    Reconnaît la densité de paires (chiffre + nom de niveau Bloom) sur une seule ligne.
    """
    if not line or len(line.strip()) < 5:
        return False

    clean = _normalize_text(line)
    matches = re.findall(r"\b([1-6])\s*[:=\-–\)\s]\s*([a-zÀ-ÿ]+)\b", clean, re.IGNORECASE)
    count = sum(1 for _, name in matches if name.lower() in BLOOM_LEVEL_NAMES)
    if count >= 2:
        return True

    if re.search(r"^\s*[\*\(\[\{]*\s*(?:l[eé]gende|bloom|\*)\s*[:\-\)]?\s*\(?\s*1\s*[:=\-–\)]", line, re.IGNORECASE):
        return True

    return False


SECTION_END_RE = re.compile(
    r"(?:"
    r"^[-=_*]{3,}\s*$|"
    r"^#+\s+|"
    r"^(?:Contenu\s+détaillé|Contenu\s+du\s+cours|Programme\s+détaillé|Plan\s+du\s+cours|Contenu|Programme|Déroulement)\b|"
    r"^(?:Chapitre|Séance|Session|Atelier|Module)\b|"
    r"^(?:Modalités\s+d['’]évaluation|Évaluation|Evaluation|Critères\s+d['’]évaluation|Tableau\s+d['’]évaluation)\b|"
    r"^(?:Références|References|Bibliographie|Ouvrages|Sources)\b|"
    r"^(?:Situation\(s\)\s+d['’]apprentissage|Rendu\(s\)|Durée)\b|"
    r"^\[?\s*Page\s*\d+\s*\]?"
    r")",
    re.IGNORECASE
)


KNOWN_TECH_WHITELIST = {
    "hadoop", "spark", "hive", "hue", "hdfs", "pyspark", "mapreduce", "yarn",
    "pig", "mahout", "flume", "sqoop", "kafka", "zookeeper", "storm", "flink",
    "mongodb", "nosql", "neo4j", "cassandra", "redis", "couchdb", "hbase",
    "sql", "mysql", "postgresql", "oracle", "sqlite", "mariadb", "rdbms",
    "python", "java", "scala", "c++", "javascript", "typescript", "php", "ruby",
    "docker", "kubernetes", "ansible", "terraform", "aws", "azure", "gcp",
    "rest", "soap", "graphql", "api", "json", "xml", "yaml", "html", "css",
    "tcp", "ip", "udp", "http", "https", "ssh", "ssl", "tls", "vpn", "dns",
    "ids", "ips", "siem", "iam", "sso", "mfa", "rbac", "abac", "owasp", "cve",
    "html5", "ipv4", "ipv6"
}


def is_technical_term_or_proper_noun(word: str) -> bool:
    """
    Vérifie si un mot est un nom propre, un acronyme technique ou un terme technologique.
    Motifs reconnus :
    - Majuscule interne / CamelCase / PascalCase (ex: MongoDB, JavaScript, PostgreSQL, PySpark, NoSQL)
    - Entièrement en majuscules de >= 2 lettres (ex: HDFS, SQL, API, VPN, IDS, IPS, RDBMS, TCP)
    - Contient des chiffres ou caractères techniques (ex: TCP/IP, IPv4, HTML5, C++)
    - Appartient à la liste blanche technologique
    """
    clean_w = word.strip(".,;:!?()[]{}'\"")
    if not clean_w:
        return False

    # 1. Majuscule interne / CamelCase / PascalCase (ex: MongoDB, JavaScript, PySpark, NoSQL)
    if len(clean_w) > 1 and any(c.isupper() for c in clean_w[1:]):
        return True

    # 2. Entièrement en majuscules de 2+ lettres (ex: HDFS, SQL, API, VPN, IDS)
    if len(clean_w) >= 2 and clean_w.isupper():
        return True

    # 3. Chiffres ou caractères techniques (ex: TCP/IP, IPv4, HTML5, C++)
    if re.search(r"[/+\d]", clean_w) and any(c.isalpha() for c in clean_w):
        return True

    # 4. Liste blanche technologique
    if _normalize_text(clean_w) in KNOWN_TECH_WHITELIST:
        return True

    return False


TOOL_WORDS_TRUNCATION_RE = re.compile(
    r"\b(?:de|d['’]|à|en|pour|sur|avec|dans|par|vers|chez|sous|au|aux|du|le|la|les|un|une|des|et|ou|mais|donc|car|ni|que|qui)\s*[\.\:\,\;\-\s]*$",
    re.IGNORECASE
)


def is_aa_truncated(text: str) -> bool:
    """
    Détermine si un acquis d'apprentissage (AA) est réellement tronqué.
    Seules les fins de phrase se terminant par un mot-outil incomplet (préposition, article, conjonction)
    ou des points de suspension sont considérées comme tronquées.
    Un AA se terminant par un terme technique, acronyme ou nom propre n'est JAMAIS tronqué.
    """
    clean = text.strip()
    if not clean:
        return False

    if clean.endswith("...") or clean.endswith("…"):
        return True

    if len(clean) < 15:
        return True

    # Parenthèse non fermée en fin de texte (ex: "(volume...", "(clé/valeur.")
    if re.search(r"\([^)]*[\.\s]*$", clean) and not clean.endswith(")"):
        return True

    # Extraire le dernier mot de la phrase
    last_word_match = re.search(r"([A-Za-zÀ-ÿ0-9_\+\/\-]+)[\.\s]*$", clean)
    if last_word_match:
        last_word = last_word_match.group(1)
        if is_technical_term_or_proper_noun(last_word):
            return False

    # Mot-outil en fin de phrase (préposition, article, conjonction)
    if TOOL_WORDS_TRUNCATION_RE.search(clean):
        return True

    # Mot de 1 ou 2 lettres en minuscules suivi d'un point
    if re.search(r"\b[a-zÀ-ÿ]{1,2}\.\s*$", clean):
        return True

    return False


LEVEL_ONLY_LINE_RE = re.compile(
    r"^(?:Niveau|Bloom|Level)?\s*[:=\-–\s]*\(?\s*([1-6](?:\s*[\&\,\-/]\s*[1-6])*)\s*\)?\s*$",
    re.IGNORECASE
)
BULLET_LINE_RE = re.compile(r"^\s*(?:[-*•]|\d+[\)\.])\s+")


def _process_aa_block(aa_id: str, clean_lines: List[str], is_overlong: bool) -> List[Dict[str, Any]]:
    """
    Traite les lignes réassemblées d'un bloc d'AA.
    Concatène intégralement les phrases d'AA réparties sur plusieurs lignes physiques (Problème 1),
    ou sépare en sous-items uniquement si des puces/numérotations explicites sont présentes.
    """
    units = []

    text_lines = []
    block_levels = set()

    for line in clean_lines:
        lvl_match = LEVEL_ONLY_LINE_RE.match(line)
        if lvl_match:
            for d in re.findall(r"[1-6]", lvl_match.group(1)):
                block_levels.add(int(d))
        else:
            text_lines.append(line)

    if not text_lines:
        return units

    has_explicit_bullets = any(BULLET_LINE_RE.match(l) for l in text_lines)

    if has_explicit_bullets:
        current_sub_lines = []
        sub_blocks = []

        for line in text_lines:
            if BULLET_LINE_RE.match(line) and current_sub_lines:
                sub_blocks.append(" ".join(current_sub_lines))
                current_sub_lines = [re.sub(r"^\s*(?:[-*•]|\d+[\)\.])\s+", "", line).strip()]
            else:
                clean_l = re.sub(r"^\s*(?:[-*•]|\d+[\)\.])\s+", "", line).strip()
                current_sub_lines.append(clean_l)

        if current_sub_lines:
            sub_blocks.append(" ".join(current_sub_lines))

        for idx, sub_txt in enumerate(sub_blocks, 1):
            sub_id = f"{aa_id}.{idx}" if len(sub_blocks) > 1 else aa_id
            declared_lvls = parse_declared_levels(None, sub_txt)
            if not declared_lvls and block_levels:
                declared_lvls = sorted(list(block_levels))

            first_decl = declared_lvls[0] if declared_lvls else None
            units.append({
                "id": aa_id,
                "sub_id": sub_id,
                "text": sub_txt,
                "declared_level": first_decl,
                "declared_levels": declared_lvls,
                "is_ambiguous": is_overlong
            })
    else:
        full_text = " ".join(text_lines)
        declared_lvls = parse_declared_levels(None, full_text)
        if not declared_lvls and block_levels:
            declared_lvls = sorted(list(block_levels))

        first_decl = declared_lvls[0] if declared_lvls else None

        is_amb = is_overlong
        digits_in_text = re.findall(r"\b\d+\b", full_text)
        if len(digits_in_text) > 3 and not declared_lvls:
            is_amb = True

        units.append({
            "id": aa_id,
            "sub_id": aa_id,
            "text": full_text,
            "declared_level": first_decl,
            "declared_levels": declared_lvls,
            "is_ambiguous": is_amb
        })

    return units


# Regex d'en-tête de la section AA (casse et espaces flexibles, avec ou sans ':')
_AA_SECTION_HEADER_RE = re.compile(
    r"acquis\s+d['']apprentissage\s*:?",
    re.IGNORECASE
)

# Marqueurs de FIN de section AA (Evaluation, Matrice, Contenu, Chapitre, etc.)
_AA_SECTION_END_RE = re.compile(
    r"(?:"
    r"^(?:Contenu\s+détaillé|Contenu\s+du\s+cours|Programme\s+détaillé|Plan\s+du\s+cours|Contenu|Programme|Déroulement)\b|"
    r"^(?:Chapitre|Séance|Session|Atelier|Module|Prosit)\s*\d|"
    r"^(?:Modalités\s+d['']évaluation|Évaluation|Evaluation|Critères\s+d['']évaluation|Tableau\s+d['']évaluation|Grille\s+d['']évaluation)\b|"
    r"^(?:Matrice\s+de\s+compétences|Matrice\s+des\s+compétences)\b|"
    r"^(?:Références|References|Bibliographie|Ouvrages|Sources)\b|"
    r"^[-=_*]{3,}\s*$|"
    r"^#+\s+"
    r")",
    re.IGNORECASE | re.MULTILINE
)


def _isolate_aa_section(text: str) -> str:
    """
    Extrait strictement le texte de la section 'Acquis d'apprentissage'.
    Commence à l'en-tête et s'arrête avant les sections postérieures
    (Contenu détaillé, Evaluation, Matrice de compétences, Chapitre 1, etc.).
    Si l'en-tête est absent, retourne le texte complet (comportement de secours).
    """
    header_match = _AA_SECTION_HEADER_RE.search(text)
    if not header_match:
        return text  # Fallback : pas d'en-tête trouvé

    start_pos = header_match.start()
    section_text = text[start_pos:]

    # Trouver la première ligne marquant la fin de la section AA
    end_pos = len(section_text)
    for line_match in re.finditer(r"^.+$", section_text, re.MULTILINE):
        line = line_match.group(0).strip()
        if not line:
            continue
        # Ignorer la première ligne (l'en-tête lui-même)
        if line_match.start() == 0:
            continue
        if is_bloom_legend_line(line) or _AA_SECTION_END_RE.match(line):
            end_pos = line_match.start()
            break

    return section_text[:end_pos]


def parse_aa_units(text: str) -> List[Dict[str, Any]]:
    """
    Extrait les acquis d'apprentissage du document sous forme d'unités indépendantes.
    Phase 0 : pré-isolation stricte de la section AA (Bugs 2, 3, 9).
    Gère :
    - (a) 1 AA = 1 ligne simple
    - (b) AA multi-lignes concaténées intégralement
    - (c) 1 AA = plusieurs sous-lignes numérotées/puces avec leurs propres niveaux déclarés
    - (e) Détection des structures ambiguës (is_ambiguous=True)
    """
    # Phase 0 : isoler strictement la section AA avant toute autre extraction
    text = _isolate_aa_section(text)

    units: List[Dict[str, Any]] = []

    # Strategy 1: Recherche par lignes de tableaux Markdown "| AA1 | ... | 3 |"
    table_rows = re.findall(r"\|\s*(AA\d+)\s*\|\s*(.+?)\s*\|\s*([1-6]|\d(?:\s*[\&\,\-/]\s*\d)+|—|-)?\s*\|", text, re.IGNORECASE)
    if table_rows:
        id_counts: Dict[str, int] = {}
        for code, content, level_str in table_rows:
            aa_id = code.upper()
            id_counts[aa_id] = id_counts.get(aa_id, 0) + 1
            sub_id = f"{aa_id}.{id_counts[aa_id]}" if id_counts[aa_id] > 1 else aa_id
            
            clean_content = content.strip()
            declared_lvls = parse_declared_levels(level_str, clean_content)
            first_decl = declared_lvls[0] if declared_lvls else None

            units.append({
                "id": aa_id,
                "sub_id": sub_id,
                "text": clean_content,
                "declared_level": first_decl,
                "declared_levels": declared_lvls,
                "is_ambiguous": False
            })
        return units

    # Strategy 2: Bloc par bloc AA (AA1, AA2...)
    pattern = re.compile(
        r"(AA\d+)\s*[:\-\|]?\s*(.+?)(?=(?:AA\d+|\n\s*[-=_*]{3,}|\n\s*#+|\n\s*(?:Contenu|Chapitre|Séance|Session|Atelier|Modalités|Évaluation|Evaluation|Références|Bibliographie|Situation|Rendu|\[?\s*Page\s*\d+)\b|\Z))",
        re.DOTALL | re.IGNORECASE
    )
    matches = list(pattern.finditer(text))

    if matches:
        for m in matches:
            aa_id = m.group(1).upper()
            raw_block = m.group(2).strip()

            clean_lines = []
            for line in raw_block.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                if is_bloom_legend_line(stripped) or SECTION_END_RE.search(stripped):
                    break
                clean_lines.append(stripped)

            if not clean_lines:
                continue

            raw_block = "\n".join(clean_lines)

            block_words = raw_block.split()
            is_overlong = len(block_words) > 150
            if is_overlong:
                raw_block = " ".join(block_words[:150])

            block_units = _process_aa_block(aa_id, clean_lines, is_overlong)
            units.extend(block_units)

        return units

    # Fallback Strategy 3: Recherche d'une section "Acquis d'apprentissage"
    aa_sec = re.search(r"(?:Acquis d'apprentissage|Objectifs spécifiques|AA)\s*[:\n](.+?)(?=\n\s*\n#+|\n[A-Z][a-z]+ :|\Z)", text, re.DOTALL | re.IGNORECASE)
    if aa_sec:
        lines = [l.strip() for l in aa_sec.group(1).splitlines() if l.strip()]
        for idx, line in enumerate(lines, 1):
            clean_line = re.sub(r"^[-*•\d\.\s]+", "", line).strip()
            if len(clean_line) > 10:
                declared_lvls = parse_declared_levels(None, clean_line)
                first_decl = declared_lvls[0] if declared_lvls else None
                units.append({
                    "id": f"AA{idx}",
                    "sub_id": f"AA{idx}",
                    "text": clean_line,
                    "declared_level": first_decl,
                    "declared_levels": declared_lvls,
                    "is_ambiguous": False
                })

    return units


def evaluate_bloom_coherence(unit: Dict[str, Any]) -> Dict[str, Any]:
    """
    Évalue la cohérence d'une unité d'AA (ou sous-ligne) par rapport à ses niveaux Bloom déclarés.
    Retourne un dictionnaire structuré d'évaluation :
    {
      "status": "COHERENT" | "PARTIALLY_COHERENT" | "INCOHERENT" | "AMBIGUOUS" | "UNCHECKED",
      "severity": "HIGH" | "MEDIUM" | "LOW" | None,
      "details": str,
      "verbs_analysis": List[Dict[str, Any]]
    }
    """
    aa_id = unit.get("sub_id") or unit.get("id", "AA")
    aa_text = unit.get("text", "")
    declared_lvls = unit.get("declared_levels") or []

    if unit.get("is_ambiguous"):
        return {
            "status": "AMBIGUOUS",
            "severity": "LOW",
            "details": f"Structure d'AA ambiguë pour {aa_id} : mise en page complexe ou niveaux non attribuables avec certitude. Vérification manuelle recommandée.",
            "verbs_analysis": []
        }

    verbs = extract_action_verbs(aa_text)
    if not verbs:
        return {
            "status": "UNCHECKED",
            "severity": "LOW",
            "details": f"Impossible d'extraire le verbe d'action initial dans {aa_id}.",
            "verbs_analysis": []
        }

    verbs_analysis = []
    coherent_verbs = []
    incoherent_verbs = []

    for raw_v, norm_core, norm_full in verbs:
        amb_info = AMBIGUOUS_VERBS_MAPPING.get(norm_core) or AMBIGUOUS_VERBS_MAPPING.get(norm_full)
        bloom_info = BLOOM_GLOSSARY.get(norm_core) or BLOOM_GLOSSARY.get(norm_full)

        if amb_info:
            plausible_levels = amb_info["levels"]
            is_match = bool(set(declared_lvls) & plausible_levels) if declared_lvls else True
            verb_data = {
                "verb": raw_v,
                "is_ambiguous": True,
                "plausible_levels": list(plausible_levels),
                "is_coherent": is_match
            }
            verbs_analysis.append(verb_data)
            if is_match:
                coherent_verbs.append(f"verbe '{raw_v}' cohérent (niveaux plausibles {sorted(list(plausible_levels))})")
            else:
                incoherent_verbs.append(f"verbe '{raw_v}' (niveaux {sorted(list(plausible_levels))})")

        elif bloom_info:
            detected_lvl = bloom_info["level"]
            lvl_name = bloom_info["level_name"]
            is_match = (detected_lvl in declared_lvls) if declared_lvls else True
            verb_data = {
                "verb": raw_v,
                "level": detected_lvl,
                "level_name": lvl_name,
                "is_coherent": is_match
            }
            verbs_analysis.append(verb_data)
            if is_match:
                coherent_verbs.append(f"verbe '{raw_v}' cohérent (niveau {detected_lvl} - {lvl_name})")
            else:
                incoherent_verbs.append(f"verbe '{raw_v}' (niveau {detected_lvl} - {lvl_name})")
        else:
            verbs_analysis.append({
                "verb": raw_v,
                "unrecognized": True,
                "is_coherent": True
            })
            coherent_verbs.append(f"verbe '{raw_v}' non répertorié")

    # Si aucun niveau n'était déclaré dans l'AA
    if not declared_lvls:
        return {
            "status": "UNCHECKED",
            "severity": None,
            "details": f"{aa_id} : aucun niveau Bloom déclaré à comparer.",
            "verbs_analysis": verbs_analysis
        }

    # Décision globale sur l'unité (Cas b : cohérent si AU MOINS UN verbe matche)
    any_coherent = any(va.get("is_coherent") for va in verbs_analysis)
    all_coherent = all(va.get("is_coherent") for va in verbs_analysis)

    if all_coherent:
        return {
            "status": "COHERENT",
            "severity": None,
            "details": f"{aa_id} : tous les verbes ({', '.join(coherent_verbs)}) sont cohérents avec le niveau déclaré {declared_lvls}.",
            "verbs_analysis": verbs_analysis
        }

    if any_coherent:
        # AU MOINS UN verbe est cohérent -> PARTIALLY_COHERENT (considéré valide sans faute HIGH)
        details_msg = f"{aa_id} : " + ", ".join(coherent_verbs)
        if incoherent_verbs:
            details_msg += f" ; non ajusté pour : {', '.join(incoherent_verbs)}"
        return {
            "status": "PARTIALLY_COHERENT",
            "severity": "LOW",  # Alerte informative LOW au lieu d'une erreur HIGH globale
            "details": details_msg,
            "verbs_analysis": verbs_analysis
        }

    # AUCUN verbe ne matche le niveau déclaré -> INCOHERENT (HIGH)
    return {
        "status": "INCOHERENT",
        "severity": "HIGH",
        "details": f"Incohérence Bloom avérée dans {aa_id} : aucun des verbes ({', '.join(incoherent_verbs)}) ne correspond au niveau declared {declared_lvls}.",
        "verbs_analysis": verbs_analysis
    }
