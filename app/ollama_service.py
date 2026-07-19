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


import requests
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "mistral"

def ask_ollama(prompt):

    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False
    }

    response = requests.post(OLLAMA_URL, json=payload)
    response.raise_for_status()

    return response.json()["response"]
if __name__ == "__main__":

    question = """
    Explique Hadoop en cinq lignes.
    """
    reponse = ask_ollama(question)

    print(reponse)