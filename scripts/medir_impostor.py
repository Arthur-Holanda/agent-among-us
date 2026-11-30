"""Mede quanto as falas do impostor copiam os termos concretos da sabotagem oculta.

Uso (calibração de prompts; as partidas ao vivo gastam cota de API):
    python -m core.orchestrator --mode live --scenario fechamento_trimestre > saida_fechamento_trimestre.txt
    python -m core.orchestrator --mode live --scenario nova_filial          > saida_nova_filial.txt
    python -m core.orchestrator --mode live --scenario corte_custos         > saida_corte_custos.txt
    python scripts/medir_impostor.py saida_        # lê saida_<cenario>.txt dos 3 cenários

Resultado: percentual dos termos de conteúdo da `sabotagem_oculta` que aparecem nas falas do
impostor (0% = nada copiado, 100% = copiou tudo), na Rodada 1 e na média das 4 rodadas.
Não substitui ler as falas: serve para comparar versões do prompt.
"""

import json
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CENARIOS = ("fechamento_trimestre", "nova_filial", "corte_custos")
IGNORAR = {"empresa", "sempre", "porque", "durante", "depois", "ainda", "tambem", "outros", "todas", "essas", "fabrica"}


def normalizar(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def termos(texto: str) -> set[str]:
    """Palavras de conteúdo (6+ letras, sem acento) de um texto."""
    return {w for w in re.findall(r"[a-z]{6,}", normalizar(texto)) if w not in IGNORAR}


def medir(arquivo: Path, cenario: str, impostor: str) -> tuple[int, dict[str, tuple[int, list[str]]]]:
    cenarios = json.loads((RAIZ / "data" / "scenarios.json").read_text(encoding="utf-8"))
    sabotagem = next(c for c in cenarios if c["id"] == cenario)["sabotagens"][impostor]["sabotagem_oculta"]
    alvo = termos(sabotagem)
    fase, por_fase = "", {}
    for linha in arquivo.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"--- (\w+)", linha)
        if m:
            fase = m.group(1)
            continue
        if linha.startswith(f"[{impostor}"):
            usados = termos(linha) & alvo
            por_fase[fase] = (len(usados), sorted(usados))
    return len(alvo), por_fase


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    prefixo = sys.argv[1]
    for cenario in CENARIOS:
        arquivo = Path(f"{prefixo}{cenario}.txt")
        texto = arquivo.read_text(encoding="utf-8", errors="replace")
        achou = re.search(r"Impostor sorteado: RoleId\.(\w+)", texto)
        if not achou:
            print(f"{cenario}: arquivo sem a linha 'Impostor sorteado'")
            continue
        impostor = achou.group(1).lower()
        total, por_fase = medir(arquivo, cenario, impostor)
        r1 = por_fase.get("PHASE1_R1", (0, []))[0]
        media = sum(n for n, _ in por_fase.values()) / max(1, len(por_fase)) / total
        print(
            f"{cenario:22s} impostor={impostor:13s} termos da sabotagem={total:2d} | "
            f"R1 copia {r1:2d} ({r1 / total:4.0%}) | média nas 4 rodadas {media:4.0%}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
