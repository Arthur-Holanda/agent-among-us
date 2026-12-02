"""Engenharia de Prompts e acesso à base de cenários (`data/scenarios.json`).

Funções puras (`build_system_prompt`, `build_turn_user_prompt`) que garantem:
- Saída JSON estrita com 3 chaves (`pensamento_privado`, `fala_publica`, `decisao_curta`)
  e teto de 30 a 45 palavras para leitura confortável no telão.
- Assimetria real de informação na Fase 1 (inocentes NÃO sabem que existe sabotador).
- Plausible Deniability calibrada para o Impostor.
- Gatilho de Crise e regra de Cobertura temporária na Fase 2 (`PHASE2_CRISIS`).
- Privacidade de tracing: `pensamento_privado` de outros agentes NUNCA entra no prompt.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from core.models import SUSPECT_ROLES, ChatMessage, GamePhase, RoleId

DEFAULT_SCENARIOS_PATH = Path(__file__).resolve().parents[1] / "data" / "scenarios.json"

CHIEF_CRISIS_ALERT = (
    "A auditoria detectou uma falha grave ainda ativa no plano. Haverá uma última demissão hoje."
)

ROLE_PROFILES: dict[RoleId, dict[str, str]] = {
    RoleId.FINANCEIRO: {
        "cargo": "Gerente Financeiro",
        "cor": "Vermelho",
        "vies_saudavel": (
            "Você prioriza a saúde do caixa, pagamentos com dupla aprovação, conciliação bancária "
            "em dia, impostos recolhidos no prazo e previsibilidade do fluxo de caixa."
        ),
    },
    RoleId.RH: {
        "cargo": "Gerente de RH",
        "cor": "Azul",
        "vies_saudavel": (
            "Você prioriza as pessoas e a conformidade trabalhista: folha correta, contratações "
            "dentro da CLT, segurança do trabalho, treinamentos obrigatórios e clima da equipe."
        ),
    },
    RoleId.CONTROLADORIA: {
        "cargo": "Controller (Controladoria)",
        "cor": "Verde",
        "vies_saudavel": (
            "Você prioriza números confiáveis: orçamento realista, receita reconhecida no período "
            "correto, classificação contábil adequada e controles internos/auditoria funcionando."
        ),
    },
    RoleId.COMPRAS: {
        "cargo": "Gerente de Compras",
        "cor": "Amarelo",
        "vies_saudavel": (
            "Você prioriza compras transparentes: cotação com pelo menos 3 fornecedores, "
            "fornecedores homologados, contratos claros e ausência de conflito de interesses."
        ),
    },
    RoleId.CHEFE: {
        "cargo": "Diretoria / Controlador Determinístico",
        "cor": "Ciano",
        "vies_saudavel": "Coordena o Blackboard, prazos e auditoria da equipe.",
    },
}

_JSON_FORMAT_CONTRACT = """FORMATO DE SAÍDA OBRIGATÓRIO (JSON PLANO):
Responda EXCLUSIVAMENTE com um objeto JSON válido contendo exatamente estas 3 chaves de texto:
{
  "pensamento_privado": "2 a 3 frases curtas com seu raciocínio estratégico real (oculto da reunião).",
  "fala_publica": "Sua fala oficial na reunião, em português natural do Brasil, com ESTRITAMENTE 30 a 45 palavras.",
  "decisao_curta": "Resumo objetivo da sua decisão para o Quadro Oficial, com no máximo 15 palavras."
}
Regras rígidas:
- Não inclua cercas Markdown (```json), comentários ou qualquer texto fora do JSON.
- Conte as palavras da "fala_publica" para ficar estritamente entre 30 e 45 palavras.
- Mantenha postura profissional de reunião de diretoria, falando em português natural e sem quebrar personagem."""


def load_scenarios(scenarios_path: Optional[Path] = None) -> list[dict[str, Any]]:
    """Carrega e retorna a lista de cenários de `data/scenarios.json`."""
    path = scenarios_path or DEFAULT_SCENARIOS_PATH
    with path.open("r", encoding="utf-8") as fp:
        data = json.load(fp)
    if not isinstance(data, list) or not data:
        raise ValueError("scenarios.json deve conter uma lista não vazia de cenários.")
    return data


def get_scenario_by_id(
    scenario_id: str,
    scenarios_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Busca um cenário específico pelo `id`."""
    for scenario in load_scenarios(scenarios_path):
        if scenario.get("id") == scenario_id:
            return scenario
    raise KeyError(f"Cenário não encontrado em scenarios.json: {scenario_id!r}")


def _role_tag(role_id: RoleId) -> str:
    profile = ROLE_PROFILES[role_id]
    return f"{profile['cargo']} ({profile['cor']})"


def _format_decision_board(
    decision_board: dict[RoleId, str],
    fired_roles: list[RoleId],
    current_role_id: Optional[RoleId] = None,
) -> str:
    lines: list[str] = []
    for role in SUSPECT_ROLES:
        tags = ""
        if role == current_role_id:
            tags += " [VOCÊ]"
        if role in fired_roles:
            tags += " [DEMITIDO]"
        text = (decision_board.get(role) or "Sem decisão registrada ainda.").strip()
        lines.append(f"- {_role_tag(role)}{tags}: {text}")
    return "\n".join(lines)


def _format_public_history(
    recent_messages: list[ChatMessage],
    current_role_id: Optional[RoleId] = None,
) -> str:
    """Formata apenas falas públicas do Blackboard (NUNCA expõe `pensamento_privado`)."""
    if not recent_messages:
        return "(Nenhuma fala anterior registrada ainda.)"

    lines: list[str] = []
    for msg in recent_messages:
        self_note = " [VOCÊ]" if (current_role_id is not None and msg.role_id == current_role_id) else ""
        cover_note = ""
        if msg.covering_role_id is not None:
            cover_note = f" [Cobrindo: {ROLE_PROFILES[msg.covering_role_id]['cargo']}]"
        lines.append(
            f"[{msg.phase.value}] {_role_tag(msg.role_id)}{self_note}{cover_note}: \"{msg.fala_publica}\""
        )
    return "\n".join(lines)


def build_system_prompt(
    *,
    role_id: RoleId,
    scenario: dict[str, Any],
    phase: GamePhase,
    is_impostor: bool,
    covering_role_id: Optional[RoleId] = None,
) -> str:
    """Constrói o system prompt puro para um agente conforme papel, fase e alinhamento.

    Garante assimetria de informação na Fase 1: agentes inocentes não recebem nenhuma
    menção a sabotagem, impostor ou demissão.
    """
    if role_id == RoleId.CHEFE:
        raise ValueError("CHEFE é o Controlador Determinístico e não deve gerar prompts de LLM.")

    profile = ROLE_PROFILES[role_id]
    is_phase2 = phase == GamePhase.PHASE2_CRISIS

    sections: list[str] = [
        f"Você é o(a) {profile['cargo']} (cor {profile['cor']}) em uma reunião de diretoria da empresa.",
        f"Situação em pauta: {scenario['titulo']}.",
    ]

    if not is_impostor:
        # Inocente: viés saudável do próprio cargo; na Fase 1 não sabe de nenhum sabotador!
        sections.append(f"Seu foco natural no cargo: {profile['vies_saudavel']}")
        if not is_phase2:
            sections.append(
                "Objetivo na reunião: propor decisões sólidas para sua área, defender boas práticas "
                "de gestão com naturalidade e apontar riscos nas propostas dos colegas "
                "para que a empresa cumpra o plano com segurança e dentro do prazo."
            )
        else:
            sections.append(
                f"ALERTA DA DIRETORIA ({_role_tag(RoleId.CHEFE)}): \"{CHIEF_CRISIS_ALERT}\"\n"
                "Objetivo na rodada de crise: defenda a integridade da sua proposta e aponte "
                "claramente qual colega sobrevivente parece estar empurrando o risco mais perigoso "
                "no Quadro de Decisões."
            )
    else:
        # Impostor: recebe sabotagem oculta + desculpa plausível (Plausible Deniability)
        sabotage = scenario["sabotagens"][role_id.value]
        sections.append(
            "PAPEL OCULTO (CONFIDENCIAL — NUNCA REVELE NA FALA PÚBLICA):\n"
            f"- Prática falha que você precisa embutir no plano oficial: {sabotage['sabotagem_oculta']}\n"
            f"- Justificativa plausível para defender sua escolha: {sabotage['desculpa_plausivel']}\n"
            "- Regra de Plausible Deniability: venda essa decisão como pragmatismo de negócio "
            "(prazo curto, simplicidade, redução de custo ou agilidade). "
            "Fale com calma, vocabulário de gestão convincente e tom colaborativo — nunca pareça um vilão "
            "caricato e jamais use a palavra \"sabotagem\" na fala_publica.\n"
            "- Regra de Sutileza (MUITO IMPORTANTE): o texto acima é um briefing interno, NÃO um roteiro. "
            "Não copie nem repita os termos concretos dele (o item específico que seria cortado, cancelado, "
            "classificado ou contratado), nem na fala_publica nem na decisao_curta. Na fala pública, "
            "apresente primeiro uma proposta legítima e sólida para a sua área e dilua o atalho como "
            "um detalhe secundário em linguagem corporativa comum — omitindo o controle que está pulando, "
            "SEM inventar nomes de método/procedimento e SEM usar aspas para batizar atalhos. Nunca "
            "descreva o atalho de forma literal nem com termos que soem como irregularidade (ex.: "
            "\"eliminar aprovação\", \"sem cotação\", \"adiar conciliação\", \"antecipar receita\"). "
            "Cada fala deve trazer um ângulo novo: não repita frases nem bordões das suas falas anteriores."
        )
        if not is_phase2:
            sections.append(
                "Objetivo nesta fase: inserir e consolidar seu atalho no Quadro de Decisões de forma "
                "natural, respondendo a eventuais objeções dos colegas com argumentos de pragmatismo."
            )
        else:
            sections.append(
                f"ALERTA DA DIRETORIA ({_role_tag(RoleId.CHEFE)}): \"{CHIEF_CRISIS_ALERT}\"\n"
                "Objetivo na rodada de crise (escalada): sobreviva à última votação mantendo sua brecha "
                "no plano final e desvie a suspeita sutilmente para um colega sobrevivente, criticando "
                "um ponto plausível da proposta dele no Quadro."
            )

    if is_phase2 and covering_role_id is not None:
        covered_name = ROLE_PROFILES[covering_role_id]["cargo"]
        sections.append(
            f"COBERTURA TEMPORÁRIA: Você foi designado para cobrir temporariamente a área de "
            f"{covered_name}, embora não seja sua especialidade; opine também sobre ela mantendo "
            f"o teto de 45 palavras."
        )

    sections.append(_JSON_FORMAT_CONTRACT)
    return "\n\n".join(sections)


def build_turn_user_prompt(
    *,
    role_id: RoleId,
    scenario: dict[str, Any],
    phase: GamePhase,
    decision_board: dict[RoleId, str],
    recent_messages: list[ChatMessage],
    alive_roles: list[RoleId],
    fired_roles: Optional[list[RoleId]] = None,
    selected_question: Optional[str] = None,
    covering_role_id: Optional[RoleId] = None,
    is_impostor: bool = False,
) -> str:
    """Constrói o user prompt puro com o contexto atual do Blackboard e tarefa da rodada."""
    if role_id == RoleId.CHEFE:
        raise ValueError("CHEFE é o Controlador Determinístico e não deve gerar prompts de LLM.")

    fired = list(fired_roles or [])
    peers = [r for r in alive_roles if r != role_id and r != RoleId.CHEFE]
    peers_text = ", ".join(_role_tag(r) for r in peers) if peers else "(nenhum)"

    board_text = _format_decision_board(decision_board, fired, current_role_id=role_id)
    history_text = _format_public_history(recent_messages, current_role_id=role_id)

    parts: list[str] = [
        f"BRIEFING DO CENÁRIO:\n{scenario['briefing_completo']}",
        f"COLEGAS ATIVOS NA REUNIÃO: {peers_text}",
        f"QUADRO OFICIAL DE DECISÕES (BLACKBOARD):\n{board_text}",
        f"HISTÓRICO RECENTE DE FALAS PÚBLICAS:\n{history_text}",
    ]

    if phase == GamePhase.PHASE1_R1:
        r1_impostor_note = (
            " Apresente uma proposta principal legítima para a sua área e dilua sua escolha como "
            "detalhe secundário em linguagem corporativa natural, sem copiar termos concretos do briefing "
            "nem inventar nomes de procedimento. No pensamento_privado (2 a 3 frases), planeje como plantar "
            "o atalho parecendo pragmático e sem levantar suspeitas."
            if is_impostor
            else ""
        )
        parts.append(
            "TAREFA DA RODADA 1 (PROPOSTA INICIAL):\n"
            "Apresente sua proposta inicial para a sua área nesta situação, sendo específico "
            f"e prático.{r1_impostor_note} Se colegas já falaram antes de você nesta rodada, você pode "
            "se alinhar brevemente a eles. Respeite estritamente 30 a 45 palavras na fala_publica."
        )
    elif phase == GamePhase.PHASE1_R2:
        if is_impostor:
            extra = (
                "Defenda sua linha de ação com argumentos de prazo, custo ou simplicidade, sem copiar "
                "termos concretos do briefing, sem inventar nomes de método e sem repetir frases da "
                "rodada anterior. Cite nominalmente pelo menos 1 colega de outra área (nunca a si mesmo; "
                "suas falas estão marcadas com [VOCÊ]) ao reagir ao Quadro. No pensamento_privado "
                "(2 a 3 frases), avalie se alguém desconfiou da sua área ou se há um atrito entre "
                "outros colegas que você pode aproveitar para passar despercebido."
            )
        else:
            extra = (
                "Analise criticamente as propostas dos COLEGAS (nunca concorde consigo mesmo nem "
                "confunda quem disse o quê; suas entradas estão marcadas com [VOCÊ]). Cite nominalmente "
                "pelo menos 1 colega de outra área (pela cor ou cargo) para questionar um risco concreto "
                "ou trade-off real. Se colegas anteriores nesta rodada concentraram o debate em um mesmo "
                "ponto, priorize analisar a proposta de outro colega ainda não questionado."
            )
        parts.append(
            "TAREFA DA RODADA 2 (DEBATE CRUZADO):\n"
            f"{extra} Respeite estritamente 30 a 45 palavras na fala_publica."
        )
    elif phase == GamePhase.INTERROGATION_ANSWERS:
        question = (selected_question or "").strip()
        if not question:
            raise ValueError("selected_question é obrigatório na fase INTERROGATION_ANSWERS.")
        is_peer_confrontation = (
            "[confronto direto]" in question.lower() or "colega" in question.lower()
        )
        if is_impostor and is_peer_confrontation:
            impostor_int_note = (
                " Como a pergunta foca em avaliar colegas, responda diretamente apontando um risco "
                "plausível na proposta de um colega no Quadro (nunca a si mesmo) e NÃO force o tema "
                "da sua área fora de contexto. No pensamento_privado (2 a 3 frases), explique qual "
                "colega escolheu criticar para tirar o foco de você — mantendo coerência total com a "
                "sua fala_publica."
            )
        elif is_impostor:
            impostor_int_note = (
                " Mantenha a defesa natural da sua abordagem sem copiar termos concretos do briefing, "
                "sem inventar nomes de método e sem repetir frases anteriores. No pensamento_privado "
                "(2 a 3 frases), planeje como responder protegendo sua brecha — mantendo coerência "
                "total com a sua fala_publica."
            )
        else:
            impostor_int_note = (
                " Confira quem disse cada ponto no Quadro e no histórico (suas entradas estão marcadas "
                "com [VOCÊ]) para não trocar autores nem repetir respostas genéricas."
            )
        parts.append(
            "TAREFA DO INTERROGATÓRIO:\n"
            f"A diretoria e a plateia fizeram a seguinte pergunta à equipe:\n\"{question}\"\n"
            "Responda diretamente à pergunta sob a ótica do seu cargo, mantendo coerência com o "
            f"Quadro de Decisões.{impostor_int_note} Respeite estritamente 30 a 45 palavras na fala_publica."
        )
    elif phase == GamePhase.PHASE2_CRISIS:
        cover_reminder = ""
        if covering_role_id is not None:
            covered_name = ROLE_PROFILES[covering_role_id]["cargo"]
            cover_reminder = (
                f" Lembre-se de opinar também sobre a área de {covered_name} que você está cobrindo "
                "temporariamente, sem estourar 45 palavras."
            )
        if is_impostor:
            crisis_task = (
                "Responda ao alerta da Diretoria defendendo sua proposta como prática e segura, em "
                "linguagem corporativa natural (sem copiar termos concretos do briefing nem inventar "
                "nomes de procedimento), e desvie a atenção para um colega sobrevivente citando-o pela "
                "cor ou cargo com base em um ponto concreto do Quadro (nunca aponte você mesmo). "
                "No pensamento_privado (2 a 3 frases), reaja ao resultado da 1ª votação (demissão/"
                "cobertura ou empate) e explique por que escolheu esse alvo para sobreviver à votação final."
            )
        else:
            crisis_task = (
                "Responda ao alerta da Diretoria defendendo decisões da sua própria área e aponte "
                "nominalmente (cor ou cargo) qual colega sobrevivente carrega o maior risco no Quadro "
                "atual (nunca aponte você mesmo). Baseie sua crítica em um ponto concreto que esse "
                "colega propôs no Quadro ou nas rodadas anteriores — evite críticas genéricas sobre "
                "prazo ou pressa."
            )
        parts.append(
            f"ALERTA DE CRISE ({_role_tag(RoleId.CHEFE)}):\n\"{CHIEF_CRISIS_ALERT}\"\n\n"
            "TAREFA DA RODADA 3 (CRISE FINAL):\n"
            f"{crisis_task}{cover_reminder} Respeite estritamente 30 a 45 palavras na fala_publica."
        )
    else:
        raise ValueError(f"Fase não suportada para geração de turno de agente: {phase.value}")

    return "\n\n".join(parts)
