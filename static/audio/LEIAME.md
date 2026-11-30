# Músicas do Telão

Coloque aqui os arquivos de música. O nome decide onde toca (extensões aceitas: `.mp3`, `.ogg`, `.wav`, `.m4a`):

| Arquivo      | Toca em                                              | Se não existir        |
|--------------|------------------------------------------------------|-----------------------|
| `lobby`      | Lobby e votação de cenário                           | usa `jogo`            |
| `jogo`       | Rodadas de falas, interrogatório e resultado         | fica sem música       |
| `votacao`    | Votações (interrogatório, 1ª demissão e final)       | usa `jogo`            |
| `crise`      | Rodada de crise                                      | usa `votacao`, `jogo` |
| `vitoria`    | Auditoria quando a turma vence                       | fica sem música       |
| `derrota`    | Auditoria quando o sabotador vence                   | fica sem música       |

Exemplo: `static/audio/lobby.mp3`. Os **efeitos sonoros** não precisam de arquivo (são gerados no navegador).

**Sem arquivo também há música:** o navegador gera uma música de fundo para `lobby`, `jogo`, `votacao` e `crise`
(a Auditoria só tem o efeito de vitória ou derrota). Quando existe um arquivo para a fase, ele toca no lugar
da gerada. O botão **🎵 Música de fundo** na barra lateral desliga tanto a gerada quanto a de arquivo.

- Use arquivos pequenos (de preferência abaixo de 3 MB) e que se repitam bem, porque tocam em loop.
- Escolha só músicas com licença livre: Pixabay Music, FreePD (domínio público) ou Incompetech
  (exige dar crédito ao autor). **Não use a trilha nem os sons originais do Among Us** (têm direitos autorais).
- Tudo que estiver nesta pasta fica público na URL do app (`/app/static/audio/...`).
- O som já começa ligado. O Host desliga em **🔊 Som** na barra lateral se não quiser; o navegador só toca depois de um clique na página (o Host já clica no PIN e em Iniciar Sala).
- Para valer no deploy, os arquivos precisam estar no repositório (`git add static/audio/`).
