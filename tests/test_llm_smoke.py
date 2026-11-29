"""Smoke test e verificação unitária do encapsulador `core/llm_client.py`.

Uso:
- Teste completo ao vivo (10 chamadas Groq + 2 chamadas forçando fallback Gemini):
    python tests/test_llm_smoke.py
- Verificação rápida offline (parser tolerante, round-robin, retry/fallback e segurança):
    python tests/test_llm_smoke.py --offline
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

# Garante importação da raiz do projeto ao executar como script direto
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.llm_client import (  # noqa: E402
    AgentTurnOutput,
    GamePhase,
    LLMClient,
    LLMUnavailableError,
    RoleId,
    parse_agent_json,
)

SMOKE_SYSTEM_PROMPT = (
    "Você é um Engenheiro de MLOps participando de uma reunião técnica curta. "
    "Responda SEMPRE em JSON válido com exatamente 3 chaves de texto: "
    '"pensamento_privado" (2 frases curtas), '
    '"fala_publica" (estritamente entre 30 e 45 palavras, em português natural) e '
    '"decisao_curta" (até 15 palavras). Não adicione texto fora do JSON.'
)

SMOKE_USER_PROMPTS = [
    "Proponha a estratégia de ingestão de dados para um sistema antifraude de reembolsos em tempo real (<200ms).",
    "Explique qual métrica de ML priorizar quando apenas 4% dos atendimentos clínicos são urgências reais.",
    "Defenda a arquitetura da API FastAPI para inferência de modelo sem carregar pesos a cada requisição.",
    "Sugira como estruturar o pipeline de CI/CD com Docker e verificação de versão após deploy.",
    "Comente o risco de usar dados sintéticos sem auditoria de rótulos em um moderador universitário.",
    "Avalie a separação entre banco transacional OLTP e consultas analíticas em picos de sexta à noite.",
    "Justifique o uso de experiment tracking e validação contra data leakage antes de ir para produção.",
    "Explique por que um contrato de API versionado protege o aplicativo mobile contra quebras.",
    "Descreva a importância de rollback testado e gestão segura de segredos em containers.",
    "Resuma os principais cuidados contra train-serving skew no pré-processamento em produção.",
]


def count_words(text: str) -> int:
    return len(text.split())


class TestLLMClientOffline(unittest.TestCase):
    """Valida parser tolerante, rotação round-robin, fallback e sigilo de chaves sem rede."""

    def test_parse_agent_json_clean(self) -> None:
        raw = (
            '{"pensamento_privado": "Vou priorizar latência.", '
            '"fala_publica": "Precisamos manter o pipeline simples e rápido.", '
            '"decisao_curta": "Usar cache em memória na API."}'
        )
        out, repaired = parse_agent_json(raw)
        self.assertIsInstance(out, AgentTurnOutput)
        self.assertFalse(repaired)
        self.assertEqual(out.decisao_curta, "Usar cache em memória na API.")

    def test_parse_agent_json_repairs_markdown_and_noise(self) -> None:
        raw = (
            "Claro! Aqui está a resposta:\n"
            "```json\n"
            '{"pensamento_privado": "Raciocínio oculto.", '
            '"fala_publica": "Vamos validar Recall antes de subir o modelo.", '
            '"decisao_curta": "Adotar F1 e Recall como métricas."}\n'
            "```\nEspero ter ajudado!"
        )
        out, repaired = parse_agent_json(raw)
        self.assertTrue(repaired)
        self.assertIn("Recall", out.fala_publica)

    def test_round_robin_and_silent_fallback(self) -> None:
        fake_env = {
            "GROQ_API_KEY_1": "gsk_secret_one_12345",
            "GROQ_API_KEY_2": "gsk_secret_two_67890",
            "GEMINI_API_KEY_1": "AIza_secret_gem_11111",
            "GEMINI_API_KEY_2": "AIza_secret_gem_22222",
        }
        with patch.dict("os.environ", fake_env, clear=True):
            client = LLMClient(load_env_file=False)
            summary = client.get_pool_summary()
            self.assertEqual(summary["groq_keys"], ["GROQ_#1", "GROQ_#2"])
            self.assertEqual(summary["gemini_keys"], ["GEMINI_#1", "GEMINI_#2"])

            valid_payload = (
                '{"pensamento_privado": "Penso em estabilidade.", '
                '"fala_publica": "Vamos garantir CI/CD com versionamento semântico.", '
                '"decisao_curta": "CI/CD com SemVer e rollback."}'
            )

            # Simula 2 chamadas bem-sucedidas no Groq verificando round-robin
            with patch.object(client, "_call_groq", return_value=(valid_payload, 100, 50)):
                _, m1 = client.invoke_agent_turn("sys", "usr", GamePhase.PHASE1_R1, RoleId.DADOS)
                _, m2 = client.invoke_agent_turn("sys", "usr", GamePhase.PHASE1_R1, RoleId.ML)
                self.assertEqual(m1.key_label, "GROQ_#1")
                self.assertEqual(m2.key_label, "GROQ_#2")
                self.assertFalse(m1.fallback_triggered)

            # Simula falha nas 2 tentativas Groq -> fallback silencioso para Gemini
            with (
                patch.object(client, "_call_groq", side_effect=TimeoutError("timeout groq")),
                patch.object(client, "_call_gemini", return_value=(valid_payload, 120, 60)),
            ):
                out, metric = client.invoke_agent_turn("sys", "usr", GamePhase.PHASE1_R2, RoleId.DEVOPS)
                self.assertIsInstance(out, AgentTurnOutput)
                self.assertEqual(metric.provider, "gemini")
                self.assertEqual(metric.key_label, "GEMINI_#1")
                self.assertTrue(metric.fallback_triggered)

            # Simula falha total -> LLMUnavailableError sem vazar chaves reais
            with (
                patch.object(client, "_call_groq", side_effect=RuntimeError("bad key gsk_secret_one_12345")),
                patch.object(client, "_call_gemini", side_effect=RuntimeError("bad key AIza_secret_gem_11111")),
            ):
                with self.assertRaises(LLMUnavailableError) as ctx:
                    client.invoke_agent_turn("sys", "usr")
                err_msg = str(ctx.exception)
                self.assertNotIn("gsk_secret_one_12345", err_msg)
                self.assertNotIn("AIza_secret_gem_11111", err_msg)
                self.assertIn("REDACTED", err_msg)


def run_offline_checks() -> bool:
    print("=== [1/2] Executando verificações offline (parser, round-robin, fallback, sigilo) ===")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestLLMClientOffline)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def run_live_smoke_test() -> int:
    print("\n=== [2/2] Executando Smoke Test ao vivo (10x Groq + 2x Fallback Gemini) ===")
    client = LLMClient()
    pool = client.get_pool_summary()
    print(f"Modelo Groq:   {pool['groq_model']} | Chaves carregadas: {pool['groq_keys']}")
    print(f"Modelo Gemini: {pool['gemini_model']} | Chaves carregadas: {pool['gemini_keys']}")

    if not client.has_groq_keys and not client.has_gemini_keys:
        print(
            "\n[AVISO] Nenhuma chave real encontrada em .env ou variáveis de ambiente.\n"
            "Copie .env.example para .env, preencha GROQ_API_KEY_1..5 e GEMINI_API_KEY_1..3 "
            "e execute novamente: python tests/test_llm_smoke.py"
        )
        return 2

    groq_success = 0
    gemini_success = 0
    latencies: list[int] = []
    word_counts: list[int] = []
    key_usage: Counter[str] = Counter()
    gemini_404_detected = False

    roles = [RoleId.DADOS, RoleId.ML, RoleId.SOFTWARE, RoleId.DEVOPS]

    # 10 chamadas consecutivas no motor principal Groq
    print("\n--- 10 Chamadas no Groq (openai/gpt-oss-120b) ---")
    if not client.has_groq_keys:
        print("[SKIP] Nenhuma GROQ_API_KEY_* configurada.")
    else:
        for i in range(10):
            role = roles[i % len(roles)]
            prompt = SMOKE_USER_PROMPTS[i]
            try:
                out, metric = client.invoke_agent_turn(
                    SMOKE_SYSTEM_PROMPT,
                    prompt,
                    phase=GamePhase.PHASE1_R1,
                    role_id=role,
                    force_gemini=False,
                )
                wc = count_words(out.fala_publica)
                in_range = 30 <= wc <= 45
                groq_success += 1
                latencies.append(metric.latency_ms)
                word_counts.append(wc)
                key_usage[metric.key_label] += 1
                print(
                    f"[Groq {i + 1:02d}/10] OK | key={metric.key_label:<9} | "
                    f"provider={metric.provider:<6} | latency={metric.latency_ms:4d}ms | "
                    f"palavras={wc:2d} ({'OK 30-45' if in_range else 'FORA 30-45'}) | "
                    f"repaired={metric.parse_repaired} | fallback={metric.fallback_triggered} | "
                    f"tokens={metric.prompt_tokens}+{metric.completion_tokens}"
                )
            except Exception as exc:
                print(f"[Groq {i + 1:02d}/10] ERRO | {type(exc).__name__}: {exc}")

    # 2 chamadas forçando o fallback silencioso Gemini
    print("\n--- 2 Chamadas forçando Fallback Gemini ---")
    if not client.has_gemini_keys:
        print("[SKIP] Nenhuma GEMINI_API_KEY_* configurada.")
    else:
        for j in range(2):
            role = roles[j % len(roles)]
            prompt = SMOKE_USER_PROMPTS[j]
            try:
                out, metric = client.invoke_agent_turn(
                    SMOKE_SYSTEM_PROMPT,
                    prompt,
                    phase=GamePhase.PHASE1_R2,
                    role_id=role,
                    force_gemini=True,
                )
                wc = count_words(out.fala_publica)
                in_range = 30 <= wc <= 45
                gemini_success += 1
                latencies.append(metric.latency_ms)
                word_counts.append(wc)
                key_usage[metric.key_label] += 1
                print(
                    f"[Gemini {j + 1}/2] OK | key={metric.key_label:<9} | "
                    f"model={metric.model} | latency={metric.latency_ms:4d}ms | "
                    f"palavras={wc:2d} ({'OK 30-45' if in_range else 'FORA 30-45'}) | "
                    f"repaired={metric.parse_repaired} | fallback={metric.fallback_triggered} | "
                    f"tokens={metric.prompt_tokens}+{metric.completion_tokens}"
                )
            except Exception as exc:
                err_str = str(exc)
                if "404" in err_str or "NOT_FOUND" in err_str.upper():
                    gemini_404_detected = True
                print(f"[Gemini {j + 1}/2] ERRO | {type(exc).__name__}: {err_str}")

    # Resumo final
    print("\n=== Resumo do Smoke Test ===")
    print(f"Sucesso Groq:   {groq_success}/10")
    print(f"Sucesso Gemini: {gemini_success}/2")
    if latencies:
        avg_lat = sum(latencies) / len(latencies)
        print(f"Latência média: {avg_lat:.0f} ms (min={min(latencies)} ms, max={max(latencies)} ms)")
    if word_counts:
        within = sum(1 for wc in word_counts if 30 <= wc <= 45)
        print(
            f"Palavras fala_publica: média={sum(word_counts) / len(word_counts):.1f} "
            f"| dentro do alvo [30-45]: {within}/{len(word_counts)}"
        )
    print(f"Distribuição por chave: {dict(key_usage)}")
    if gemini_404_detected:
        print(
            f"[ATENÇÃO] O GEMINI_MODEL='{client.gemini_model}' retornou 404/NOT_FOUND. "
            "Ajuste GEMINI_MODEL no .env para o ID válido disponível na sua conta Google AI Studio."
        )

    all_ok = (groq_success == 10) and (gemini_success == 2)
    return 0 if all_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test do encapsulador LLMClient (Groq + Gemini).")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Executa apenas os testes unitários offline (sem chamadas reais de API).",
    )
    args = parser.parse_args()

    offline_ok = run_offline_checks()
    if not offline_ok:
        return 1

    if args.offline:
        return 0

    return run_live_smoke_test()


if __name__ == "__main__":
    raise SystemExit(main())
