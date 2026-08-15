"""
app/rag_service.py
==================
Service RAG (Retrieval-Augmented Generation) pédagogique 100% local.

Pipeline :
  1. Upload de fichiers (PDF, DOCX, PPTX, TXT, MD)
  2. Extraction du texte via document_reader.extract_text
  3. Découpe en chunks chevauchants (taille configurable)
  4. Génération d'embeddings via Ollama (nomic-embed-text)
     → fallback TF-IDF si le modèle d'embedding n'est pas disponible
  5. Stockage en mémoire dans RAGStore (par session_id)
  6. Recherche par similarité cosine pour répondre aux questions
  7. Construction du prompt RAG → réponse via qwen2.5:7b (streaming)

Aucune donnée ne sort du serveur local — tout passe par Ollama.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
import uuid
import logging
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

from .document_reader import extract_text
from .ollama_service import OLLAMA_URL, DEFAULT_MODEL

logger = logging.getLogger(__name__)

# ─── Configuration ────────────────────────────────────────────────────────────
EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "600"))      # characters per chunk
CHUNK_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "120")) # overlap between chunks
TOP_K = int(os.getenv("RAG_TOP_K", "5"))                   # chunks retrieved per query
OLLAMA_EMBED_URL = os.getenv("OLLAMA_EMBED_URL", "http://localhost:11434/api/embed")
MAX_SESSIONS = 20                                           # max concurrent sessions kept

# ─── In-memory store ─────────────────────────────────────────────────────────

class _Chunk:
    __slots__ = ("text", "source", "chunk_idx", "embedding")

    def __init__(self, text: str, source: str, chunk_idx: int):
        self.text: str = text
        self.source: str = source
        self.chunk_idx: int = chunk_idx
        self.embedding: Optional[List[float]] = None


class RAGStore:
    """Session-scoped vector store — one instance per user session."""

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.chunks: List[_Chunk] = []
        self.filenames: List[str] = []
        self.created_at: float = time.time()
        self.last_used: float = time.time()
        self._embed_available: Optional[bool] = None  # lazy check

    # ── Ingestion ─────────────────────────────────────────────────────────

    def add_file(self, filename: str, raw_bytes: bytes) -> int:
        """
        Extrait le texte d'un fichier, le découpe en chunks et génère
        les embeddings. Retourne le nombre de chunks ajoutés.
        """
        self.last_used = time.time()

        # Écriture temporaire pour extract_text (attend un chemin)
        import tempfile, shutil
        suffix = Path(filename).suffix or ".bin"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(raw_bytes)
            tmp_path = tmp.name

        try:
            text = extract_text(tmp_path)
        except Exception as exc:
            logger.warning(f"[RAG] Extraction failed for {filename}: {exc}")
            text = ""
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

        if not text or not text.strip():
            logger.warning(f"[RAG] No text extracted from {filename}")
            return 0

        new_chunks = _split_into_chunks(text, filename)
        _embed_chunks(new_chunks, self._get_embed_available())
        self.chunks.extend(new_chunks)
        if filename not in self.filenames:
            self.filenames.append(filename)

        logger.info(f"[RAG] {filename} → {len(new_chunks)} chunks (total: {len(self.chunks)})")
        return len(new_chunks)

    def _get_embed_available(self) -> bool:
        if self._embed_available is None:
            self._embed_available = _check_embed_model()
        return self._embed_available

    # ── Retrieval ─────────────────────────────────────────────────────────

    def search(self, query: str, top_k: int = TOP_K) -> List[_Chunk]:
        """Retourne les top_k chunks les plus pertinents pour la query."""
        self.last_used = time.time()
        if not self.chunks:
            return []

        use_embed = self._get_embed_available()
        query_vec = _embed_text(query) if use_embed else None

        scored: List[Tuple[float, _Chunk]] = []
        for chunk in self.chunks:
            if use_embed and query_vec and chunk.embedding:
                score = _cosine(query_vec, chunk.embedding)
            else:
                score = _bm25_score(query, chunk.text)
            scored.append((score, chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:top_k]]

    # ── Metadata ──────────────────────────────────────────────────────────

    def info(self) -> Dict:
        return {
            "session_id": self.session_id,
            "files": self.filenames,
            "chunks_count": len(self.chunks),
            "created_at": self.created_at,
            "last_used": self.last_used,
        }

    def clear(self):
        self.chunks.clear()
        self.filenames.clear()


# ─── Global session registry ─────────────────────────────────────────────────

_sessions: Dict[str, RAGStore] = {}


def get_or_create_session(session_id: Optional[str] = None) -> RAGStore:
    """Retourne ou crée une session RAG. Évicte les sessions les plus anciennes."""
    if session_id and session_id in _sessions:
        return _sessions[session_id]

    sid = session_id or str(uuid.uuid4())

    # Éviction LRU si trop de sessions
    if len(_sessions) >= MAX_SESSIONS:
        oldest = min(_sessions.values(), key=lambda s: s.last_used)
        del _sessions[oldest.session_id]

    store = RAGStore(sid)
    _sessions[sid] = store
    return store


def get_session(session_id: str) -> Optional[RAGStore]:
    return _sessions.get(session_id)


def delete_session(session_id: str) -> bool:
    if session_id in _sessions:
        del _sessions[session_id]
        return True
    return False


# ─── RAG Chat ────────────────────────────────────────────────────────────────

def rag_answer(
    store: RAGStore,
    question: str,
    model: Optional[str] = None,
    stream: bool = False,
) -> str:
    """
    Génère une réponse RAG pour la question posée :
      1. Recherche les chunks les plus pertinents
      2. Construit le prompt avec contexte
      3. Appelle Ollama (non-streaming pour l'instant)
    """
    top_chunks = store.search(question, top_k=TOP_K)

    if not top_chunks:
        lang = _detect_language(question)
        if lang == "fr":
            return "Aucun document n'est chargé dans cette session. Veuillez d'abord uploader vos fichiers."
        return "No documents are loaded in this session. Please upload your files first."

    # Construire le contexte
    context_parts: List[str] = []
    for i, chunk in enumerate(top_chunks, 1):
        context_parts.append(f"[Source {i} – {chunk.source}]\n{chunk.text.strip()}")
    context = "\n\n---\n\n".join(context_parts)

    lang = _detect_language(question)
    prompt = _build_rag_prompt(question, context, lang)

    llm_model = model or DEFAULT_MODEL
    payload = {
        "model": llm_model,
        "prompt": prompt,
        "stream": False,
        "options": {"num_predict": 350, "num_ctx": 8192, "temperature": 0.1},
    }

    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=180)
        resp.raise_for_status()
        data = resp.json()
        answer = data.get("response", "").strip()
        if not answer:
            raise ValueError("Empty response from Ollama")
        return _clean_answer(answer)
    except Exception as exc:
        logger.error(f"[RAG] LLM call failed: {exc}")
        if lang == "fr":
            return f"Erreur lors de la génération de la réponse : {exc}"
        return f"Error generating response: {exc}"


def rag_stream(
    store: RAGStore,
    question: str,
    model: Optional[str] = None,
):
    """
    Générateur de streaming SSE.
    Chaque yield est une chaîne de texte (token partiel).
    """
    top_chunks = store.search(question, top_k=TOP_K)

    if not top_chunks:
        lang = _detect_language(question)
        if lang == "fr":
            yield "Aucun document n'est chargé dans cette session. Veuillez d'abord uploader vos fichiers."
        else:
            yield "No documents are loaded in this session. Please upload your files first."
        return

    context_parts: List[str] = []
    for i, chunk in enumerate(top_chunks, 1):
        context_parts.append(f"[Source {i} – {chunk.source}]\n{chunk.text.strip()}")
    context = "\n\n---\n\n".join(context_parts)

    lang = _detect_language(question)
    prompt = _build_rag_prompt(question, context, lang)

    llm_model = model or DEFAULT_MODEL
    payload = {
        "model": llm_model,
        "prompt": prompt,
        "stream": True,
        "options": {"num_predict": 350, "num_ctx": 8192, "temperature": 0.1},
    }

    try:
        full_text = ""
        with requests.post(OLLAMA_URL, json=payload, stream=True, timeout=180) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                token = data.get("response", "")
                if token:
                    full_text += token
                if data.get("done", False):
                    break

        # Appliquer le post-traitement sur la réponse complète puis re-streamer
        cleaned = _clean_answer(full_text)
        yield cleaned

    except Exception as exc:
        logger.error(f"[RAG] Streaming failed: {exc}")
        lang = _detect_language(question)
        if lang == "fr":
            yield f"\n\n⚠️ Erreur de streaming : {exc}"
        else:
            yield f"\n\n⚠️ Streaming error: {exc}"


# ─── Predefined questions ────────────────────────────────────────────────────

PREDEFINED_QUESTIONS: Dict[str, List[Dict[str, str]]] = {
    "structure": [
        {
            "fr": "Quels sont les acquis d'apprentissage (AA) de ce module ?",
            "en": "What are the learning outcomes (LOs) of this module?",
        },
        {
            "fr": "Quel est l'objectif général du module ?",
            "en": "What is the overall objective of this module?",
        },
        {
            "fr": "Quelle est la méthode d'évaluation utilisée ?",
            "en": "What assessment method is used?",
        },
        {
            "fr": "Quels sont les prérequis du module ?",
            "en": "What are the prerequisites for this module?",
        },
        {
            "fr": "Quel est le volume horaire du module (HE, HNE, ECTS) ?",
            "en": "What is the course workload (HE, HNE, ECTS)?",
        },
        {
            "fr": "Quelles sont les références bibliographiques ?",
            "en": "What are the bibliographic references?",
        },
    ],
    "bloom": [
        {
            "fr": "Quel est le niveau Bloom le plus élevé atteint dans ce module ?",
            "en": "What is the highest Bloom level reached in this module?",
        },
        {
            "fr": "Combien d'acquis sont au niveau Créer (niveau 6) ?",
            "en": "How many learning outcomes are at the Create level (level 6)?",
        },
        {
            "fr": "La progression des niveaux Bloom est-elle cohérente ?",
            "en": "Is the progression of Bloom levels coherent?",
        },
        {
            "fr": "Quels verbes d'action Bloom sont utilisés dans les AA ?",
            "en": "What Bloom action verbs are used in the learning outcomes?",
        },
    ],
    "content": [
        {
            "fr": "Combien de chapitres/séances contient ce cours ?",
            "en": "How many chapters/sessions does this course contain?",
        },
        {
            "fr": "Quels sont les thèmes principaux abordés dans ce module ?",
            "en": "What are the main topics covered in this module?",
        },
        {
            "fr": "Quelle séance traite de quel sujet ?",
            "en": "Which session covers which subject?",
        },
        {
            "fr": "Y a-t-il des travaux pratiques prévus dans ce module ?",
            "en": "Are there any practical sessions (lab work) planned in this module?",
        },
        {
            "fr": "Qui est le responsable de ce module ?",
            "en": "Who is the coordinator of this module?",
        },
    ],
}


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _split_into_chunks(text: str, source: str) -> List[_Chunk]:
    """Découpe le texte en chunks chevauchants."""
    chunks: List[_Chunk] = []
    # Nettoyer le texte
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    if len(text) <= CHUNK_SIZE:
        chunks.append(_Chunk(text, source, 0))
        return chunks

    step = CHUNK_SIZE - CHUNK_OVERLAP
    idx = 0
    chunk_idx = 0
    while idx < len(text):
        end = min(idx + CHUNK_SIZE, len(text))
        chunk_text = text[idx:end]

        # Couper proprement sur un saut de ligne ou un espace
        if end < len(text):
            last_nl = chunk_text.rfind("\n")
            last_sp = chunk_text.rfind(" ")
            cut = last_nl if last_nl > CHUNK_SIZE * 0.6 else last_sp
            if cut > 0:
                chunk_text = chunk_text[:cut]

        chunks.append(_Chunk(chunk_text.strip(), source, chunk_idx))
        idx += step
        chunk_idx += 1

    return chunks


def _check_embed_model() -> bool:
    """Vérifie si nomic-embed-text est disponible dans Ollama."""
    try:
        resp = requests.get(
            "http://localhost:11434/api/tags", timeout=5
        )
        if resp.status_code == 200:
            models = [m.get("name", "") for m in resp.json().get("models", [])]
            available = any(EMBED_MODEL in m for m in models)
            if not available:
                logger.warning(
                    f"[RAG] Embed model '{EMBED_MODEL}' not found. "
                    "Falling back to TF-IDF keyword search. "
                    f"To enable semantic search: ollama pull {EMBED_MODEL}"
                )
            return available
    except Exception:
        pass
    return False


def _embed_text(text: str) -> Optional[List[float]]:
    """Génère l'embedding d'un texte via Ollama."""
    try:
        resp = requests.post(
            OLLAMA_EMBED_URL,
            json={"model": EMBED_MODEL, "input": text[:2048]},
            timeout=30,
        )
        if resp.status_code == 200:
            data = resp.json()
            # L'API /api/embed retourne {"embeddings": [[...]]}
            embeddings = data.get("embeddings") or data.get("embedding")
            if isinstance(embeddings, list) and len(embeddings) > 0:
                vec = embeddings[0] if isinstance(embeddings[0], list) else embeddings
                return vec if isinstance(vec, list) else None
    except Exception as exc:
        logger.debug(f"[RAG] Embed error: {exc}")
    return None


def _embed_chunks(chunks: List[_Chunk], use_embed: bool) -> None:
    """Génère les embeddings de tous les chunks (batch)."""
    if not use_embed:
        return
    for chunk in chunks:
        chunk.embedding = _embed_text(chunk.text)


def _cosine(a: List[float], b: List[float]) -> float:
    """Similarité cosine entre deux vecteurs."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _bm25_score(query: str, text: str, k1: float = 1.5, b: float = 0.75) -> float:
    """Score BM25 simplifié pour la recherche par mots-clés (fallback)."""
    query_tokens = re.findall(r"\w+", query.lower())
    text_tokens = re.findall(r"\w+", text.lower())
    if not text_tokens:
        return 0.0
    avg_len = 400  # longueur moyenne estimée
    tf: Dict[str, int] = defaultdict(int)
    for t in text_tokens:
        tf[t] += 1
    score = 0.0
    for term in set(query_tokens):
        f = tf.get(term, 0)
        idf = math.log(2)  # simplifié (corpus = 1 doc)
        numer = f * (k1 + 1)
        denom = f + k1 * (1 - b + b * len(text_tokens) / avg_len)
        score += idf * numer / denom
    return score


def _detect_language(text: str) -> str:
    """Détection de langue simple FR / EN basée sur des mots fréquents."""
    text_lower = text.lower()
    fr_markers = ["quels", "quelle", "quelles", "quel", "combien", "est-ce", "quel est",
                  "quels sont", "comment", "pourquoi", "c'est", "les", "des", "une", "dans"]
    en_markers = ["what", "which", "how many", "how", "why", "is there", "are there",
                  "does", "did", "the", "this", "module", "course"]
    fr_count = sum(1 for m in fr_markers if m in text_lower)
    en_count = sum(1 for m in en_markers if m in text_lower)
    return "fr" if fr_count >= en_count else "en"


def _clean_answer(text: str) -> str:
    """
    Post-traitement de la réponse LLM :
    - Supprime les citations de source entre crochets : [Source 1 – fichier.pdf]
    - Supprime les phrases parasites d'introduction ("Selon le document...", etc.)
    - Supprime les lignes vides en début/fin
    """
    # Retirer les balises [Source N – fichier] et [fichier.pdf]
    text = re.sub(r"\[Source\s*\d+\s*[–\-—]\s*[^\]]+\]", "", text)
    text = re.sub(r"\[[^\]]{3,80}\.(pdf|docx|pptx|txt|md)\]", "", text, flags=re.IGNORECASE)

    # Retirer les phrases d'introduction parasites
    intro_patterns = [
        r"^(Selon|D'après|D'apres|Based on|According to)\s+(?:le|la|les|le document|the document|the file|the provided)[^,\n]*[,\s]+",
        r"^(Le document|La fiche|The document|The sheet|The file)\s+(?:fourni[e]?|provided|indique|states?|shows?)[^,\n]*[,\s]+",
    ]
    for pat in intro_patterns:
        text = re.sub(pat, "", text, flags=re.IGNORECASE | re.MULTILINE)

    # Nettoyer les espaces multiples et lignes vides consécutives
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _build_rag_prompt(question: str, context: str, lang: str) -> str:
    """
    Construit le prompt RAG avec des instructions très strictes pour des réponses
    courtes, précises et directes, sans citation de source ni commentaire superflu.
    """
    if lang == "fr":
        return f"""Tu es un assistant pédagogique. Réponds à la question en te basant EXCLUSIVEMENT sur les extraits de documents fournis.

RÈGLES ABSOLUES :
1. Réponds directement à la question posée, dès la première phrase.
2. Sois concis : 2 à 5 phrases maximum, sauf si une liste est nécessaire.
3. N'écris JAMAIS les noms de fichiers, les numéros de source ni aucune référence entre crochets dans ta réponse.
4. N'explique PAS ce que tu vas faire. Ne dis pas "selon le document" ou "d'après la fiche".
5. N'ajoute PAS de définitions générales (théorie de Bloom, etc.) si elles ne sont pas demandées.
6. N'utilise PAS de formules de prudence : pas de "cependant", "il est important de noter", "il convient de préciser".
7. Si l'information n'est pas présente dans les extraits, réponds uniquement : "Cette information ne figure pas dans les documents fournis."
8. Si la réponse est une liste, utilise des tirets courts.

--- EXTRAITS ---
{context}
--- FIN DES EXTRAITS ---

Question : {question}

Réponse directe :"""
    else:
        return f"""You are a pedagogical assistant. Answer the question based EXCLUSIVELY on the document extracts provided below.

STRICT RULES:
1. Answer the question directly in the very first sentence.
2. Be concise: 2 to 5 sentences maximum, unless a list is required.
3. NEVER write file names, source numbers, or any bracketed references in your answer.
4. Do NOT explain what you are about to do. Do not say "according to the document" or "as stated in the sheet".
5. Do NOT add general definitions (Bloom's theory, etc.) unless they are specifically asked for.
6. Do NOT use hedging phrases: no "however", "it is important to note", "it should be noted".
7. If the information is not in the extracts, answer only: "This information is not available in the provided documents."
8. If the answer is a list, use short bullet points.

--- EXTRACTS ---
{context}
--- END OF EXTRACTS ---

Question: {question}

Direct answer:"""
