"""Cálculos puros da Auditoria (Tela 6): resumo das métricas de LLM e dados dos gráficos de voto.

Sem Streamlit aqui, para poder testar sem subir o app.
"""

from __future__ import annotations

from collections import Counter
from typing import Iterable

from core.models import CallMetric


def resumir_metricas(metricas: Iterable[CallMetric]) -> dict:
    """Resume a telemetria nativa do sistema (latência, tokens, fallback, reparos, uso por chave).

    A latência média considera só chamadas reais; chamadas de replay (latência 0) não puxam a média.
    """
    lista = list(metricas)
    reais = [m for m in lista if m.provider != "replay"]
    por_chave = Counter(m.key_label for m in lista)
    return {
        "chamadas": len(lista),
        "chamadas_reais": len(reais),
        "somente_replay": bool(lista) and not reais,
        "latencia_media_ms": round(sum(m.latency_ms for m in reais) / len(reais)) if reais else 0,
        "tokens_prompt": sum(m.prompt_tokens for m in lista),
        "tokens_completion": sum(m.completion_tokens for m in lista),
        "tokens_total": sum(m.prompt_tokens + m.completion_tokens for m in lista),
        "fallbacks": sum(1 for m in lista if m.fallback_triggered),
        "reparos_json": sum(1 for m in lista if m.parse_repaired),
        "por_chave": dict(sorted(por_chave.items())),
        "por_provedor": dict(sorted(Counter(m.provider for m in lista).items())),
    }
