"""
time_instrumenter.py
====================
Module d'instrumentation et de mesure du temps pour le projet SmartModuleGenerator.
Permet d'isoler la mesure du temps par étape (extraction, prétraitement, prompt, LLM, parsing, évaluation)
afin de séparer strictement la performance temporelle de l'évaluation de la qualité pédagogique.
"""

import time
from typing import Dict, Any, Optional

class StageTimer:
    """Gestionnaire de chronométrage par étapes."""
    def __init__(self):
        self.stages: Dict[str, float] = {}
        self._start_times: Dict[str, float] = {}

    def start_stage(self, stage_name: str):
        self._start_times[stage_name] = time.perf_counter()

    def stop_stage(self, stage_name: str) -> float:
        if stage_name in self._start_times:
            elapsed_ms = (time.perf_counter() - self._start_times[stage_name]) * 1000
            self.stages[stage_name] = round(elapsed_ms, 2)
            del self._start_times[stage_name]
            return self.stages[stage_name]
        return 0.0

    def record_stage(self, stage_name: str, duration_ms: float):
        self.stages[stage_name] = round(duration_ms, 2)

    def get_summary(self) -> Dict[str, Any]:
        """Retourne les métriques de temps d'exécution."""
        total_ms = sum(self.stages.values())
        return {
            "stages_ms": self.stages,
            "total_time_ms": round(total_ms, 2),
            "total_time_seconds": round(total_ms / 1000, 2)
        }

def measure_stage(timer: StageTimer, stage_name: str):
    """Context manager pour mesurer automatiquement un bloc de code."""
    class StageContext:
        def __enter__(self):
            timer.start_stage(stage_name)
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            timer.stop_stage(stage_name)

    return StageContext()
