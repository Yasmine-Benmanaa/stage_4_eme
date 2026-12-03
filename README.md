## SmartModuleGenerator

> Stage à **ESPRIT-TECH, Tunisie** (07/2026 - 08/2026)

POC de plateforme web intelligente pour la génération et l'audit de fiches modules, avec des LLM hébergés localement via **Ollama**.

### Fonctionnalités

- **Génération automatique de fiches modules** selon la taxonomie de Bloom
- **Traduction de cours** FR → EN
- **Audit de fiches** : détection des manques et incohérences
- **Comparaison de modèles** (Mistral 7B vs Qwen2.5:7B)
- **Assistant conversationnel RAG** basé sur les documents de référence
- **Tests de qualité** : prompts, modèles, critères de validation et limites

### Technologies

| Partie | Outils |
|---|---|
| Backend | Python, FastAPI |
| Frontend | Angular |
| LLM | Ollama, Mistral 7B, Qwen2.5:7B |

### Installation

```bash
# Modèles
ollama pull mistral:7b
ollama pull qwen2.5:7b

# Backend
cd backend
pip install -r requirements.txt
uvicorn main:app --reload

# Frontend
cd frontend
npm install
ng serve
```

Backend : http://localhost:8000 (documentation : `/docs`)
Frontend : http://localhost:4200

### Auteur

**Yasmine Benmanaa**
