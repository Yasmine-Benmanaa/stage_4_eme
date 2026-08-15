#import requests

#def ask_ollama(prompt):
   # url = "http://localhost:11434/api/generate"
   # data = {
      #  "model": "mistral",
     #   "prompt": prompt,
      #  "stream": False
   # }
   # response = requests.post(url, json=data)
    #if response.status_code == 200:
      #  result = response.json()
       # return result["response"]
    #else:
     #   return "Erreur Ollama"

#if __name__ == "__main__":

   # prompt = """
   # Explique le rôle de Hadoop dans le Big Data.
   # Donne une réponse courte pour un cours universitaire.
    #"""
   # answer = ask_ollama(prompt)
   # print("Réponse du modèle :")
   # print(answer)


import os
import time
import logging
import requests

logger = logging.getLogger(__name__)

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_FALLBACK_MESSAGE = (
    "Erreur Ollama : le service local n'est pas disponible. "
    "Vérifiez que Ollama est démarré et que le modèle existe."
)


def calculate_num_ctx(prompt_text: str, max_predict: int = 512) -> int:
    """
    Calcule la taille de fenêtre de contexte (num_ctx) nécessaire de manière stable (4096 par défaut),
    afin de conserver l'allocation VRAM et le cache de contexte Ollama entre les appels séquentiels.
    """
    estimated_prompt_tokens = len(prompt_text) // 3
    needed_tokens = estimated_prompt_tokens + max_predict + 512
    if needed_tokens <= 4096:
        return 4096
    elif needed_tokens <= 8192:
        return 8192
    else:
        return 16384


def ask_ollama(prompt, model_name=None, timeout=180, options=None, keep_alive=None):
    model = model_name or DEFAULT_MODEL
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
    }
    if options is not None:
        payload["options"] = options
    if keep_alive is not None:
        payload["keep_alive"] = keep_alive

    t0 = time.perf_counter()
    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=timeout)
        response.raise_for_status()
        data = response.json()

        elapsed = time.perf_counter() - t0
        logger.info(f"[PERF] [OLLAMA] Model={model} | Duration={elapsed:.3f}s")
        print(f"   [PERF LLM] Modèle={model} | Temps={elapsed:.3f}s")

        if isinstance(data, dict) and "response" in data:
            return data["response"]
        if isinstance(data, dict) and "error" in data:
            print(f"[WARN] Ollama error: {data['error']}")
            return OLLAMA_FALLBACK_MESSAGE
        return OLLAMA_FALLBACK_MESSAGE

    except requests.exceptions.RequestException as exc:
        elapsed = time.perf_counter() - t0
        logger.warning(f"[WARN] Ollama request failed after {elapsed:.3f}s: {exc}")
        print(f"[WARN] Ollama request failed after {elapsed:.3f}s: {exc}")
        return OLLAMA_FALLBACK_MESSAGE
    except ValueError as exc:
        elapsed = time.perf_counter() - t0
        logger.warning(f"[WARN] Ollama response was not valid JSON after {elapsed:.3f}s: {exc}")
        print(f"[WARN] Ollama response was not valid JSON after {elapsed:.3f}s: {exc}")
        return OLLAMA_FALLBACK_MESSAGE


if __name__ == "__main__":
    question = """
    Explique Hadoop en cinq lignes.
    """
    reponse = ask_ollama(question, model_name="qwen2.5:7b")
    print(reponse)