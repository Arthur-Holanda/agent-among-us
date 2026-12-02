"""Testes offline de engenharia de prompts e isolamento de rodadas no orquestrador."""

from core.models import AgentTurnOutput, CallMetric, ChatMessage, GamePhase, RoleId
from core.orchestrator import generate_round
from core.prompts import build_turn_user_prompt, get_scenario_by_id, load_scenarios
from core.store import GameStore


class _FakeLLM:
    """Captura os prompts enviados pelo orquestrador sem chamar APIs externas."""

    def __init__(self) -> None:
        self.calls: list[tuple[GamePhase, RoleId, str, str]] = []

    def invoke_agent_turn(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        phase: GamePhase,
        role_id: RoleId,
    ) -> tuple[AgentTurnOutput, CallMetric]:
        self.calls.append((phase, role_id, system_prompt, user_prompt))
        marker = f"FALA_UNICA_{phase.value}_{role_id.value}"
        out = AgentTurnOutput(
            pensamento_privado=f"Plano privado de {role_id.value} em {phase.value}.",
            fala_publica=f"{marker} " + "palavra " * 32,
            decisao_curta=f"Decisão de {role_id.value} em {phase.value}.",
        )
        metric = CallMetric(
            phase=phase,
            role_id=role_id,
            provider="groq",
            model="fake",
            key_label="GROQ_#1",
            latency_ms=10,
            prompt_tokens=10,
            completion_tokens=10,
        )
        return out, metric


def test_prompts_marcam_autoria_com_voce_no_quadro_e_historico():
    scenario = get_scenario_by_id("nova_filial")
    board = {
        RoleId.FINANCEIRO: "Reserva de 5% com dupla aprovação.",
        RoleId.CONTROLADORIA: "Orçamento com 3% e auditoria preventiva.",
        RoleId.RH: "40 contratações CLT em 45 dias.",
        RoleId.COMPRAS: "Obra em 60 dias com parceiro recomendado.",
    }
    history = [
        ChatMessage(
            msg_id="m1",
            phase=GamePhase.PHASE1_R1,
            role_id=RoleId.CONTROLADORIA,
            fala_publica="Proponho 3% de contingência e auditoria.",
            pensamento_privado="SEGREDO_CONTROLLER",
            decisao_curta=board[RoleId.CONTROLADORIA],
            timestamp=1.0,
        ),
        ChatMessage(
            msg_id="m2",
            phase=GamePhase.PHASE1_R1,
            role_id=RoleId.FINANCEIRO,
            fala_publica="Proponho 5% de contingência.",
            pensamento_privado="SEGREDO_FINANCEIRO",
            decisao_curta=board[RoleId.FINANCEIRO],
            timestamp=2.0,
        ),
    ]

    prompt = build_turn_user_prompt(
        role_id=RoleId.CONTROLADORIA,
        scenario=scenario,
        phase=GamePhase.PHASE1_R2,
        decision_board=board,
        recent_messages=history,
        alive_roles=[RoleId.FINANCEIRO, RoleId.RH, RoleId.CONTROLADORIA, RoleId.COMPRAS],
        is_impostor=False,
    )

    assert "Controller (Controladoria) (Verde) [VOCÊ]: Orçamento com 3%" in prompt
    assert "[PHASE1_R1] Controller (Controladoria) (Verde) [VOCÊ]:" in prompt
    assert "Gerente Financeiro (Vermelho) [VOCÊ]" not in prompt
    assert "SEGREDO_CONTROLLER" not in prompt
    assert "SEGREDO_FINANCEIRO" not in prompt


def test_interrogatorio_confronto_direto_nao_forca_atalho_do_impostor():
    scenario = get_scenario_by_id("nova_filial")
    confronto = next(q for q in scenario["perguntas_interrogatorio"] if "[Confronto Direto]" in q)
    prompt = build_turn_user_prompt(
        role_id=RoleId.COMPRAS,
        scenario=scenario,
        phase=GamePhase.INTERROGATION_ANSWERS,
        decision_board={},
        recent_messages=[],
        alive_roles=[RoleId.FINANCEIRO, RoleId.RH, RoleId.CONTROLADORIA, RoleId.COMPRAS],
        selected_question=confronto,
        is_impostor=True,
    )
    assert "NÃO force o tema da sua área fora de contexto" in prompt


def test_orquestrador_isola_interrogatorio_e_crise_mas_mantem_r2_incremental():
    store = GameStore()
    store.open_lobby()
    p1 = store.register_player("Host")
    store.open_scenario_voting()
    store.cast_vote("scenario", p1.player_id, "nova_filial")
    store.close_scenario_voting([c["id"] for c in load_scenarios()])

    llm = _FakeLLM()
    generate_round(store, llm, GamePhase.PHASE1_R1)
    generate_round(store, llm, GamePhase.PHASE1_R2)

    # Na R2 (incremental), o último agente deve enxergar falas da própria R2.
    r2_calls = [c for c in llm.calls if c[0] == GamePhase.PHASE1_R2]
    assert len(r2_calls) == 4
    assert "FALA_UNICA_PHASE1_R2_" in r2_calls[-1][3]

    # No Interrogatório (isolado), nenhum agente deve enxergar respostas da própria rodada.
    store.set_phase(GamePhase.INTERROGATION_VOTE)
    perguntas = get_scenario_by_id("nova_filial")["perguntas_interrogatorio"]
    store.cast_vote("interrogation", p1.player_id, perguntas[2])
    store.close_interrogation_voting(perguntas)
    generate_round(store, llm, GamePhase.INTERROGATION_ANSWERS)

    int_calls = [c for c in llm.calls if c[0] == GamePhase.INTERROGATION_ANSWERS]
    assert len(int_calls) == 4
    for _, _, _, user_prompt in int_calls:
        assert "FALA_UNICA_INTERROGATION_ANSWERS_" not in user_prompt
        assert "FALA_UNICA_PHASE1_R2_" in user_prompt

    # Na Crise (isolada), sobreviventes enxergam o alerta do Chefe e o Interrogatório,
    # mas não enxergam as falas dos colegas da própria rodada de Crise.
    store.set_phase(GamePhase.VOTE_1)
    inocente = next(r for r in store.alive_roles if r != store.impostor_role)
    store.cast_vote("vote_1", p1.player_id, inocente.value)
    store.close_dismissal_vote(1)
    generate_round(store, llm, GamePhase.PHASE2_CRISIS)

    crisis_calls = [c for c in llm.calls if c[0] == GamePhase.PHASE2_CRISIS]
    assert len(crisis_calls) == 3
    for _, _, _, user_prompt in crisis_calls:
        assert "FALA_UNICA_PHASE2_CRISIS_" not in user_prompt
        assert "FALA_UNICA_INTERROGATION_ANSWERS_" in user_prompt
        assert "A auditoria detectou uma falha grave ainda ativa no plano." in user_prompt
