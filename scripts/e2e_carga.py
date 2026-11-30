"""Teste ponta a ponta em navegador real (Chrome) com vários alunos ao mesmo tempo.

Joga uma partida inteira: Host + N celulares. O servidor sobe SEM chaves de API, então a
Rodada 1 falha de propósito e o Host usa o Plano C (Modo Replay Offline): custo zero de cota.

Uso (de dentro da pasta do projeto, com o .venv ativo):
    python scripts/e2e_carga.py                 # 15 alunos
    E2E_ALUNOS=30 python scripts/e2e_carga.py   # mais carga
    E2E_SHOTS=pasta python scripts/e2e_carga.py # salva capturas de tela
"""

import asyncio
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

from playwright.async_api import Page, async_playwright, expect

RAIZ = Path(__file__).resolve().parent.parent
PORTA = int(os.environ.get("E2E_PORTA", "8610"))
BASE = f"http://127.0.0.1:{PORTA}"
PIN = "pin-e2e-local"
N = int(os.environ.get("E2E_ALUNOS", "15"))
SHOTS = Path(os.environ["E2E_SHOTS"]) if os.environ.get("E2E_SHOTS") else None
XSS_NOME = "<svg onload=1>"  # cabe nos 20 caracteres do campo

CARGO = {
    "financeiro": "Gerente Financeiro",
    "rh": "Gerente de RH",
    "controladoria": "Controller",
    "compras": "Gerente de Compras",
}
T = 25_000  # timeout padrão (ms)
medidas: dict[str, float] = {}
_servidor_pid: list[int] = []


def _cpu_servidor() -> float:
    """Segundos de CPU gastos pelo processo do servidor até agora (0 se o psutil não existir)."""
    try:
        import psutil

        raiz = psutil.Process(_servidor_pid[0])
        total = 0.0
        for proc in [raiz, *raiz.children(recursive=True)]:  # no Windows o python do venv é um lançador
            t = proc.cpu_times()
            total += t.user + t.system
        return total
    except Exception:  # noqa: BLE001
        return 0.0


def _pid_servidor_real() -> int:
    import psutil

    raiz = psutil.Process(_servidor_pid[0])
    return max([raiz, *raiz.children(recursive=True)], key=lambda p: sum(p.cpu_times()[:2])).pid


def retrato_do_servidor(nome: str) -> None:
    """Salva o que cada thread do servidor está fazendo agora (py-spy), para achar gargalos."""
    if not SHOTS:
        return
    try:
        import psutil

        raiz = psutil.Process(_servidor_pid[0])
        alvo = max([raiz, *raiz.children(recursive=True)], key=lambda p: sum(p.cpu_times()[:2]))
        SHOTS.mkdir(parents=True, exist_ok=True)
        saida = subprocess.run([str(RAIZ / ".venv" / "Scripts" / "py-spy.exe"), "dump", "--pid", str(alvo.pid)],
                               capture_output=True, text=True, timeout=30)
        (SHOTS / f"pyspy_{nome}.txt").write_text(saida.stdout + saida.stderr, encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        log(f"  (py-spy indisponível: {type(exc).__name__})")


MUSICA_TESTE = RAIZ / "static" / "audio" / "jogo.wav"
_criou_musica: list[bool] = []


def criar_musica_de_teste() -> None:
    """Cria um 'jogo.wav' curto e silencioso só para testar o carregamento pela pasta static/audio."""
    if MUSICA_TESTE.exists():
        return  # já há uma música de verdade: não mexe
    MUSICA_TESTE.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(MUSICA_TESTE), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000)
    _criou_musica.append(True)


def remover_musica_de_teste() -> None:
    if _criou_musica:
        MUSICA_TESTE.unlink(missing_ok=True)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def re_(texto: str) -> re.Pattern:
    return re.compile(re.escape(texto))


def botao(page: Page, nome: str):
    return page.get_by_role("button", name=re_(nome))


async def foto(page: Page, nome: str) -> None:
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(SHOTS / f"{nome}.png"))


async def clicar(page: Page, nome: str, timeout: int = T) -> None:
    alvo = botao(page, nome).first
    await alvo.wait_for(state="visible", timeout=timeout)
    await alvo.click()


async def espera_todos(paginas: list[Page], medida: str, fn) -> None:
    """Roda `fn(pagina, i)` em todas as páginas ao mesmo tempo e guarda o tempo do mais lento."""
    perfil = None
    if SHOTS and medida in os.environ.get("E2E_PERFIL", "").split(","):
        SHOTS.mkdir(parents=True, exist_ok=True)
        perfil = subprocess.Popen(
            [str(RAIZ / ".venv" / "Scripts" / "py-spy.exe"), "record", "--pid", str(_pid_servidor_real()),
             "--duration", "12", "--rate", "100", "--format", "raw", "--output", str(SHOTS / f"perfil_{medida}.txt")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    inicio, cpu0 = time.perf_counter(), _cpu_servidor()
    await asyncio.gather(*(fn(p, i) for i, p in enumerate(paginas)))
    if perfil:
        try:
            perfil.wait(timeout=25)
        except subprocess.TimeoutExpired:
            perfil.kill()
    medidas[medida] = round(time.perf_counter() - inicio, 2)
    medidas[medida.replace("_s", "") + "_cpu_servidor_s"] = round(_cpu_servidor() - cpu0, 2)


async def revelar_tudo(host: Page, proximo_depois: str) -> None:
    """Clica em 'Próxima Fala' até aparecer o botão que fecha a fase."""
    for _ in range(25):
        if await botao(host, proximo_depois).count():
            return
        prox = botao(host, "Próxima Fala")
        if await prox.count():
            await prox.first.click()
        await host.wait_for_timeout(700)
    raise AssertionError(f"não apareceu o botão {proximo_depois!r}")


def subir_servidor() -> subprocess.Popen:
    try:
        urllib.request.urlopen(f"{BASE}/_stcore/health", timeout=2)
        raise RuntimeError(f"a porta {PORTA} já está em uso (servidor antigo?). Encerre-o ou use E2E_PORTA=outra.")
    except urllib.error.URLError:
        pass  # porta livre: segue
    env = dict(os.environ)
    env["HOST_PIN"] = PIN
    for i in range(1, 6):
        env[f"GROQ_API_KEY_{i}"] = ""  # vazio: o app ignora e não chama API
    for i in range(1, 4):
        env[f"GEMINI_API_KEY_{i}"] = ""
    log_path = RAIZ / "e2e_servidor.log"
    saida = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless=true",
         "--server.address=127.0.0.1", f"--server.port={PORTA}", "--browser.gatherUsageStats=false"],
        cwd=RAIZ, env=env, stdout=saida, stderr=subprocess.STDOUT,
    )
    for _ in range(40):
        time.sleep(1)
        try:
            if urllib.request.urlopen(f"{BASE}/_stcore/health", timeout=2).read() == b"ok":
                return proc
        except Exception:
            pass
    proc.kill()
    raise RuntimeError("o servidor não subiu em 40s; veja e2e_servidor.log")


async def jogar() -> None:
    replay = json.loads((RAIZ / "data" / "replay_fallback.json").read_text(encoding="utf-8"))
    impostor = replay["impostor_role"]
    inocente = next(r for r in CARGO if r != impostor)

    async with async_playwright() as pw:
        navegador = await pw.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        ctx_host = await navegador.new_context(viewport={"width": 1500, "height": 900})
        host = await ctx_host.new_page()
        alertas: list[str] = []
        host.on("dialog", lambda d: alertas.append(d.message))

        celulares: list[Page] = []
        for i in range(N):
            c = await navegador.new_context(viewport={"width": 390, "height": 844})
            p = await c.new_page()
            p.on("dialog", lambda d: alertas.append(d.message))
            celulares.append(p)

        # ---------- Host abre a sala ----------
        await host.add_init_script(
            "window.__osc = 0; (function () { var o = AudioContext.prototype.createOscillator;"
            " AudioContext.prototype.createOscillator = function () { window.__osc++; return o.apply(this, arguments); }; })();"
        )
        log("Host: PIN e abertura do Lobby")
        await host.goto(f"{BASE}/INICIO")
        await host.get_by_label("PIN do Apresentador").fill("pin-errado")
        await clicar(host, "Iniciar Sala")
        await expect(host.get_by_text("PIN incorreto.")).to_be_visible(timeout=T)
        await host.get_by_label("PIN do Apresentador").fill(PIN)
        await clicar(host, "Iniciar Sala")
        await expect(host.get_by_role("heading", name="Lobby")).to_be_visible(timeout=T)

        # o som já vem ligado por padrão: confere que a música cai no 'jogo' (alternativa do lobby)
        # (abre a barra lateral só para usar o botão "Música de fundo" mais abaixo)
        await host.locator('[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"]').first.click()
        await expect(host.get_by_text("Som (efeitos e música)")).to_be_visible(timeout=T)
        await host.wait_for_function("() => window.__aus && window.__aus.musicaAtual", timeout=15_000)
        musica = await host.evaluate("window.__aus.musicaAtual")
        assert musica.endswith("/app/static/audio/jogo.wav"), musica
        status = await host.evaluate("fetch(window.__aus.musicaAtual).then(r => r.status)")
        assert status in (200, 206), f"a música não é servida pela pasta static (HTTP {status})"  # 206 = o navegador pediu só um trecho
        log("  ok: som ligado por padrão; música servida por /app/static/audio")

        # botão "Música de fundo": desligado = sem arquivo e sem tema; depois some o arquivo e vale a sintética
        await host.get_by_text("🎵 Música de fundo", exact=True).click()
        await host.wait_for_function("() => window.__aus.musicaAtual === null && window.__aus.temaAtual === null", timeout=15_000)
        MUSICA_TESTE.unlink(missing_ok=True)
        await host.get_by_text("🎵 Música de fundo", exact=True).click()
        await host.wait_for_function("() => window.__aus.temaAtual === 'lobby'", timeout=15_000)
        await host.wait_for_timeout(2500)
        osc = await host.evaluate("window.__osc")
        estado = await host.evaluate("window.__aus.ctx.state")
        assert estado == "running", f"AudioContext não está rodando: {estado}"
        assert osc >= 10, f"a música sintética não agendou notas (osciladores criados: {osc})"
        log(f"  ok: botão Música de fundo; sem arquivo toca o tema sintético 'lobby' ({osc} notas agendadas)")

        # a Tela 4 e a Tela 6 não abrem sem PIN (outro contexto, sem sessão de Host)
        intruso = await (await navegador.new_context()).new_page()
        for rota in ("Jogo", "Auditoria", "Lobby"):
            await intruso.goto(f"{BASE}/{rota}")
            await expect(intruso.get_by_label("PIN do Apresentador")).to_be_visible(timeout=T)
        log("  ok: /Lobby, /Jogo e /Auditoria pedem o PIN")

        # ---------- alunos entram ----------
        log(f"{N} alunos entram pelo /Cadastro ao mesmo tempo")

        async def entrar(p: Page, i: int) -> None:
            await p.goto(f"{BASE}/Cadastro")
            nome = XSS_NOME if i == 0 else f"Aluno{i}"
            await p.get_by_label("Seu Nome / Apelido:").fill(nome)
            await clicar(p, "Entrar na Sala")
            await expect(p.get_by_text("Olá,", exact=False).first).to_be_visible(timeout=T)

        await espera_todos(celulares, "cadastro_de_todos_s", entrar)
        await expect(host.locator("[data-testid=stMetricValue]").first).to_have_text(str(N), timeout=15_000)
        await foto(host, "01_lobby_host")
        await foto(celulares[1], "02_celular_lobby")
        assert await host.locator("svg[onload]").count() == 0
        assert await host.get_by_text(XSS_NOME, exact=False).count() >= 1, "o apelido malicioso deveria aparecer como texto"
        log(f"  ok: {N} conectados; apelido malicioso aparece como texto puro")

        # ---------- votação de cenário ----------
        log("Votação de cenário")
        await clicar(host, "Abrir Votação de Cenário")
        escolhas = ["Fechamento do Trimestre", "Nova Filial", "Plano de Corte"]

        async def votar_cenario(p: Page, i: int) -> None:
            await clicar(p, escolhas[i % 3])
            await expect(p.get_by_text("Voto registrado")).to_be_visible(timeout=T)

        await espera_todos(celulares, "votacao_cenario_s", votar_cenario)
        await expect(host.get_by_text(f"{N} / {N} votos recebidos")).to_be_visible(timeout=15_000)
        await foto(host, "03_votacao_cenario_host")

        # F5 no celular não perde o login nem o voto
        await celulares[2].reload()
        await expect(celulares[2].get_by_text("Voto registrado")).to_be_visible(timeout=T)
        log("  ok: F5 no celular manteve o login (?pid) e o voto")

        # ---------- Rodada 1 (sem chaves -> Plano C) ----------
        log("Encerra a votação; sem chaves de API, a Rodada 1 falha e o Host usa o Plano C")
        await clicar(host, "Encerrar Votação")
        await clicar(host, "Usar Modo Replay Offline", timeout=60_000)
        await expect(host.get_by_text("Quadro de Decisões")).to_be_visible(timeout=T)
        await espera_todos(celulares, "celulares_veem_telao_s",
                           lambda p, i: expect(p.get_by_text("Olhe para o telão")).to_be_visible(timeout=15_000))
        await foto(celulares[1], "04_celular_olhe_o_telao")
        await clicar(host, "Próxima Fala")
        await host.wait_for_timeout(800)
        await foto(host, "05_telao_rodada1")
        await revelar_tudo(host, "Gerar Rodada 2")
        await foto(host, "06_telao_rodada1_completa")

        # ---------- Rodada 2 e interrogatório ----------
        log("Rodada 2 e interrogatório")
        await clicar(host, "Gerar Rodada 2")
        await revelar_tudo(host, "Abrir Votação de Interrogatório")
        await clicar(host, "Abrir Votação de Interrogatório")

        tags = ["[Prazo]", "[Pior Cenário]", "[Confronto Direto]", "[Domínio]"]

        async def votar_pergunta(p: Page, i: int) -> None:
            await botao(p, tags[i % 4]).first.wait_for(state="visible", timeout=20_000)
            if i == 0:
                await foto(p, "07a_celular_perguntas_antes_do_voto")
            await clicar(p, tags[i % 4], timeout=20_000)
            await expect(p.get_by_text("Voto registrado")).to_be_visible(timeout=T)

        await espera_todos(celulares, "votacao_pergunta_s", votar_pergunta)
        await expect(host.get_by_text(f"{N} / {N} votos recebidos")).to_be_visible(timeout=15_000)
        await foto(celulares[0], "07_celular_perguntas_depois_do_voto")
        await clicar(host, "Encerrar e Perguntar aos Agentes", timeout=60_000)
        await expect(host.get_by_text("Pergunta da turma")).to_be_visible(timeout=T)
        await revelar_tudo(host, "Abrir 1ª Votação de Demissão")

        # ---------- 1ª votação: a turma erra ----------
        log(f"1ª votação: todos demitem um inocente ({CARGO[inocente]})")
        await clicar(host, "Abrir 1ª Votação de Demissão")

        async def votar_1(p: Page, i: int) -> None:
            await clicar(p, f"Demitir {CARGO[inocente]}", timeout=20_000)
            await expect(p.get_by_text("Voto registrado")).to_be_visible(timeout=T)

        await espera_todos(celulares, "voto_1_s", votar_1)
        await foto(host, "08_telao_votacao_1")
        await clicar(host, "Encerrar Votação e Revelar Resultado")
        await expect(host.get_by_text("era INOCENTE!")).to_be_visible(timeout=T)
        await espera_todos(celulares, "celulares_veem_resultado_s",
                           lambda p, i: expect(p.get_by_text("era INOCENTE!")).to_be_visible(timeout=15_000))
        await foto(host, "09_telao_resultado_1")

        # ---------- crise e votação final ----------
        log("Rodada de crise e votação final: a turma acerta o sabotador")
        await clicar(host, "Iniciar Rodada de Crise", timeout=60_000)
        await revelar_tudo(host, "Abrir Votação Final")
        await foto(host, "10_telao_crise")
        await clicar(host, "Abrir Votação Final")

        async def votar_2(p: Page, i: int) -> None:
            await expect(p.get_by_text("empate na rodada final", exact=False)).to_be_visible(timeout=15_000)
            assert await botao(p, f"Demitir {CARGO[inocente]}").count() == 0, "o demitido não pode aparecer de novo"
            await clicar(p, f"Demitir {CARGO[impostor]}", timeout=20_000)
            await expect(p.get_by_text("Voto registrado")).to_be_visible(timeout=T)

        await espera_todos(celulares, "voto_2_s", votar_2)
        await clicar(host, "Encerrar Votação e Revelar Resultado")

        # ---------- Auditoria ----------
        log("Auditoria")
        await expect(host.get_by_text("VITÓRIA DA TURMA").first).to_be_visible(timeout=T)
        await espera_todos(celulares, "celulares_veem_placar_s",
                           lambda p, i: expect(p.get_by_text("VITÓRIA DA TURMA")).to_be_visible(timeout=15_000))
        await foto(host, "11_auditoria_veredito")
        await foto(celulares[1], "12_celular_placar")
        await host.get_by_role("tab", name=re.compile("Raio-X")).click()
        await host.wait_for_timeout(1500)
        await foto(host, "13_auditoria_raio_x")
        await expect(host.locator("text=PENSAMENTO PRIVADO >> visible=true").first).to_be_visible(timeout=T)
        await host.get_by_role("tab", name=re.compile("Votos")).click()
        await expect(host.locator("text=Latência Média >> visible=true").first).to_be_visible(timeout=T)
        await host.wait_for_timeout(1500)
        await foto(host, "14_auditoria_votos")

        # ---------- XSS e nova partida ----------
        efeitos = set(await host.evaluate("window.__aus.log"))
        esperados = {"abrir_votacao", "inicio_rodada", "fala", "demitido", "crise", "vitoria"}
        assert esperados <= efeitos, f"faltaram efeitos sonoros: {sorted(esperados - efeitos)} (tocaram: {sorted(efeitos)})"
        assert await celulares[1].evaluate("typeof window.__aus") == "undefined", "o celular não pode ter player de som"
        temas = await host.evaluate("window.__aus.temas")
        assert {"lobby", "jogo", "votacao", "crise"} <= set(temas), f"temas de fundo tocados: {temas}"
        assert await host.evaluate("window.__aus.temaAtual") is None, "a Auditoria não deve ter música de fundo sintética"
        log(f"  ok: temas de fundo sintéticos tocados na partida: {temas}")
        log(f"  ok: efeitos disparados no Telão {sorted(efeitos)}; celular sem player")

        assert not alertas, f"algum alert() disparou: {alertas}"
        assert await host.locator("svg[onload]").count() == 0
        log("  ok: nenhum alert() nem elemento injetado")

        log(f"CPU do servidor antes do reset: {_cpu_servidor():.0f}s")
        await host.get_by_text("Confirmar nova partida").click()
        await clicar(host, "Nova Partida")
        for k in range(3):
            await host.wait_for_timeout(2500)
            retrato_do_servidor(f"apos_reset_{k}")
        await expect(host.get_by_text("Among Us dos Agentes").first).to_be_visible(timeout=T)
        t0 = time.perf_counter()
        for _ in range(8):  # acompanha quantos celulares voltaram ao cadastro ao longo do tempo
            await host.wait_for_timeout(5000)
            n_ok = 0
            for cel in celulares:
                if await cel.get_by_text("sendo preparada").count() + await cel.get_by_label("Seu Nome / Apelido:").count():
                    n_ok += 1
            log(f"  +{time.perf_counter() - t0:.0f}s: {n_ok}/{len(celulares)} celulares voltaram ao cadastro | CPU do servidor: {_cpu_servidor():.0f}s")
            if n_ok == len(celulares):
                break
        voltou = celulares[0].get_by_label("Seu Nome / Apelido:").or_(celulares[0].get_by_text("sendo preparada")).first
        try:
            await expect(voltou).to_be_visible(timeout=60_000)
        except AssertionError:
            await foto(celulares[0], "99_celular_depois_do_reset")
            estados = []
            for k, cel in enumerate(celulares):
                voltou_k = await cel.get_by_text("sendo preparada").count() + await cel.get_by_label("Seu Nome / Apelido:").count()
                no_placar = await cel.get_by_text("VITÓRIA DA TURMA").count()
                estados.append(f"{k}:{'cadastro' if voltou_k else ('placar' if no_placar else '?')}")
            log("estado dos celulares depois do reset: " + " ".join(estados))
            raise
        medidas["celular_volta_ao_cadastro_apos_reset_s"] = round(time.perf_counter() - t0, 2)
        await espera_todos(celulares[1:3], "celulares_voltam_ao_cadastro_s",
                           lambda p, i: expect(p.get_by_label("Seu Nome / Apelido:").or_(p.get_by_text("sendo preparada")).first).to_be_visible(timeout=20_000))
        log("  ok: reset voltou o Host à Tela 1 e os celulares ao cadastro")

        await navegador.close()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # console do Windows não imprime emoji
    criar_musica_de_teste()
    servidor = subir_servidor()
    _servidor_pid.append(servidor.pid)
    inicio = time.perf_counter()
    try:
        asyncio.run(jogar())
    except BaseException as exc:  # noqa: BLE001
        try:
            log(f"FALHOU: {type(exc).__name__}: {str(exc)[:600]}")
        finally:
            servidor.terminate()
            servidor.wait(timeout=15)
            remover_musica_de_teste()
        return 1
    servidor.terminate()
    servidor.wait(timeout=15)
    remover_musica_de_teste()
    log(f"PASSOU em {time.perf_counter() - inicio:.0f}s com {N} alunos.")
    print(f"CPU total do servidor na partida: {_cpu_servidor():.0f}s")
    print("Tempo do aluno mais lento em cada passo (s) e CPU gasta pelo servidor no passo:")
    for nome, valor in medidas.items():
        print(f"  {nome:34s} {valor}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
