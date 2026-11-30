# Among Us dos Agentes

Jogo de dedução para o seminário de MLOps: quatro agentes de IA (Financeiro, RH, Controladoria e
Compras) discutem uma crise da empresa e um deles é o sabotador. A turma vota pelo celular para
descobrir quem. O foco de MLOps está na engenharia do sistema: encapsulador de LLM com rotação de
chaves e fallback, contratos de dados, versionamento de prompts, controlador determinístico, replay
offline, tracing e métricas de latência, tokens e fallbacks. Detalhes em [SPEC.md](SPEC.md).

## Rodar localmente

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt     # Windows
cp .env.example .env                                            # preencha as chaves e o HOST_PIN
.venv\Scripts\python.exe -m streamlit run app.py
```

- Telão (Host): `http://localhost:8501/INICIO` e o PIN do `.env`. Alunos: `/Cadastro` (o QR do Lobby aponta para lá).
- Use um `HOST_PIN` de 6+ caracteres. O Lobby avisa se ele for o padrão ou curto.
- O servidor vem com o vigia de arquivos desligado (`.streamlit/config.toml`). Para recarregar ao salvar:
  `streamlit run app.py --server.fileWatcherType auto`.

## Som

No Telão (Host) há o botão **🔊 Som** na barra lateral (começa **ligado**; desligue se não quiser) com efeitos sonoros e uma
**música de fundo**, ambos gerados no navegador, sem arquivo nenhum. O botão **🎵 Música de fundo** liga
e desliga só a música. Para usar músicas suas, coloque os arquivos em `static/audio/`
(`lobby`, `jogo`, `votacao`, `crise`, `vitoria`, `derrota`); o arquivo, quando existe, toma o lugar da
música gerada. Veja `static/audio/LEIAME.md`. Os celulares da plateia não tocam nada.

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest tests/test_store.py tests/test_ui_styles.py tests/test_host_views.py \
    tests/test_telao.py tests/test_plateia.py tests/test_auditoria.py   # offline, sem chamar API
python tests/test_llm_smoke.py --offline                                # encapsulador sem chamar API
python tests/test_llm_smoke.py                                          # usa as chaves reais (gasta cota)
python scripts/e2e_carga.py                                             # partida inteira no Chrome, 15 alunos, sem API
```

O `scripts/e2e_carga.py` sobe o servidor sem chaves de API e usa o Plano C (Modo Replay Offline).
Variáveis: `E2E_ALUNOS` (padrão 15), `E2E_SHOTS=pasta` (capturas de tela), `E2E_PERFIL=passo` (perfil de CPU com py-spy).

## Deploy

Streamlit Community Cloud (URL pública HTTPS): conecte o repositório e cole os Secrets (TOML) em
*App Settings*; modelo no [SPEC.md](SPEC.md), Etapa 10. Em container: veja o `Dockerfile` (ainda não testado).
