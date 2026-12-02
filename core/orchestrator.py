"""Controlador Determinístico do Blackboard (`core/orchestrator.py`).

Executado exclusivamente sob comando do Host (nunca pela plateia).
Coordena a geração de cada rodada (`PHASE1_R1`, `PHASE1_R2`,
`INTERROGATION_ANSWERS`, `PHASE2_CRISIS`), injeção de anúncios determinísticos
do Chefe (`Cyan.png`), leitura incremental do Blackboard, atualização em lote do
Quadro de Decisões e Plano C Offline (`data/replay_fallback.json`).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import sys
import time
from typing import Any, Optional
import uuid

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.llm_client import LLMClient
from core.models import (
    SUSPECT_ROLES,
    CallMetric,
    ChatMessage,
    GamePhase,
    RoleId,
)
from core.prompts import (
    CHIEF_CRISIS_ALERT,
    ROLE_PROFILES,
    build_system_prompt,
    build_turn_user_prompt,
    get_scenario_by_id,
)
from core.store import GameStore

DEFAULT_REPLAY_PATH = Path(__file__).resolve().parents[1] / "data" / "replay_fallback.json"

GENERATION_PHASES: tuple[GamePhase, ...] = (
    GamePhase.PHASE1_R1,
    GamePhase.PHASE1_R2,
    GamePhase.INTERROGATION_ANSWERS,
    GamePhase.PHASE2_CRISIS,
)


def load_replay_data(replay_path: Optional[Path] = None) -> dict[str, Any]:
    """Carrega o arquivo de partida pré-gravada (Plano C offline)."""
    path = replay_path or DEFAULT_REPLAY_PATH
    with path.open("r", encoding="utf-8") as fp:
        data = json.load(fp)
    if not isinstance(data, dict) or "phases" not in data:
        raise ValueError("replay_fallback.json inválido: chave 'phases' ausente.")
    return data


def _role_display(role_id: RoleId) -> str:
    profile = ROLE_PROFILES[role_id]
    return f"{profile['cargo']} ({profile['cor']})"


def _build_chief_opening_message(scenario: dict[str, Any]) -> ChatMessage:
    fala = (
        f"Equipe, a pauta de hoje é \"{scenario['titulo']}\". "
        f"{scenario['resumo_curto']} "
        "Nosso prazo é curto e cada setor precisa apresentar agora sua proposta inicial "
        "para fecharmos o Quadro de Decisões ainda nesta reunião."
    )
    return ChatMessage(
        msg_id=f"chefe_{uuid.uuid4().hex[:8]}",
        phase=GamePhase.PHASE1_R1,
        role_id=RoleId.CHEFE,
        covering_role_id=None,
        fala_publica=fala,
        pensamento_privado="",
        decisao_curta="",
        is_impostor_msg=False,
        timestamp=time.time(),
    )


def _build_chief_crisis_message(
    *,
    vote_1_outcome: Optional[str],
    fired_roles: list[RoleId],
    covering_map: dict[RoleId, RoleId],
) -> ChatMessage:
    if vote_1_outcome == "FIRED_INNOCENT" and fired_roles:
        fired_role = fired_roles[-1]
        cover_clause = ""
        for coverer, covered in covering_map.items():
            if covered == fired_role:
                cover_clause = (
                    f" {_role_display(coverer)} assumirá temporariamente a cobertura de "
                    f"{ROLE_PROFILES[covered]['cargo']}."
                )
                break
        prefix = (
            f"A 1ª votação demitiu {_role_display(fired_role)}, que era INOCENTE.{cover_clause}"
        )
    else:
        prefix = "Houve EMPATE na 1ª votação e ninguém foi demitido."

    fala = f"{prefix} {CHIEF_CRISIS_ALERT}"
    return ChatMessage(
        msg_id=f"chefe_{uuid.uuid4().hex[:8]}",
        phase=GamePhase.PHASE2_CRISIS,
        role_id=RoleId.CHEFE,
        covering_role_id=None,
        fala_publica=fala,
        pensamento_privado="",
        decisao_curta="",
        is_impostor_msg=False,
        timestamp=time.time(),
    )


def _generate_replay_round(
    store: GameStore,
    phase: GamePhase,
    replay_path: Optional[Path] = None,
) -> list[ChatMessage]:
    replay = load_replay_data(replay_path)
    raw_entries = replay["phases"].get(phase.value)
    if not raw_entries:
        raise ValueError(f"Fase {phase.value} não encontrada em replay_fallback.json.")

    with store.lock:
        # Se a partida está começando do zero em modo replay, alinha cenário e impostor ao arquivo
        if not store.messages or store.scenario_id is None:
            store.scenario_id = replay["scenario_id"]
            store.impostor_role = RoleId(replay["impostor_role"])
        if phase == GamePhase.INTERROGATION_ANSWERS and not store.selected_question:
            store.selected_question = replay.get("selected_question")

        alive_roles = list(store.alive_roles)
        fired_roles = list(store.fired_roles)
        covering_map = dict(store.covering_map)
        impostor_role = store.impostor_role or RoleId(replay["impostor_role"])
        vote_1_outcome = store.vote_1_outcome
        scenario = get_scenario_by_id(store.scenario_id or replay["scenario_id"])

    round_messages: list[ChatMessage] = []
    round_metrics: list[CallMetric] = []
    board_updates: dict[RoleId, str] = {}

    if phase == GamePhase.PHASE1_R1:
        # Usa abertura do cenário ativo (garante consistência mesmo se ativado com outro cenário)
        round_messages.append(_build_chief_opening_message(scenario))
    elif phase == GamePhase.PHASE2_CRISIS:
        round_messages.append(
            _build_chief_crisis_message(
                vote_1_outcome=vote_1_outcome,
                fired_roles=fired_roles,
                covering_map=covering_map,
            )
        )

    for entry in raw_entries:
        role = RoleId(entry["role_id"])
        if role == RoleId.CHEFE:
            continue
        if role not in alive_roles:
            continue

        covering_role = covering_map.get(role) if phase == GamePhase.PHASE2_CRISIS else None
        msg = ChatMessage(
            msg_id=f"rep_{uuid.uuid4().hex[:8]}",
            phase=phase,
            role_id=role,
            covering_role_id=covering_role,
            fala_publica=entry["fala_publica"],
            pensamento_privado=entry["pensamento_privado"],
            decisao_curta=entry["decisao_curta"],
            is_impostor_msg=(role == impostor_role),
            timestamp=time.time(),
        )
        metric = CallMetric(
            phase=phase,
            role_id=role,
            provider="replay",
            model="replay-offline",
            key_label="REPLAY",
            latency_ms=0,
            prompt_tokens=0,
            completion_tokens=0,
            fallback_triggered=False,
            parse_repaired=False,
        )
        round_messages.append(msg)
        round_metrics.append(metric)
        if msg.decisao_curta.strip():
            board_updates[role] = msg.decisao_curta.strip()

    with store.lock:
        store.phase = phase
        store.append_round_messages(round_messages, round_metrics, board_updates)

    return round_messages


def generate_round(
    store: GameStore,
    llm: LLMClient,
    phase: GamePhase,
    *,
    replay_path: Optional[Path] = None,
) -> list[ChatMessage]:
    """Executa 1 rodada determinística completa no Blackboard e grava em lote no `store`.

    - Se `store.replay_mode == True`, carrega a rodada de `data/replay_fallback.json`
      com `provider="replay"` e `latency_ms=0`.
    - Em modo ao vivo:
      * Todas as rodadas (`PHASE1_R1`, `PHASE1_R2`, `INTERROGATION_ANSWERS`, `PHASE2_CRISIS`)
        usam ordem embaralhada entre `store.alive_roles` (exatamente 1 fala por agente vivo),
        com abertura do `CHEFE` antes de `PHASE1_R1` e alerta do `CHEFE` antes de `PHASE2_CRISIS`.
      * Em `PHASE1_R1` e `PHASE1_R2`, cada agente lê o Blackboard + falas anteriores da própria rodada.
      * Em `INTERROGATION_ANSWERS` e `PHASE2_CRISIS`, cada agente responde de forma independente
        dentro da rodada (lendo apenas rodadas anteriores + eventual alerta do `CHEFE`), evitando
        clonagem de falas e ancoragem sequencial.
      * Atualiza o Quadro de Decisões em lote ao fim da rodada e preserva
        `visible_messages_count` no valor anterior para revelação 1 fala por clique.
    """
    if phase not in GENERATION_PHASES:
        raise ValueError(f"Fase inválida para generate_round: {phase.value}")

    with store.lock:
        is_replay = store.replay_mode

    if is_replay:
        return _generate_replay_round(store, phase, replay_path=replay_path)

    # Snapshot seguro do estado sem segurar o lock durante chamadas HTTP de LLM
    with store.lock:
        if not store.scenario_id:
            raise ValueError("store.scenario_id não definido antes de generate_round().")
        if store.impostor_role is None:
            raise ValueError("store.impostor_role não sorteado antes de generate_round().")
        if phase == GamePhase.INTERROGATION_ANSWERS and not store.selected_question:
            raise ValueError("store.selected_question não definido para INTERROGATION_ANSWERS.")

        scenario = get_scenario_by_id(store.scenario_id)
        impostor_role = store.impostor_role
        alive_roles = list(store.alive_roles)
        fired_roles = list(store.fired_roles)
        covering_map = dict(store.covering_map)
        selected_question = store.selected_question
        consolidated_board = dict(store.decision_board)
        prior_messages = list(store.messages)
        vote_1_outcome = store.vote_1_outcome

    # Ordem embaralhada em todas as rodadas (exatamente 1 fala por agente vivo)
    speaking_order = [role for role in alive_roles if role in SUSPECT_ROLES]
    random.shuffle(speaking_order)

    round_messages: list[ChatMessage] = []
    round_metrics: list[CallMetric] = []
    board_updates: dict[RoleId, str] = {}

    # Injeção determinística do Chefe (Cyan.png)
    if phase == GamePhase.PHASE1_R1:
        round_messages.append(_build_chief_opening_message(scenario))
    elif phase == GamePhase.PHASE2_CRISIS:
        round_messages.append(
            _build_chief_crisis_message(
                vote_1_outcome=vote_1_outcome,
                fired_roles=fired_roles,
                covering_map=covering_map,
            )
        )

    # Em Interrogatório e Crise, os agentes respondem sem ver as falas dos colegas
    # da mesma rodada (apenas histórico consolidado + eventual alerta do Chefe).
    isolate_round = phase in (GamePhase.INTERROGATION_ANSWERS, GamePhase.PHASE2_CRISIS)
    isolated_history = prior_messages + list(round_messages)

    # Execução sequencial dos agentes da rodada lendo o Blackboard
    for role in speaking_order:
        is_impostor = role == impostor_role
        covering_role = covering_map.get(role) if phase == GamePhase.PHASE2_CRISIS else None
        visible_history = isolated_history if isolate_round else (prior_messages + round_messages)

        system_prompt = build_system_prompt(
            role_id=role,
            scenario=scenario,
            phase=phase,
            is_impostor=is_impostor,
            covering_role_id=covering_role,
        )
        user_prompt = build_turn_user_prompt(
            role_id=role,
            scenario=scenario,
            phase=phase,
            decision_board=consolidated_board,
            recent_messages=visible_history,
            alive_roles=alive_roles,
            fired_roles=fired_roles,
            selected_question=selected_question,
            covering_role_id=covering_role,
            is_impostor=is_impostor,
        )

        output, metric = llm.invoke_agent_turn(
            system_prompt,
            user_prompt,
            phase=phase,
            role_id=role,
        )

        msg = ChatMessage(
            msg_id=f"msg_{uuid.uuid4().hex[:8]}",
            phase=phase,
            role_id=role,
            covering_role_id=covering_role,
            fala_publica=output.fala_publica,
            pensamento_privado=output.pensamento_privado,
            decisao_curta=output.decisao_curta,
            is_impostor_msg=is_impostor,
            timestamp=time.time(),
        )
        round_messages.append(msg)
        round_metrics.append(metric)
        board_updates[role] = output.decisao_curta

    # Gravação atômica em lote mantendo `visible_messages_count` intacto
    with store.lock:
        store.phase = phase
        store.append_round_messages(round_messages, round_metrics, board_updates)

    return round_messages


def _run_cli_demo(
    mode: str,
    scenario_id: str,
    save_replay: bool,
    *,
    show_thoughts: bool = False,
    question_index: int = 3,
) -> int:
    store = GameStore()
    llm = LLMClient()

    store.open_lobby()
    p1 = store.register_player("HostCLI")
    store.open_scenario_voting()
    store.cast_vote("scenario", p1.player_id, scenario_id)
    store.close_scenario_voting([scenario_id])

    if mode == "replay":
        store.set_replay_mode(True)

    scenario = get_scenario_by_id(store.scenario_id or scenario_id)
    print(f"=== Partida CLI ({mode.upper()}) | Cenário: {scenario['titulo']} ===")
    print(f"Impostor sorteado: {store.impostor_role}")

    def _print_msgs(msgs: list[ChatMessage], show_cover: bool = False) -> None:
        for m in msgs:
            wc = len(m.fala_publica.split())
            cov = f" [Cobrindo {m.covering_role_id.value}]" if (show_cover and m.covering_role_id) else ""
            print(f"[{m.role_id.value:<13}]{cov} ({wc:2d}w) {m.fala_publica}")
            if show_thoughts and m.pensamento_privado:
                print(f"    -> pensamento: {m.pensamento_privado}")

    # Rodada 1
    msgs_r1 = generate_round(store, llm, GamePhase.PHASE1_R1)
    print(f"\n--- PHASE1_R1 ({len(msgs_r1)} mensagens) ---")
    _print_msgs(msgs_r1)

    # Rodada 2
    msgs_r2 = generate_round(store, llm, GamePhase.PHASE1_R2)
    print(f"\n--- PHASE1_R2 ({len(msgs_r2)} mensagens) ---")
    _print_msgs(msgs_r2)

    # Interrogatório
    store.set_phase(GamePhase.INTERROGATION_VOTE)
    perguntas = scenario["perguntas_interrogatorio"]
    question = perguntas[question_index % len(perguntas)]
    store.cast_vote("interrogation", p1.player_id, question)
    store.close_interrogation_voting(perguntas)
    msgs_int = generate_round(store, llm, GamePhase.INTERROGATION_ANSWERS)
    print(f"\n--- INTERROGATION_ANSWERS ({len(msgs_int)} mensagens) ---")
    print(f"Pergunta: {store.selected_question}")
    _print_msgs(msgs_int)

    # Simula Voto 1 demitindo 1 inocente para exercitar PHASE2_CRISIS com cobertura
    store.set_phase(GamePhase.VOTE_1)
    innocent_target = next(r for r in store.alive_roles if r != store.impostor_role)
    store.cast_vote("vote_1", p1.player_id, innocent_target.value)
    store.close_dismissal_vote(1)

    msgs_crisis = generate_round(store, llm, GamePhase.PHASE2_CRISIS)
    print(f"\n--- PHASE2_CRISIS ({len(msgs_crisis)} mensagens) ---")
    _print_msgs(msgs_crisis, show_cover=True)

    print("\n=== Quadro de Decisões Consolidado ===")
    for role in SUSPECT_ROLES:
        print(f"- {role.value:<13}: {store.decision_board[role]}")

    providers: dict[str, int] = {}
    fallbacks = 0
    for met in store.metrics:
        providers[met.provider] = providers.get(met.provider, 0) + 1
        if met.fallback_triggered:
            fallbacks += 1
    avg_lat = (
        int(sum(m.latency_ms for m in store.metrics) / len(store.metrics))
        if store.metrics
        else 0
    )
    print(
        f"\nTotal mensagens: {len(store.messages)} | "
        f"visible_messages_count={store.visible_messages_count} | "
        f"métricas={len(store.metrics)} | provedores={providers} | "
        f"fallbacks={fallbacks} | latência_média={avg_lat}ms"
    )

    if save_replay and mode == "live":
        phases_payload: dict[str, list[dict[str, Any]]] = {}
        for phase in GENERATION_PHASES:
            phases_payload[phase.value] = [
                {
                    "role_id": m.role_id.value,
                    "covering_role_id": m.covering_role_id.value if m.covering_role_id else None,
                    "fala_publica": m.fala_publica,
                    "pensamento_privado": m.pensamento_privado,
                    "decisao_curta": m.decisao_curta,
                    "is_impostor_msg": m.is_impostor_msg,
                }
                for m in store.messages
                if m.phase == phase
            ]
        payload = {
            "scenario_id": store.scenario_id,
            "impostor_role": store.impostor_role.value if store.impostor_role else "financeiro",
            "selected_question": store.selected_question,
            "phases": phases_payload,
        }
        DEFAULT_REPLAY_PATH.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Replay salvo em: {DEFAULT_REPLAY_PATH}")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="CLI do Controlador Determinístico (Orchestrator).")
    parser.add_argument("--mode", choices=["replay", "live"], default="replay")
    parser.add_argument("--scenario", default="fechamento_trimestre")
    parser.add_argument("--save-replay", action="store_true")
    parser.add_argument("--show-thoughts", action="store_true")
    parser.add_argument("--question-index", type=int, default=3)
    args = parser.parse_args()
    return _run_cli_demo(
        args.mode,
        args.scenario,
        args.save_replay,
        show_thoughts=args.show_thoughts,
        question_index=args.question_index,
    )


if __name__ == "__main__":
    raise SystemExit(main())
