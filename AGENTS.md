# Guia para agentes

Este repositório é uma CLI para criar modelos Waters (`.wmod`) e rodar verificação e síntese de supervisores com o motor real do Supremica. Nenhum resultado é simulado.

## Primeiro uso
1. `make init` (Windows sem make: `.\make init`) baixa o Waters/Supremica para `waters/`. É preciso Java 8+ no PATH.
2. `python supremica.py doctor` confirma o ambiente.

## Fluxo de trabalho
- Modele via JSON: `python supremica.py model build definicao.json -o modelo.wmod` (formato em `docs/MODELING.md` e `examples/machine.json`).
- Verifique: `python supremica.py verify modelo.wmod nonblocking --json` (ou `controllable`, `deadlock`, ...).
- Sintetize: `python supremica.py synthesize modelo.wmod -o supervisor.wmod --json`.
- Use sempre `--json` para ler os resultados; erros saem como `{"error": ...}` com código de saída 1.
- Saídas existentes só são sobrescritas com `--overwrite`.

## Mapa do código
- `src/supremica_harness/cli.py` define comandos e opções.
- `engine.py` executa o Java; `analysis.py` implementa verify/synthesize/sync/count.
- `modeling/` edita o XML do `.wmod`; `xmlio.py` é a base e `storage.py` salva depois de aplicar `layout.py`.

## Regras
- Rode os testes com `make test` (ou `python -m unittest discover -s tests`); eles usam o motor real e exigem `make init`.
- Não versione `waters/` nem arquivos `.wmod` gerados.
- Ao mexer na geometria do layout, leia os comentários em `modeling/layout.py` e `modeling/editing.py`: formatos aparentemente válidos travam o editor gráfico do Supremica 2.7.1.
