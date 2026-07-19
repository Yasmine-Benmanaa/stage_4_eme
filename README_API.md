# Prototype FastAPI + Frontend

## Backend

```bash
cd c:\Users\Yassmibe Belmanaa\Desktop\stage 4 eme\SmartModuleGenerator
.\.venv\Scripts\activate
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

## Frontend

Ouvrir le fichier HTML dans le navigateur :

```bash
start frontend\index.html
```

Ou servir le frontend avec Python :

```bash
cd c:\Users\Yassmibe Belmanaa\Desktop\stage 4 eme\SmartModuleGenerator
.\.venv\Scripts\python.exe -m http.server 8080
```

Puis ouvrir :

```text
http://127.0.0.1:8080/frontend/index.html
```

## Test réel

1. Lancer le backend
2. Ouvrir l’interface HTML
3. Choisir un ou plusieurs fichiers de cours
4. Cliquer sur Générer
5. Voir la réponse JSON dans la page
