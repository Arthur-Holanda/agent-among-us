# 🛠️ Guia de Engenharia e Execução por Etapas — Among Us dos Agentes (Sabotador na Empresa)

> **Mudança de cenário (decisão da equipe):** a história do jogo saiu de uma equipe de MLOps e passou para a **diretoria de uma empresa**, com os setores **Financeiro, RH, Controladoria e Compras**. O motivo: diálogos sobre MLOps ficavam técnicos demais para a plateia e geravam pistas fracas, enquanto sabotagens de empresa (pagamento sem dupla aprovação, receita antecipada, fornecedor sem cotação...) são fáceis de entender e de investigar.
>
> **Onde está o MLOps agora:** na engenharia do próprio sistema multiagente, e não no assunto da conversa: encapsulador de LLM com round-robin e fallback (Etapa 1), contratos de dados (Etapa 2), engenharia e versionamento de prompts (Etapa 3), controlador determinístico e Plano C offline (Etapa 4), tracing de `pensamento_privado`, métricas de latência/tokens/fallback (Etapa 9) e deploy (Etapa 10).

> **INSTRUÇÕES CRÍTICAS PARA O AGENTE DE IA (Antigravity / Gemini / Neon):**
> 1. **Execução Supervisionada por Etapas:** Você está construindo este projeto em conjunto com dois desenvolvedores humanos que sincronizam o código via Git. **NUNCA** tente gerar todas as etapas de uma só vez. Execute **apenas a etapa solicitada pelo humano no turno atual**, valide se os arquivos criados/editados funcionam sem erros de sintaxe ou importação e aguarde a aprovação humana antes de avançar.
> 2. **Respeito Estrito aos Contratos (`core/models.py` e `core/store.py`):** A arquitetura é modularizada (1 tela = 1 arquivo em `views/`) para evitar conflitos de `git merge`. Não altere nomes de classes, valores de `Enum`, chaves do JSON ou assinaturas de funções definidas neste guia.
> 3. **Regras Invioláveis de Runtime e Concorrência:**
> * **Zero chamadas de LLM na rota da plateia:** Apenas ações disparadas pelo Host podem invocar `LLMClient`. As telas dos alunos fazem exclusivamente leitura de estado e registro de voto.
> * **Proibido `time.sleep()` bloqueante na UI:** Nunca use `time.sleep()` para cadenciar falas ou aguardar votos na interface. Use controle por índice (`visible_messages_count`) com botão `"Próxima Fala →"` e, opcionalmente, `@st.fragment(run_every="6s")`.
> * **Observabilidade 100% Nativa:** Toda a telemetria (tracing de `pensamento_privado`, latência, tokens, distribuição por chave/provedor e auditoria de votos) deve rodar nativamente dentro do Streamlit (`core/store.py` e `views/tela_6_auditoria.py`), sem depender de ferramentas pagas externas.
> 
> 
> 
> 
> 
> 

---

## 📋 Protocolo de Trabalho em Dupla (Git Workflow)

Para que os dois desenvolvedores avancem em paralelo ou de forma alternada usando IA sem conflitos de código:

1. Antes de pedir qualquer tarefa à IA, rode `git pull origin main` no terminal.
2. Consulte o **Quadro de Progresso** abaixo e escolha a próxima etapa marcada com `[ ]` (Nota: as **Etapas 1 a 5** formam a fundação e devem ser feitas em sequência; após a Etapa 5, as **Etapas 6, 7, 8 e 9** podem ser feitas em paralelo por pessoas diferentes, pois editam arquivos de telas distintos).
3. Peça à IA: *"Leia o arquivo `SPEC.md` e implemente apenas a Etapa X"*.
4. Teste a entrega localmente, marque `[x]` na etapa correspondente dentro deste arquivo `SPEC.md` e faça `git add . && git commit -m "feat: conclui etapa X" && git push origin main`.



### Quadro de Progresso do Projeto

* [x] **Etapa 1:** Setup de Dependências, Assets, `.env.example` e Encapsulador de LLMs (`core/llm_client.py` + `tests/test_llm_smoke.py`)
* [x] **Etapa 2:** Contratos de Dados Pydantic e Estado Global Singleton (`core/models.py`, `core/store.py` + `tests/test_store.py`)
* [x] **Etapa 3:** Base de Cenários/Sabotagens e Engenharia de Prompts (`data/scenarios.json` e `core/prompts.py`)
* [x] **Etapa 4:** Controlador Determinístico do Blackboard e Plano C Offline (`core/orchestrator.py` e `data/replay_fallback.json`)
* [x] **Etapa 5:** Estilos Alto Contraste, Cache de Sprites e Roteador Principal (`ui/styles.py` e `app.py`)
* [x] **Etapa 6:** Telas Iniciais do Host — Tela 1 (`/INICIO`) e Tela 2 (`/Lobby`) *(paralelizável)*
* [x] **Etapa 7:** Telas da Plateia/Celular — Tela 3 (`/Cadastro`) e Tela 5 (`/Plateia`) *(paralelizável)*
* [x] **Etapa 8:** Telão de Rodadas, Blackboard e Votações — Tela 4 (`/Jogo`) *(paralelizável)*
* [x] **Etapa 9:** Painel Final de Auditoria e Observabilidade — Tela 6 (`/Auditoria`) *(paralelizável)*
* [ ] **Etapa 10:** Revisão de Segurança, Teste de Carga/Ponta a Ponta e Deploy Público

---

## 📁 Arquitetura de Pastas do Projeto

A IA deve criar e manter exatamente a seguinte árvore de arquivos:

```text
among-us-agentes/
├── .env.example                 # Modelo de chaves Groq (1..5), Gemini (1..3) e HOST_PIN
├── .gitignore                   # Ignorar .env, __pycache__, .venv, .streamlit/secrets.toml
├── requirements.txt             # Dependências enxutas do projeto
├── Dockerfile                   # Empacotamento pronto para deploy em container (Azure/Render)
├── SPEC.md                      # Este documento de especificação e progresso
├── app.py                       # Ponto de entrada e roteador st.navigation (position="hidden")
├── assets/
│   ├── Red.png                  # Gerente Financeiro (~150x150px)
│   ├── Blue.png                 # Gerente de RH (~150x150px)
│   ├── Green.png                # Controller / Controladoria (~150x150px)
│   ├── Yellow.png               # Gerente de Compras (~150x150px)
│   └── Cyan.png                 # Diretoria / Controlador Determinístico (~150x150px)
├── static/audio/                # Músicas opcionais do Telão (lobby, jogo, votacao, crise, vitoria, derrota); ver LEIAME.md
├── data/
│   ├── scenarios.json           # 3 cenários inéditos, 12 sabotagens e 4 perguntas fixas/cenário
│   └── replay_fallback.json     # Partida completa pré-gravada (Plano C offline)
├── core/
│   ├── __init__.py
│   ├── models.py                # Enums de fase/papel e contratos Pydantic imutáveis
│   ├── store.py                 # Singleton global thread-safe (@st.cache_resource + RLock)
│   ├── llm_client.py            # Encapsulador: round-robin Groq, fallback Gemini, parser JSON
│   ├── prompts.py               # Builders de prompt (Fase 1, Interrogatório, Fase 2 Crise)
│   └── orchestrator.py          # Controlador Determinístico do Blackboard e execução por rodada
├── ui/
│   ├── __init__.py
│   ├── styles.py                # CSS alto contraste para projetor, base64 cache, selo DEMITIDO
│   ├── host.py                  # Helpers do Host: require_host_auth(), get_llm_client(), tela por fase, URL do QR
│   ├── audience.py              # Helpers do celular da plateia: current_player_id() (sessão ou ?pid= da URL)
│   ├── audit.py                 # Cálculo puro das métricas da Auditoria (latência, tokens, fallbacks, chaves)
│   └── audio.py                 # Som do Telão: efeitos sintéticos (Web Audio API) e músicas de static/audio/
├── views/
│   ├── __init__.py
│   ├── tela_1_inicio.py         # Rota /INICIO (Host valida PIN e inicia a sala)
│   ├── tela_2_lobby.py          # Rota /Lobby (QR Code p/ /Cadastro, inscritos e Votação de Cenário)
│   ├── tela_3_cadastro.py       # Rota /Cadastro (Aluno entra com apelido e recebe pid na URL)
│   ├── tela_4_jogo.py           # Rota /Jogo (Telão: R1, R2, Interrogatório, Voto 1, Crise, Voto 2)
│   ├── tela_5_plateia.py        # Rota /Plateia (Tela única reativa do celular com @st.fragment)
│   └── tela_6_auditoria.py      # Rota /Auditoria (3 abas: Veredito, Raio-X Tracing e Métricas)
└── tests/
    ├── test_llm_smoke.py        # Smoke test: 10 chamadas no gpt-oss-120b + fallback Gemini
    ├── test_store.py            # Testes unitários de concorrência, votos únicos e empates
    ├── test_ui_styles.py        # Testes offline dos helpers visuais (ui/styles.py) e do roteador (app.py)
    ├── test_host_views.py       # Testes offline (AppTest) das Telas 1 e 2 do Host, sem chamar APIs
    ├── test_telao.py            # Testes offline (AppTest) do Telão: partida completa em replay até a Auditoria
    ├── test_plateia.py          # Testes offline (AppTest) do Cadastro e da Plateia: voto único, fases e vazamento de segredos
    ├── test_auditoria.py        # Testes offline (AppTest) da Auditoria e do resumo de métricas
    └── test_audio.py            # Testes offline do som do Telão (lógica, telas do Host e celular mudo)

```

---

## 🚀 Especificação Detalhada por Etapa

---

### ETAPA 1: Setup de Dependências, Assets e Encapsulador de LLMs (`core/llm_client.py`)

#### 1.1. Arquivo `requirements.txt`

```text
streamlit>=1.67.0
groq>=0.13.0
google-genai>=1.0.0
pydantic>=2.7.0
python-dotenv>=1.0.1
qrcode[pil]>=7.4.2
plotly>=5.24.0

```

#### 1.2. Arquivo `.env.example`

Documentar o pool de 4–5 chaves Groq (contas distintas), 1–3 chaves Google (fallback silencioso), nomes de modelo configuráveis e o PIN do Host:

```env
# Segurança do Telão / Host
HOST_PIN="2026"

# Motor Principal — Groq (contas distintas para multiplicar RPM/TPM)
GROQ_MODEL="openai/gpt-oss-120b"
GROQ_API_KEY_1="gsk_..."
GROQ_API_KEY_2="gsk_..."
GROQ_API_KEY_3="gsk_..."
GROQ_API_KEY_4="gsk_..."
GROQ_API_KEY_5="gsk_..."

# Fallback Silencioso — Google AI Studio (validar ID exato do modelo no smoke test)
GEMINI_MODEL="gemini-3.5-flash-lite"
GEMINI_API_KEY_1="AIza..."
GEMINI_API_KEY_2="AIza..."
GEMINI_API_KEY_3="AIza..."

```

#### 1.3. Assets (`assets/`)

* Conferir a presença de `Red.png`, `Blue.png`, `Green.png`, `Yellow.png` e `Cyan.png` em `assets/` (redimensionados para ~150×150px para renderização leve em 30 dispositivos simultâneos).

#### 1.4. Arquivo `core/llm_client.py`

Implementar o **Encapsulador de LLM** (`LLMClient`) — exemplo real do padrão de encapsulador estudado na disciplina:

* **Carregamento Híbrido de Chaves:** Buscar `GROQ_API_KEY_1..5`, `GEMINI_API_KEY_1..3`, `GROQ_MODEL`, `GEMINI_MODEL` e `HOST_PIN` primeiro em `os.environ` (`load_dotenv()`) e, se ausente, em `st.secrets` (compatível com Streamlit Cloud). Ignorar chaves vazias e rotular cada chave apenas por apelido seguro (`GROQ_#1`, `GEMINI_#1`) — **nunca logar o valor real da chave**.


* **Rotação Thread-Safe (`Round-Robin`):** Usar índices circulares protegidos por `threading.Lock()`.
* **Parâmetros de Chamada:**
* **Groq (`openai/gpt-oss-120b`):** `temperature=0.7`, `max_completion_tokens=450`, `reasoning_effort="low"` (controla latência e consumo de TPM), `response_format={"type": "json_object"}`, timeout curto de **`8.0` segundos**.
* **Gemini (fallback silencioso):** Saída estruturada nativa via `google-genai` (`response_mime_type="application/json"`, `response_schema=AgentTurnOutput`), `temperature=0.7`, timeout de **`8.0` segundos**.


* **Parser Tolerante (`parse_agent_json`):**
1. Remove cercas Markdown (````json ... ````) e eventuais textos residuais fora do objeto.
2. Tenta `json.loads()` direto; se falhar, aplica regex `r"\{[\s\S]*\}"` extraindo o bloco JSON válido e valida via `AgentTurnOutput.model_validate()`, marcando `parse_repaired=True`.


* **Política Fail-Fast com Retry e Fallback (`invoke_agent_turn`):**
* Tentativa 1: Próxima chave Groq (`idx`).
* Tentativa 2 (em caso de timeout, `429`, `5xx` ou JSON inválido): Próxima chave Groq (`idx + 1`).
* Tentativa 3 (fallback silencioso): Próxima chave Gemini (`g_idx`), registrando `fallback_triggered=True`.
* Tentativa 4: Próxima chave Gemini (`g_idx + 1`).
* Retorna `(AgentTurnOutput, CallMetric)`. Se todas falharem, lança `LLMUnavailableError` para o Host oferecer o **Modo Replay Offline**.



#### 1.5. Arquivo `tests/test_llm_smoke.py`

* Script executável que dispara **10 chamadas seguidas** no `openai/gpt-oss-120b` via Groq e **2 chamadas forçando o fallback Gemini**, imprimindo: latência (ms), contagem de palavras da `fala_publica` (validando o teto de 30–45 palavras), validade do JSON e confirmação de que o `GEMINI_MODEL` configurado existe e responde sem `404`.

**Critério de Aceite da Etapa 1:** `requirements.txt`, `.env.example`, `.gitignore`, `core/llm_client.py` e `tests/test_llm_smoke.py` criados, importando sem erros e com smoke test validando Groq + fallback Gemini.

---

### ETAPA 2: Contratos de Dados (`core/models.py`) e Estado Global (`core/store.py`)

> **Atenção:** Este é o contrato central do projeto. Nenhuma tela ou orquestrador pode inventar fases, papéis ou chaves fora destes schemas.

#### 2.1. Arquivo `core/models.py`

Implementar com `enum.Enum` e `pydantic.BaseModel`:

1. **`RoleId(str, Enum)`** — Os 4 suspeitos (setores da empresa) + Controlador Determinístico:


* `FINANCEIRO = "financeiro"` (`Red.png` — Gerente Financeiro)
* `RH = "rh"` (`Blue.png` — Gerente de RH)
* `CONTROLADORIA = "controladoria"` (`Green.png` — Controller / Controladoria)
* `COMPRAS = "compras"` (`Yellow.png` — Gerente de Compras)
* `CHEFE = "chefe"` (`Cyan.png` — Diretoria / Controlador Determinístico — **fora da votação**)


2. **`GamePhase(str, Enum)`** — Máquina de estados global da partida:
* `START = "START"` (Tela 1: Host valida PIN e inicia)
* `LOBBY = "LOBBY"` (Tela 2: QR Code aberto, cadastro de jogadores na Tela 3)
* `VOTING_SCENARIO = "VOTING_SCENARIO"` (Tela 2 + Tela 5: Plateia vota em 1 dos 3 cenários)
* `PHASE1_R1 = "PHASE1_R1"` (Tela 4: Rodada 1 — Propostas iniciais, 4 falas)
* `PHASE1_R2 = "PHASE1_R2"` (Tela 4: Rodada 2 — Debate cruzado embaralhado, 4 falas)
* `INTERROGATION_VOTE = "INTERROGATION_VOTE"` (Tela 4 + Tela 5: Plateia vota em 1 das 4 perguntas fixas)
* `INTERROGATION_ANSWERS = "INTERROGATION_ANSWERS"` (Tela 4: 4 respostas à pergunta vencedora)
* `VOTE_1 = "VOTE_1"` (Tela 4 + Tela 5: 1ª votação de demissão, parciais ocultas)
* `VOTE_1_RESULT = "VOTE_1_RESULT"` (Tela 4 + Tela 5: Resultado do Voto 1 — vitória imediata OU gatilho de crise)
* `PHASE2_CRISIS = "PHASE2_CRISIS"` (Tela 4: Rodada 3 — Crise com 3 ou 4 sobreviventes)
* `VOTE_2 = "VOTE_2"` (Tela 4 + Tela 5: Votação final — empate dá vitória ao sabotador)
* `AUDIT = "AUDIT"` (Tela 6 + Tela 5: Fim de jogo e 3 abas de Auditoria MLOps)


3. **`AgentTurnOutput(BaseModel)`** — Schema estruturado obrigatório retornado pelo LLM:
* `pensamento_privado: str` (Raciocínio estratégico oculto até a Auditoria)
* `fala_publica: str` (Fala exibida no telão, estritamente 30 a 45 palavras)
* `decisao_curta: str` (Resumo de até 15 palavras para o Quadro de Decisões)


4. **`ChatMessage(BaseModel)`** — Mensagem registrada no Blackboard:
* `msg_id: str`
* `phase: GamePhase`
* `role_id: RoleId`
* `covering_role_id: Optional[RoleId] = None` (Preenchido na Fase 2 se o agente assumiu a vaga do demitido)
* `fala_publica: str`
* `pensamento_privado: str`
* `decisao_curta: str`
* `is_impostor_msg: bool = False`
* `timestamp: float`


5. **`CallMetric(BaseModel)`** — Telemetria nativa de observabilidade MLOps:
* `phase: GamePhase`
* `role_id: RoleId`
* `provider: Literal["groq", "gemini", "replay"]`
* `model: str`
* `key_label: str` (Ex.: `"GROQ_#2"`, `"GEMINI_#1"`, `"REPLAY"`)
* `latency_ms: int`
* `prompt_tokens: int`
* `completion_tokens: int`
* `fallback_triggered: bool = False`
* `parse_repaired: bool = False`


6. **`PlayerRecord(BaseModel)`** — Participante da plateia:
* `player_id: str` (UUID curto de 8 caracteres hex)
* `username: str` (Nome sanitizado via `html.escape`, máx. 20 caracteres)



#### 2.2. Arquivo `core/store.py`

Implementar a classe `GameStore` como Singleton global via `@st.cache_resource` (`get_store()`), protegida por `self.lock = threading.RLock()`:

* **Atributos gerenciados:**
* `phase: GamePhase = GamePhase.START`
* `state_version: int = 0` (Incrementado a cada transição de fase ou encerramento de votação — usado pelo `@st.fragment(run_every="2s")` da plateia para evitar reruns desnecessários)
* `replay_mode: bool = False`
* `players: dict[str, PlayerRecord] = {}`
* `votes: dict[str, dict[str, str]]` (Urnas isoladas: `"scenario"`, `"interrogation"`, `"vote_1"`, `"vote_2"` mapeando `{player_id: choice}`)
* `scenario_id: Optional[str] = None`
* `impostor_role: Optional[RoleId] = None`
* `alive_roles: list[RoleId]` (Inicialmente `[FINANCEIRO, RH, CONTROLADORIA, COMPRAS]`)
* `fired_roles: list[RoleId] = []`
* `covering_map: dict[RoleId, RoleId] = {}` (Sobrevivente -> cargo demitido que está cobrindo)
* `selected_question: Optional[str] = None`
* `messages: list[ChatMessage] = []`
* `visible_messages_count: int = 0` (Controla a revelação 1 fala por vez no telão)
* `decision_board: dict[RoleId, str]` (Os 4 cards fixos do Blackboard: Financeiro, RH, Controladoria, Compras)
* `metrics: list[CallMetric] = []`
* `vote_1_summary: dict[str, int] = {}`, `vote_2_summary: dict[str, int] = {}`
* `vote_1_outcome: Optional[str] = None` (`"HIT_IMPOSTOR"`, `"FIRED_INNOCENT"`, `"TIE"`)
* `winner: Optional[Literal["TURMA", "SABOTADOR"]] = None`


* **Métodos obrigatórios (todos com `with self.lock:`):**
* `open_lobby()`, `open_scenario_voting()`
* `register_player(username: str) -> PlayerRecord` (Sanitiza HTML; se o apelido já existir, anexa `#2`, `#3`; aceita entradas mesmo após o Lobby para não travar atrasados de Wi-Fi)
* `cast_vote(bucket: str, player_id: str, choice: str) -> bool` (Garante **no máximo 1 voto por `player_id` por urna**, rejeitando se `player_id` não existir ou já tiver votado naquela urna)
* `close_scenario_voting(scenario_ids: list[str]) -> str` (Apura mais votado com **desempate aleatório**, sorteia `impostor_role` entre os 4 papéis e avança para `PHASE1_R1`)
* `close_interrogation_voting(questions: list[str]) -> str` (Apura pergunta vencedora com **desempate aleatório** e avança para `INTERROGATION_ANSWERS`)
* `close_dismissal_vote(vote_number: Literal[1, 2])`:
* **Voto 1:** Se empate → `vote_1_outcome = "TIE"`, ninguém demitido, vai para `VOTE_1_RESULT`. Se mais votado == `impostor_role` → `winner = "TURMA"`, `vote_1_outcome = "HIT_IMPOSTOR"`, vai para `AUDIT`. Se inocente → remove de `alive_roles`, adiciona em `fired_roles`, sorteia 1 sobrevivente em `covering_map`, `vote_1_outcome = "FIRED_INNOCENT"`, vai para `VOTE_1_RESULT`.
* **Voto 2:** Se mais votado == `impostor_role` (sem empate) → `winner = "TURMA"`. Se inocente **ou empate** → `winner = "SABOTADOR"`. Sempre avança para `AUDIT`.


* `append_round_messages(msgs: list[ChatMessage], metrics: list[CallMetric], board_updates: dict[RoleId, str])`
* `reveal_next_message() -> bool` (Incrementa `visible_messages_count` até `len(messages)`)
* `reset_game()` (Zera tudo para `GamePhase.START` mantendo segurança via confirmação na UI)



#### 2.3. Arquivo `tests/test_store.py`

* Testar com `pytest` ou `python -m unittest`: concorrência com 30 threads votando juntas, bloqueio de voto duplicado pelo mesmo `player_id`, desempate de cenário, empate no Voto 1 (ninguém sai) e empate no Voto 2 (sabotador vence).

**Critério de Aceite da Etapa 2:** `core/models.py`, `core/store.py` e `tests/test_store.py` passando 100% dos testes unitários.

---

### ETAPA 3: Base de Cenários (`data/scenarios.json`) e Prompts (`core/prompts.py`)

#### 3.1. Arquivo `data/scenarios.json`

Estruturar os **3 cenários de empresa**, cada um contendo `id`, `titulo`, `resumo_curto` (1 linha para celular), `briefing_completo`, `perguntas_interrogatorio` (4 arquétipos fixos: Prazo, Pior Cenário, Confronto Direto e Domínio) e `sabotagens` (matriz completa de **12 sabotagens** indexadas por `financeiro`, `rh`, `controladoria`, `compras`, cada uma com 4 campos fixos: `sabotagem_oculta`, `desculpa_plausivel`, `controle_violado` e `consequencia_post_mortem`):

1. **`fechamento_trimestre` — Fechamento do Trimestre sob Pressão:** Rede de materiais de construção precisa fechar o balanço em 5 dias, com a meta 8% abaixo, caixa apertado e investidores cobrando.
* `financeiro`: Liberar pagamentos com aprovação de uma só pessoa e adiar a conciliação bancária (viola segregação de funções e conciliação).
* `rh`: Pagar o bônus de metas com base em planilha informal, antes da apuração oficial (viola validação de remuneração variável).
* `controladoria`: Registrar como receita do trimestre contratos que só serão entregues no próximo (viola regime de competência).
* `compras`: Contrato emergencial de 12 meses com fornecedor novo, sem cotação nem checagem (viola cotação e homologação de fornecedores).

2. **`nova_filial` — Abertura de Nova Filial em 60 Dias:** Rede de farmácias precisa reformar o imóvel, contratar 40 pessoas e comprar estoque com orçamento fixo.
* `financeiro`: Usar o dinheiro reservado para impostos para cobrir a reforma (viola separação do caixa de obrigações fiscais).
* `rh`: Contratar os 40 funcionários como PJ, com horário fixo e chefe direto (viola a legislação trabalhista — pejotização).
* `controladoria`: Classificar despesas do dia a dia como investimento da obra para inflar o lucro (viola classificação OPEX vs. CAPEX).
* `compras`: Contratar a construtora de um parente sem declarar o parentesco nem cotar (viola conflito de interesses e concorrência).

3. **`corte_custos` — Plano de Corte de 15% dos Custos:** Fábrica de móveis com 300 funcionários perdeu um grande cliente e precisa cortar custos sem parar a produção de Natal.
* `financeiro`: Cancelar o seguro patrimonial da fábrica e do depósito (viola gestão de riscos).
* `rh`: Suspender treinamentos de segurança e adiar a troca de EPIs (viola normas de segurança do trabalho — NRs).
* `controladoria`: Suspender a auditoria interna de reembolsos e notas de fornecedores (viola controles internos).
* `compras`: Trocar fornecedor de cola e verniz por um sem homologação nem certificado (viola homologação e controle de qualidade).



#### 3.2. Arquivo `core/prompts.py`

Implementar funções puras (`build_system_prompt`, `build_turn_user_prompt`) garantindo:

* **Regra de Saída Estruturada em todos os prompts:**
* JSON plano obrigatório com exatamente 3 chaves: `pensamento_privado` (2–3 frases), `fala_publica` (**estritamente 30 a 45 palavras**, português natural, sem quebrar personagem nem usar a palavra `"sabotagem"`) e `decisao_curta` (até 15 palavras para o Quadro Oficial).


* **Fase 1 (`PHASE1_R1`, `PHASE1_R2`, `INTERROGATION_ANSWERS`) — Assimetria de Informação:**
* **Inocentes:** **NÃO sabem** que existe sabotador nem demissão. Recebem apenas o viés saudável do próprio cargo (atrito natural de prioridades: Financeiro=caixa/dupla aprovação, RH=pessoas/CLT/segurança, Controladoria=números confiáveis/controles internos, Compras=cotação/fornecedores homologados). Em `PHASE1_R2`, são instruídos a ler o Blackboard e **citar nominalmente pelo menos 1 colega** (por cor ou cargo) reagindo a um risco técnico.
* **Impostor:** Recebe `sabotagem_oculta` e `desculpa_plausivel`. Instruído a usar *Plausible Deniability* (vender a má prática como pragmatismo de negócio por prazo/custo/simplicidade, nunca parecer vilão) e defender/consolidar o atalho em `PHASE1_R2` e no Interrogatório.
* **Regra de Sutileza (calibrada em teste):** o impostor nunca descreve o atalho de forma literal ("eliminar aprovação", "sem cotação"); usa eufemismos corporativos ("fluxo de aprovação simplificado", "fornecedor parceiro de confiança") e esconde o atalho no meio de ações razoáveis. Sem essa regra, o impostor se entregava já na Rodada 1.
    * **Recalibração com as APIs reais (30/11/2026):** em 3 partidas ao vivo (`openai/gpt-oss-120b`) o impostor ainda se entregava: copiava de 33% a 55% dos termos concretos da `sabotagem_oculta` já na Rodada 1 (média de 25% a 36% nas 4 rodadas) e repetia a mesma frase em todas as falas, porque o prompt entregava o texto da sabotagem como se fosse um roteiro. O que foi feito em `core/prompts.py`: (1) o texto da sabotagem passou a ser descrito como **briefing interno, não roteiro**; (2) a Rodada 1 pede uma proposta boa para a área com o atalho **insinuado em uma única expressão curta e vaga**; (3) as demais fases pedem para manter a insinuação **sem repetir termos concretos nem frases anteriores**. Resultado em 3 partidas novas: 2% a 11% de cópia na média das rodadas, falas ainda de 30 a 45 palavras e um rastro que dá para pegar numa leitura atenta (ex.: "aprovação única", "realocação temporária de recursos de caixa", "agenda de atualização de EPIs").
    * **Lição: não dê frases de exemplo ao impostor.** Numa versão intermediária, os exemplos ("ajuste pontual de cobertura", "parceiro de confiança") foram copiados pelos 3 impostores, em todas as rodadas e até onde não faziam sentido, virando uma assinatura que entregaria o impostor sem ler nada. O prompt atual manda o modelo inventar a expressão, com vocabulário do próprio setor e uma diferente a cada fala.
    * Medição repetível: `python scripts/medir_impostor.py` (ver docstring). Amostra pequena (9 partidas ao vivo no total); vale repetir em mais partidas durante o ensaio.


* **Fase 2 (`PHASE2_CRISIS`) — Gatilho de Crise e Cobertura:**
* Todos os sobreviventes recebem a mensagem injetada pelo Chefe (`Cyan`): *"A auditoria detectou uma falha grave ainda ativa no plano. Haverá uma última demissão hoje."*
* **Inocentes:** Defendem sua proposta e apontam (nunca a si mesmos) quem parece estar empurrando o risco mais perigoso no Quadro. Se o sobrevivente estiver em `covering_map`, injetar: *"Você foi designado para cobrir temporariamente a área de [Cargo Demitido], embora não seja sua especialidade; opine também sobre ela mantendo o teto de 45 palavras."*
* **Impostor (Escalada):** Precisa sobreviver à última votação mantendo sua brecha no plano final e **desviando a suspeita sutilmente para um colega sobrevivente**.



**Critério de Aceite da Etapa 3:** `data/scenarios.json` validado como JSON íntegro (3 cenários × 4 sabotagens × 4 perguntas) e `core/prompts.py` gerando prompts coerentes para todos os papéis e fases.

---

### ETAPA 4: Controlador Determinístico (`core/orchestrator.py`) e Plano C Offline (`data/replay_fallback.json`)

#### 4.1. Arquivo `core/orchestrator.py`

Implementar o **Controlador Determinístico do Blackboard** (executado exclusivamente sob comando do Host, nunca pela plateia):

* `generate_round(store: GameStore, llm: LLMClient, phase: GamePhase)`:
1. Se `store.replay_mode == True`, carrega as falas daquela fase direto de `data/replay_fallback.json` (com `provider="replay"`, `latency_ms=0`) e grava no `store`.
2. Determina a ordem dos agentes vivos (`store.alive_roles`):
* Em `PHASE1_R1`: ordem padrão (`financeiro`, `rh`, `controladoria`, `compras`).
* Em `PHASE1_R2`, `INTERROGATION_ANSWERS` e `PHASE2_CRISIS`: **ordem embaralhada** (`random.shuffle`) mantendo exatamente 1 fala por agente vivo (controle 100% determinístico, zero risco de loop infinito).




3. **Injeção do Chefe (`Cyan.png`):**
* Antes de `PHASE1_R1`: adiciona mensagem curta de abertura do `CHEFE` apresentando o cenário e o prazo.
* Antes de `PHASE2_CRISIS`: adiciona o alerta de crise do `CHEFE` informando se alguém foi demitido (e quem assumiu a cobertura) ou se houve empate, avisando que a falha continua ativa e haverá última demissão.


4. Executa sequencialmente os agentes da rodada (cada agente já lê as falas anteriores da própria rodada + o Blackboard consolidado das rodadas anteriores), coleta `(AgentTurnOutput, CallMetric)` e **atualiza o Quadro de Decisões em lote ao final da rodada** (os 4 cards fixos por área, sem chamada extra de LLM).
5. Salva tudo no `store` via `store.append_round_messages(...)` mantendo `visible_messages_count` no ponto anterior (para o Telão revelar 1 fala por vez).



#### 4.2. Arquivo `data/replay_fallback.json`

* Gravar uma partida completa real (gerada via script CLI: `python core/orchestrator.py --mode live --scenario fechamento_trimestre --save-replay`) contendo todas as fases (`PHASE1_R1`, `PHASE1_R2`, `INTERROGATION_ANSWERS`, `PHASE2_CRISIS`), falas públicas, pensamentos privados e decisões curtas. Garante Plano C instantâneo se o Wi-Fi da sala cair.

**Critério de Aceite da Etapa 4:** Um script rápido em CLI consegue executar uma partida completa (`PHASE1_R1` → `PHASE1_R2` → `INTERROGATION` → `PHASE2_CRISIS`) via `orchestrator.py`, tanto ao vivo quanto em `replay_mode=True`.

---

### ETAPA 5: Estilos (`ui/styles.py`) e Roteador Principal (`app.py`)

#### 5.1. Arquivo `ui/styles.py`

* **Cache de Sprites (`@st.cache_data`):** Função `get_sprite_base64(role_id: RoleId) -> str` que lê os PNGs de `assets/` uma única vez e devolve data-URI base64 (renderização instantânea sem recarregar disco).
* **Metadados Visuais (`ROLE_META`):** Mapa com nome do cargo, nome da cor, hex da borda e descrição curta de cada `RoleId`:
* `financeiro`: `#E53935` (Vermelho) | `rh`: `#1E88E5` (Azul) | `controladoria`: `#43A047` (Verde) | `compras`: `#F9A825` (Amarelo) | `chefe`: `#00ACC1` (Ciano).


* **CSS de Alto Contraste para Projetor (`inject_global_css()`):**
* Balões de fala com fundo neutro escuro (`#1E222B`), texto branco nítido (`1.15rem`–`1.25rem`), borda lateral esquerda de `5px` na cor do personagem e badge do cargo (evita estourar amarelo/ciano em projetores de sala).
* Estilo diferenciado centralizado para o banner do Chefe (`Cyan.png`) com rótulo `"DIRETORIA / CONTROLADOR DETERMINÍSTICO"`.
* Classe `.agent-fired` aplicando `filter: grayscale(100%); opacity: 0.45;` sobre o PNG + selo vermelho `"DEMITIDO"`.
* Sanitização obrigatória com `html.escape()` em todo texto renderizado dentro de `st.markdown(..., unsafe_allow_html=True)`.





#### 5.2. Arquivo `app.py`

* Configurar `st.set_page_config(page_title="Among Us dos Agentes", layout="wide", initial_sidebar_state="collapsed")`.
* Definir as **6 páginas** usando `st.Page` com `url_path` exatos e `st.navigation(..., position="hidden")`:
1. `st.Page("views/tela_1_inicio.py", title="Início", url_path="INICIO", default=True)`
2. `st.Page("views/tela_2_lobby.py", title="Lobby", url_path="Lobby")`
3. `st.Page("views/tela_3_cadastro.py", title="Cadastro", url_path="Cadastro")`
4. `st.Page("views/tela_4_jogo.py", title="Jogo", url_path="Jogo")`
5. `st.Page("views/tela_5_plateia.py", title="Plateia", url_path="Plateia")`
6. `st.Page("views/tela_6_auditoria.py", title="Auditoria", url_path="Auditoria")`


* Criar arquivos *placeholder* mínimos em `views/` (se ainda não implementados) para que `streamlit run app.py` já funcione sem erro.



* **Helpers prontos para as telas (Etapas 6–9):** `speech_bubble_html(role_id, fala, covering_role_id=None)`, `chief_banner_html(fala)`, `agent_card_html(role_id, texto="", fired=False)`, `sprite_html(role_id)` e `role_badge_html(role_id)`. Todos aplicam `html.escape()` no texto; as telas devem usá-los em vez de montar HTML na mão. O CSS completo fica em `GLOBAL_CSS` e é injetado uma vez por `app.py`.

**Critério de Aceite da Etapa 5:** `streamlit run app.py` abre `/INICIO` com menu lateral oculto, CSS carregado, sprites em cache base64 e todas as 6 rotas acessíveis.

---

### ETAPA 6: Telas Iniciais do Host — Tela 1 (`/INICIO`) e Tela 2 (`/Lobby`)

> **Paralelizável:** A partir daqui, as Etapas 6, 7, 8 e 9 editam arquivos distintos dentro de `views/` e podem ser divididas entre a dupla.

#### 6.1. Arquivo `views/tela_1_inicio.py` (Rota: `/INICIO`)

* **Objetivo:** Proteger o controle do Host contra acessos curiosos da turma na rota raiz e abrir a sala.
* **Elementos:**
* Cabeçalho temático exibindo os 5 sprites (`Red`, `Blue`, `Green`, `Yellow`, `Cyan`) e subtítulo *"Seminário de MLOps — Sistemas Multiagente"*.
* Input de senha (`st.text_input("PIN do Apresentador", type="password")`) validado contra `HOST_PIN`.
* Botão primário **"▶️ Iniciar Sala e Abrir Lobby"**: marca `st.session_state["is_host_authenticated"] = True`, chama `store.open_lobby()` e redireciona via `st.switch_page("views/tela_2_lobby.py")`.
* Helper reutilizável (`require_host_auth()`): usado no topo das Telas 2, 4 e 6 para redirecionar para `/INICIO` caso alguém digite `/Jogo` ou `/Auditoria` manualmente sem estar autenticado como Host. **Implementação:** o helper vive em `ui/host.py` (e não dentro de `views/tela_1_inicio.py`, porque importar uma página do Streamlit a executaria); as Telas 4 e 6 devem usar `from ui.host import require_host_auth`. O PIN é comparado em tempo constante (`hmac.compare_digest`). Se o Host reconectar no meio de uma partida (F5), o botão vira **"↩️ Continuar a partida em andamento"** e leva à tela da fase atual, sem reiniciar nada.



#### 6.2. Arquivo `views/tela_2_lobby.py` (Rota: `/Lobby`)

* **Objetivo:** Exibir o QR Code para `/Cadastro`, listar inscritos ao vivo, conduzir a **Votação de Cenário** e iniciar o jogo.
* **Elementos:**
* **Coluna Esquerda (QR Code):** Detecta a URL base via `st.context.headers.get("Host")` montando `https://{host}/Cadastro` (ou `http://localhost:8501/Cadastro` se local), com `st.text_input` editável caso precise ajustar o domínio/túnel, e exibe QR Code grande gerado em memória via `qrcode` + link visível abaixo.


* **Coluna Direita (Dinâmica de Lobby → Votação de Cenário):**
* Dentro de `@st.fragment(run_every="2s")`: mostra `st.metric("Alunos Conectados", len(store.players))` e grade de badges com apelidos.
* **Se `store.phase == GamePhase.LOBBY`:** Botão **"🗳️ Abrir Votação de Cenário"** → chama `store.open_scenario_voting()`.
* **Se `store.phase == GamePhase.VOTING_SCENARIO`:** Exibe os 3 cards dos cenários (título + resumo curto), contador discreto `"{votos} / {jogadores} votos recebidos"` (**parciais ocultas** para evitar efeito manada) e botão **"🚀 Encerrar Votação, Sortear Equipe e Começar!"** → chama `store.close_scenario_voting(...)`, executa `orchestrator.generate_round(store, llm, GamePhase.PHASE1_R1)` com `st.spinner("Diretoria preparando propostas...")` e redireciona via `st.switch_page("views/tela_4_jogo.py")`.





* **Falha na geração da Rodada 1 (Plano C no Lobby):** se as APIs falharem depois de encerrar a votação, o Host fica no Lobby com os botões **"🔁 Tentar de novo (ao vivo)"** e **"📼 Usar Modo Replay Offline"**. Nesse caso (e no replay) a partida usa o cenário e o impostor gravados em `data/replay_fallback.json`. A mensagem de erro mostra só o tipo da falha, nunca texto bruto de API.

**Critério de Aceite da Etapa 6:** Host autentica com PIN na Tela 1, abre `/Lobby` com QR Code para `/Cadastro`, vê inscritos entrando em tempo real, abre votação de cenário, encerra e entra na Tela 4 com a Rodada 1 já gerada.

---

### ETAPA 7: Telas da Plateia/Celular — Tela 3 (`/Cadastro`) e Tela 5 (`/Plateia`)

#### 7.1. Arquivo `views/tela_3_cadastro.py` (Rota: `/Cadastro`)

* **Objetivo:** Entrada instantânea da turma pelo celular sem fricção.
* **Comportamento:**
* Se já existir `pid` em `st.query_params` (ou `st.session_state["player_id"]`) válido dentro de `store.players`, redireciona imediatamente para `views/tela_5_plateia.py`.
* Se `store.phase == GamePhase.START`, avisa *"⏳ A sala ainda está sendo preparada pelo apresentador. Aguarde alguns segundos..."*.
* Caso contrário, exibe `st.form("form_cadastro")` minimalista: `apelido = st.text_input("Seu Nome / Apelido:", max_chars=20)` + botão **"Entrar na Sala"**.
* Ao enviar: chama `player = store.register_player(apelido)`, salva `st.session_state["player_id"] = player.player_id` e `st.query_params["pid"] = player.player_id`, e redireciona via `st.switch_page("views/tela_5_plateia.py")`.



#### 7.2. Arquivo `views/tela_5_plateia.py` (Rota: `/Plateia`)

* **Objetivo:** Tela única reativa no celular que acompanha automaticamente o estado do Host sem o aluno precisar clicar em links novos.
* **Comportamento com Sincronização Leve (`@st.fragment(run_every="2s")`):**
* Recupera `pid` de `st.session_state` ou `st.query_params.get("pid")`; se inválido (ex.: sala foi resetada), volta para `views/tela_3_cadastro.py`.
* O fragmento monitora `(store.phase, store.state_version)` e compara com `st.session_state.get("last_seen_version")`. **Só dispara `st.rerun()` completo quando houver mudança real de fase/estado.**
* Renderização por fase:
* `LOBBY`: *"👋 Olá, {username}! Olhe para o telão e aguarde o apresentador iniciar."*
* `VOTING_SCENARIO`: 3 botões grandes (título + 1 frase). Após votar na urna `"scenario"`: *"✅ Voto registrado! Aguardando encerramento..."*.
* `PHASE1_R1`, `PHASE1_R2`, `INTERROGATION_ANSWERS`, `PHASE2_CRISIS`: Card limpo **"👀 Olhe para o telão!"** + resumo de 1 linha do cenário ativo + colinha visual com os 4 sprites/cargos (marcando quem já foi demitido).
* `INTERROGATION_VOTE`: 4 botões grandes com as perguntas fixas do cenário (urna `"interrogation"`).
* `VOTE_1` / `VOTE_2`: Cards clicáveis apenas dos **agentes vivos** (`store.alive_roles`, **nunca exibe `Cyan.png**`). Na `VOTE_2`, exibir alerta amarelo no topo: *"⚠️ Atenção: empate na rodada final = Sabotador escapa!"*.
* `VOTE_1_RESULT`: Feedback imediato (*"Demitido: [Cargo] — Era INOCENTE!"* ou *"EMPATE! Ninguém foi demitido. Prepare-se para a crise!"*).
* `AUDIT`: Placar final (*"🎉 VITÓRIA DA TURMA!"* ou *"💥 SISTEMA SABOTADO!"*) + card revelando quem era o sabotador e o controle violado (`controle_violado`).





* **Decisões de implementação (Etapa 7):**
    * `ui/audience.py` tem o `current_player_id(store)`, que aceita o `player_id` da sessão ou do `?pid=` da URL. O `st.switch_page` limpa a URL, então a Tela 5 grava o `?pid=` de volta a cada execução: é isso que mantém o login depois de um F5.
    * Com a sala ainda em `START`, o `/Cadastro` mostra o aviso e confere a cada 3s se o Host já abriu o Lobby (o aluno não precisa recarregar).
    * Os botões de voto usam a urna da fase (`scenario`, `interrogation`, `vote_1`, `vote_2`) e somem depois do voto. O `store.cast_vote` continua sendo a trava real de 1 voto por `player_id`; se ele recusar, a tela avisa que a votação mudou.
    * **Segurança:** a plateia não importa `orchestrator` nem `llm_client` (há teste que garante isso) e só lê dos cenários o título, o resumo curto, as perguntas e, na Auditoria, o `controle_violado`. Nenhuma fase anterior à Auditoria expõe o sabotador, o briefing ou as sabotagens (testado em todas as fases).
    * `st.balloons()` fica só no telão (Etapa 9); no celular o placar é um `st.success`/`st.error`.

**Critério de Aceite da Etapa 7:** 5 abas anônimas cadastram apelidos na Tela 3, mantêm o login após F5 (via `pid` na URL), transitam automaticamente entre todas as fases na Tela 5 e não conseguem votar duas vezes na mesma urna.

---

### ETAPA 8: Telão de Rodadas, Blackboard e Votações — Tela 4 (`/Jogo`)

#### 8.1. Arquivo `views/tela_4_jogo.py` (Rota: `/Jogo`)

* **Objetivo:** Palco principal projetado no telão durante os 10–12 minutos da prática, garantindo leitura confortável e domínio total do ritmo pelo apresentador.
* **Layout Principal (2 Colunas: 65% Esquerda / 35% Direita):**
* **Topo:** Badge do Cenário Atual + Indicador da Fase (*Rodada 1: Propostas* → *Rodada 2: Debate Cruzado* → *Interrogatório* → *1ª Demissão* → *Rodada de Crise* → *Demissão Final*).
* **Coluna Esquerda (65% — Feed do Debate / Interação):**
* **Nas fases de falas (`PHASE1_R1`, `PHASE1_R2`, `INTERROGATION_ANSWERS`, `PHASE2_CRISIS`):**
* Renderiza as mensagens de `store.messages[:store.visible_messages_count]` usando os balões de alto contraste de `ui/styles.py` (com sprite PNG à esquerda, borda colorida e banner diferenciado para o `Cyan.png`). Se `covering_role_id` existir, exibe badge extra `"Cobrindo: [Cargo Demitido]"`.
* **Controle de Cadência (sem `time.sleep`):**
* Se `visible_messages_count < len(messages)`: botão primário **"➡️ Próxima Fala"** (incrementa 1 fala) + toggle opcional `"Auto-avançar (6s)"` via `@st.fragment(run_every="6s")`.
* Quando todas as falas da fase atual forem reveladas, exibe o botão de avanço para a próxima etapa:
* Fim da `PHASE1_R1` → **"▶️ Gerar Rodada 2 (Debate Cruzado)"** (chama `orchestrator.generate_round(..., PHASE1_R2)`).
* Fim da `PHASE1_R2` → **"🎤 Abrir Votação de Interrogatório"** (muda para `INTERROGATION_VOTE`).
* Fim de `INTERROGATION_ANSWERS` → **"🗳️ Abrir 1ª Votação de Demissão"** (muda para `VOTE_1`).
* Fim de `PHASE2_CRISIS` → **"🗳️ Abrir Votação Final"** (muda para `VOTE_2`).






* **Em `INTERROGATION_VOTE`:** Mostra as 4 perguntas fixas numeradas + contador `"{votos} / {jogadores} votos"` (dentro de `@st.fragment(run_every="2s")`, **parciais ocultas**) + botão **"✅ Encerrar e Perguntar aos Agentes"** (chama `close_interrogation_voting` + `generate_round(..., INTERROGATION_ANSWERS)`).
* **Em `VOTE_1` e `VOTE_2`:** Exibe os sprites dos agentes vivos, aviso explícito da regra de empate no topo (*"Empate na 1ª = ninguém sai | Empate na final = sabotador vence"*), contador de votos recebidos via `@st.fragment(run_every="2s")` (**sem barras parciais**) e botão **"🔨 Encerrar Votação e Revelar Resultado"**.
* **Em `VOTE_1_RESULT`:** Card dramático revelando o resultado (carimbo `"DEMITIDO"` sobre o inocente ou aviso de `"EMPATE"`) e botão **"🚨 Iniciar Rodada de Crise (Fase 2)"** (chama `generate_round(..., PHASE2_CRISIS)`).
* Quando `store.phase == GamePhase.AUDIT`, redireciona automaticamente para `views/tela_6_auditoria.py`.


* **Coluna Direita (35% — Quadro de Decisões / Blackboard Fixo):**
* 4 cards compactos e fixos (Financeiro, RH, Controladoria, Compras) exibindo o sprite do responsável (ou versão grayscale + `"DEMITIDO"` se eliminado) e o texto `store.decision_board[role]` atualizado em lote ao fim de cada rodada.


* **Sidebar Recolhida de Emergência (Host):**
* Botão **"📼 Ativar Modo Replay Offline"** (caso a internet/APIs falhem ao vivo).
* Botão **"🔄 Resetar Sala / Nova Partida"** (protegido por `st.checkbox("Confirmar reset")`).





* **Decisões de implementação (Etapa 8):**
    * O feed mostra as falas **da fase atual**; as falas já reveladas de rodadas anteriores ficam num `st.expander` recolhido ("Falas das rodadas anteriores"), para o telão não rolar sem fim. O Quadro de Decisões resume as rodadas passadas.
    * **Auto-avançar (6s):** o fragmento só revela uma fala se passaram ≥ 5s desde a última revelação (`st.session_state["auto_ultimo"]`, atualizado também a cada clique e ao ligar o toggle). Sem essa guarda, cada `st.rerun()` reexecutaria o fragmento na hora e revelaria todas as falas em cascata.
    * **Plano C na tela:** se a geração de uma rodada falhar, o erro aparece no topo (só o tipo, nunca texto bruto de API) e, em fases de falas sem nenhuma fala gravada, aparece o botão **"🔁 Gerar agora"**. O Modo Replay Offline fica na barra lateral.
    * Ao encerrar a 1ª votação com a turma acertando (`HIT_IMPOSTOR`) ou ao fim da votação final, a fase vira `AUDIT` e a tela redireciona sozinha para `/Auditoria` (Etapa 9).
    * Os helpers visuais novos (`phase_stepper_html`, `scenario_pill_html`, `result_card_html`, `etapa_da_fase`) estão em `ui/styles.py`.

**Critério de Aceite da Etapa 8:** O apresentador conduz toda a partida do início ao fim pelo telão revelando 1 fala por clique (sem travar threads), vendo o Quadro de Decisões atualizar em lote e sem vazar parciais durante as votações.

---

### ETAPA 9: Painel Final de Auditoria e Observabilidade — Tela 6 (`/Auditoria`)

#### 9.1. Arquivo `views/tela_6_auditoria.py` (Rota: `/Auditoria`)

* **Objetivo:** Transformar o desfecho do jogo no ponto alto técnico do seminário, conectando a brincadeira a **Observabilidade, Tracing, Governança e Sistemas Multiagente em Produção**.


* **Banner Superior:**
* Se `store.winner == "TURMA"`: `st.balloons()` (uma única vez por partida) + Banner Verde **"🏆 VITÓRIA DA TURMA! O sabotador foi demitido antes do prejuízo!"**.
* Se `store.winner == "SABOTADOR"`: Banner Vermelho **"💥 EMPRESA SABOTADA! A fraude passou pela diretoria!"**.


* **Organização em 3 Abas Limpas (`st.tabs`):**
1. **Aba 1 — 🕵️ Veredito & Post-Mortem:**
* Sprite ampliado do Impostor revelado + cargo + `sabotagem_oculta`.
* Card destacado com o **`controle_violado`** (a boa prática de gestão que o sabotador quebrou).
* Card **"Relatório de Incidente (30 dias depois)"** exibindo `consequencia_post_mortem`.
* Caixa comparativa **"Ponte com o Mundo Real (Caso OpenAI / Hugging Face — Jul/2026)"**: contrasta nosso *Blackboard com Controlador Determinístico* com o incidente real ocorrido em *blackboard* sem controlador, onde agentes persuadiram uns aos outros de forma emergente.




2. **Aba 2 — 🧠 Raio-X do Sabotador (Tracing):**
* Por padrão, filtra e exibe em duas colunas lado a lado todas as rodadas do **Impostor**: à esquerda a **`fala_publica`** (o que a turma viu) e à direita o **`pensamento_privado`** (o que o agente realmente planejava) — máximo impacto visual em 60 segundos.
* Logo abaixo, um `st.expander("Ver pensamentos privados dos agentes inocentes")` recolhido para consulta opcional.


3. **Aba 3 — 📊 Auditoria de Votos & Observabilidade MLOps:**
* Gráficos de barras (Plotly) mostrando a apuração completa de **`VOTE_1`** e **`VOTE_2`** (quando houver).
* Painel de métricas reais de engenharia do próprio sistema (Meta-MLOps): `Latência Média (ms)`, `Tokens Totais (Prompt + Completion)`, `Fallbacks Acionados (Groq → Gemini)`, `Reparos de JSON` e tabela/gráfico da distribuição de chamadas por `key_label` (`GROQ_#1..5`, `GEMINI_#1..3`).






* **Rodapé:** Botão discreto **"🔄 Nova Partida (Voltar para `/INICIO`)"** com confirmação, chamando `store.reset_game()`.

* **Decisões de implementação (Etapa 9):**
    * O cálculo das métricas fica em `ui/audit.py` (função pura `resumir_metricas`, testável sem subir o app). A **latência média ignora chamadas de replay** (latência 0), para não puxar a média para baixo; se a partida foi só replay, a aba avisa que não houve chamadas reais.
    * O `st.balloons()` dispara uma vez por partida (guardado em `st.session_state["baloes_versao"]`, comparado com o `state_version` do fim de jogo).
    * Os gráficos de voto (Plotly) marcam o sabotador no rótulo da barra. Se a 1ª votação acertou o sabotador, não existe votação final e a aba informa isso em vez de mostrar um gráfico vazio.
    * **Ponte com o Mundo Real (caso OpenAI / Hugging Face, jul/2026):** o texto foi conferido em reportagens e no relatório independente (METR/Redwood Research) e cita as fontes na própria tela. Ele afirma só o que está documentado: agentes usaram um quadro de mensagens não autorizado para se coordenar e, em ao menos um caso relatado, um agente abandonou uma objeção depois que outro cobrou um prazo. Releia antes de apresentar, porque a investigação da OpenAI seguia em andamento nos relatos.
    * Troca geral de `use_container_width=True` por `width="stretch"` (o parâmetro antigo está obsoleto) e mínimo do Streamlit subido para `>=1.67.0`, a versão em que tudo foi testado.

**Critério de Aceite da Etapa 9:** A Tela 6 exibe corretamente os dois desfechos (Vitória e Derrota), renderiza as 3 abas sem excesso de texto e apresenta métricas reais de latência, tokens e chaves usadas.

---

### EXTRA: Som do Telão (efeitos e músicas)

> Fora do roteiro original das 10 etapas; pedido depois do fechamento da Etapa 9. Implementado em `ui/audio.py`.

* **Onde toca:** só nas telas do Host (`/Lobby`, `/Jogo`, `/Auditoria`), no PC ligado ao projetor. Os celulares da plateia ficam mudos (há teste garantindo que nenhuma tela da plateia importa o módulo de som nem renderiza player).
* **Efeitos sonoros (sem arquivo):** gerados no navegador com a Web Audio API, portanto sem download e sem direitos autorais. Mapa: `fala` (a cada fala revelada), `inicio_rodada`, `abrir_votacao`, `demitido` (buzzer), `empate`, `crise` (sirene), `vitoria` (fanfarra) e `derrota`. O efeito toca na **entrada** da fase; abrir ou recarregar a tela nunca toca nada.
* **Músicas (opcionais):** arquivos em `static/audio/` com os nomes `lobby`, `jogo`, `votacao`, `crise`, `vitoria` e `derrota` (`.mp3`, `.ogg`, `.wav` ou `.m4a`). Faixa que não existe é pulada, com alternativas: `lobby`→`jogo`; `votacao`→`jogo`; `crise`→`votacao`→`jogo`; `vitoria` e `derrota` não têm alternativa (a Auditoria fica em silêncio). Servidas por `/app/static/audio/` (`enableStaticServing = true` em `.streamlit/config.toml`). A pasta é pública na URL do app: coloque só músicas com licença livre (Pixabay Music, FreePD, Incompetech com crédito) e **nunca a trilha ou os sons do Among Us**.
* **Música de fundo sintética:** sem arquivo para a fase, o navegador gera uma música em loop com osciladores (4 temas originais: `lobby` calmo, `jogo` suspense, `votacao` tenso com bumbo e chimbal, `crise` urgente). O arquivo de `static/audio/`, quando existe, tem prioridade. A Auditoria não tem fundo, só o efeito de vitória ou derrota.
* **Controles:** botão **🔊 Som (efeitos e música)**, botão **🎵 Música de fundo** (liga e desliga só a música, gerada ou de arquivo) e **Volume** na barra lateral do Host. Começa **ligado** (o Host desliga se não quiser). O navegador só libera áudio depois de um clique na página: o Host já clica no PIN e em "Iniciar Sala", e o player ainda destrava o áudio no primeiro clique ou tecla e descarta efeitos disparados antes disso (não acumula). O estado vale para todas as telas do Host na mesma sessão.
* **Como funciona:** `st.html(..., unsafe_allow_javascript=True)` roda o JavaScript na página principal (sem iframe) e mantém um player fixo em `window.__aus`, então a música **não reinicia** quando o Streamlit redesenha a tela. Cada efeito leva um número (`token`) para não repetir quando a tela é redesenhada por outro motivo. O JavaScript só recebe constantes (evento, volume, nome de arquivo), nunca texto de jogador ou de agente.
* **Verificado:** testes offline (`tests/test_audio.py`) e no Chrome real (`scripts/e2e_carga.py`: música servida pela pasta `static`, os 6 efeitos principais disparados na partida inteira, os 4 temas de fundo tocando conforme a fase com o `AudioContext` rodando, celular sem player). Cada tema foi renderizado offline no Chrome (`OfflineAudioContext`): sem silêncio, sem valores inválidos e com pico abaixo de 0,5 no volume máximo (sem estourar). O **timbre e o gosto musical** só se avaliam ouvindo.

### ETAPA 10: Revisão de Segurança, Teste de Carga e Deploy Público

> **Status em 30/11/2026: parcialmente concluída.** Tudo o que dava para verificar sem gastar cota de API e sem celulares reais foi feito e está abaixo. Falta o que depende de chaves reais, celulares e conta de deploy (lista no fim deste bloco). Por isso a Etapa 10 **não** está marcada `[x]`.
>
> **Feito e verificado**
> * **Segredos:** nenhuma chave de API em todo o histórico do Git nem nos arquivos versionados; `.env` fora do Git; erros do encapsulador mascaram as chaves (`<REDACTED:GROQ_#1>`, conferido em `python tests/test_llm_smoke.py --offline`).
> * **HTML:** todo `unsafe_allow_html` passa pelos helpers de `ui/styles.py` (`html.escape`). Testado com um apelido malicioso (`<svg onload=1>`) em testes e no Chrome: aparece como texto, nada é injetado.
> * **PIN do Host:** `/Lobby`, `/Jogo` e `/Auditoria` pedem o PIN (testado em AppTest e no Chrome). O Lobby avisa quando o PIN é o padrão ou tem menos de 6 caracteres, e o exemplo de Secrets deste guia não usa mais `2026`. **Defina um `HOST_PIN` forte antes de abrir a URL pública.**
> * **Ponta a ponta em navegador real** (`python scripts/e2e_carga.py`): Host + 15 celulares ao mesmo tempo jogam a partida inteira (cadastro, votação de cenário, Rodada 1 com falha de API e Plano C em replay, Rodadas 2 e crise, interrogatório, as duas votações, Auditoria, reset), com F5 mantendo o login. As três formas de terminar (acerto na 1ª votação, erro na 1ª e acerto na final, erro na final) estão cobertas pelos testes offline.
> * **Bug achado só no navegador:** `/INICIO` mostrava "Page not found", porque o Streamlit reserva a página padrão para `/`. Corrigido com `views/raiz.py` (página padrão que redireciona para `/INICIO`).
> * **APIs reais:** smoke test ao vivo com 10/10 chamadas no Groq (as 5 chaves em rodízio) e 2/2 no fallback do Gemini; `gemini-3.5-flash-lite` existe e responde (sem 404). Latência média de 1,5 s e 11/12 falas dentro de 30 a 45 palavras.
> * **Calibração do impostor** com partidas ao vivo (detalhes na Etapa 3): de cópia quase literal da sabotagem para insinuação vaga, sem frase-assinatura.
> * **Desempenho:** o perfil do servidor (py-spy) mostrou dois gargalos do próprio Streamlit: o vigia de arquivos (~57% da CPU ao abrir sessões) e o `gc.collect(2)` forçado após cada execução (~80% da CPU nas rajadas de voto). Ambos foram desligados em `.streamlit/config.toml`. Resultado com 15 alunos: partida de 95–168 s (ou travada no reset) para 60 s; CPU do servidor na partida de ~55 s para ~13 s; cada rajada de votos de 2–5 s.
>
> **Pendente (precisa de chaves, celulares ou conta de deploy)**
> * Repetir a calibração em mais partidas ao vivo (foram só 9) e ensaiar a votação com gente de verdade: o impostor pode estar fácil ou difícil demais para o público de vocês.
> * Teste com 2 celulares no 4G pela URL pública e carga de ~30 alunos no servidor de deploy (o teste local usa 1 PC só, com Chrome e servidor disputando CPU).
> * Deploy em URL pública HTTPS e colar os Secrets. O `Dockerfile` existe, mas **ainda não foi construído** (Docker desligado).


1. **Checklist de Segurança e Robustez:**
* Confirmar `html.escape()` em todos os apelidos e textos renderizados com `unsafe_allow_html=True`.


* Confirmar que `data/scenarios.json` e nenhuma chave de API vazam nas telas da plateia (`/Cadastro` e `/Plateia`) nem em logs públicos.


* Confirmar que `HOST_PIN` bloqueia acesso indevido a `/Lobby`, `/Jogo` e `/Auditoria`.


2. **Teste de Ponta a Ponta e Carga Local:**
* Executar 3 partidas completas cobrindo todos os finais: *(a)* acerto no Voto 1, *(b)* erro/empate no Voto 1 + vitória no Voto 2, *(c)* empate/erro no Voto 2 (vitória do sabotador).
* Abrir simultaneamente **15 abas anônimas + 2 celulares no 4G** (via URL pública) testando votação rápida, bloqueio de tela do celular e recarregamento (verificando persistência via `pid`).
* Calibrar prompts em `core/prompts.py` caso o impostor esteja óbvio demais ou tímido demais nos testes reais.
* Testar o botão **"Modo Replay Offline"** simulando ausência de chaves.


3. **Deploy em URL Pública HTTPS (obrigatório para evitar *AP Isolation* do Wi-Fi universitário):**
* **Streamlit Community Cloud ([share.streamlit.io](https://share.streamlit.io)):** Conectar o repositório GitHub e colar em **App Settings → Secrets** (TOML):
```toml
HOST_PIN = "troque-por-um-pin-longo"
GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_API_KEY_1 = "gsk_..."
GROQ_API_KEY_2 = "gsk_..."
GROQ_API_KEY_3 = "gsk_..."
GROQ_API_KEY_4 = "gsk_..."
GROQ_API_KEY_5 = "gsk_..."

GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_API_KEY_1 = "AIza..."
GEMINI_API_KEY_2 = "AIza..."

```


