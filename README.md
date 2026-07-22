# POKER-IA — PokerMind AI

Assistente de estudo de poker **100% offline** — sem API, sem chave, sem conta, sem servidor. Todos os cálculos rodam localmente no seu dispositivo.

## Como usar

Abra `app/index.html` no navegador (duplo clique no arquivo). Não precisa instalar nada nem estar conectado à internet.

## O que está incluído

- **Calculadora de Odds & EV** — pot odds, equity necessária, break-even %, MDF e EV do call, com as fórmulas exibidas passo a passo e veredito explícito (+EV / −EV e por quê).
- **Calculadora de Equity (Monte Carlo)** — sua mão contra a mão ou o range do vilão (`TT+`, `AQs+`, `AKo`, `A2s-A5s`, combos exatos, `random`), com board opcional, win/tie/lose, margem de erro da simulação e distribuição das mãos finais do vilão por categoria.
- **Calculadora de ICM (Malmuth-Harville)** — $EV vs Chip EV para até 10 jogadores, com leitura da pressão de ICM sobre cada stack.
- **Coach offline** — conceitos essenciais (pot odds, MDF, c-bet, check-raise, polarização, SPR, ICM, tilt) no formato definição → quando usar → quando não usar → exemplo, embutidos no app.

## Estrutura

| Caminho | Descrição |
| --- | --- |
| `app/index.html` | Interface do app (abra este arquivo) |
| `app/engine.js` | Motor de cálculo: avaliador de mãos, parser de ranges, Monte Carlo, ICM, odds |
| `prompts/POKERMIND_AI_MASTER_PROMPT.md` | Prompt master / especificação completa do produto |

## Aviso — jogo responsável

Poker envolve variância: nenhuma ferramenta garante resultados. Esta é uma ferramenta de **estudo e revisão pós-sessão** — não a utilize durante mãos em andamento em salas que proíbem assistência em tempo real (RTA); verifique os termos de uso da sua sala. Conteúdo destinado exclusivamente a maiores de 18 anos. Pratique gestão de bankroll conservadora (30–50 buy-ins em cash, 100+ ABIs em MTT) e, se o jogo deixou de ser diversão, procure ajuda profissional.
