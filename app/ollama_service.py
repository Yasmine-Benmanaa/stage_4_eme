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

import requests

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
MODEL_NAME = os.getenv("OLLAMA_MODEL", "mistral")
OLLAMA_FALLBACK_MESSAGE = (
    "Erreur Ollama : le service local n'est pas disponible. "
    "Vérifiez que Ollama est démarré et que le modèle 'mistral' existe."
)


def ask_ollama(prompt):
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
    }

    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()

        if isinstance(data, dict) and "response" in data:
            return data["response"]
        if isinstance(data, dict) and "error" in data:
            print(f"[WARN] Ollama error: {data['error']}")
            return OLLAMA_FALLBACK_MESSAGE
        return OLLAMA_FALLBACK_MESSAGE

    except requests.exceptions.RequestException as exc:
        print(f"[WARN] Ollama request failed: {exc}")
        return OLLAMA_FALLBACK_MESSAGE
    except ValueError as exc:
        print(f"[WARN] Ollama response was not valid JSON: {exc}")
        return OLLAMA_FALLBACK_MESSAGE


if __name__ == "__main__":
    question = """
    Explique Hadoop en cinq lignes.
    """
    reponse = ask_ollama(question)
    print(reponse)