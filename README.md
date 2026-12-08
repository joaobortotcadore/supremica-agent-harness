# Supremica Agent Harness

Ferramenta deste repositório para criar modelos Waters e executar análises e sínteses do Supremica pelo terminal. A modelagem escreve arquivos `.wmod` nativos; compilação, verificações e síntese chamam a classe Java `net.sourceforge.waters.model.analysis.cli.CommandLineTool`. Os algoritmos são executados pelo próprio Supremica.

**Requisitos:** Python 3.10+ e Java 8+ no PATH.

## Configuração inicial (clone novo)

```bash
make init        # alias: make configure
```

Baixa o release oficial do [Supremica](https://github.com/Chalmers-Control-Automation-Mechatronics/Supremica/releases), escolhe o arquivo do seu sistema e da sua JVM (32 ou 64 bits) e extrai em `waters/` (ignorado pelo git). No Windows, sem `make` instalado, use `.\make init` (atalho `make.cmd`) ou `python scripts/configure.py`. Opções: `--force`, `--tag RELEASE_2.8`, `--arch amd64|x86`.

## Como executar

Rode sempre **na raiz do repositório**. Use `supremica.py` em qualquer sistema. O `supremica.cmd` é só um atalho para o `supremica.py` no Windows.

| Sistema | Comando |
| --- | --- |
| Linux / macOS | `python3 supremica.py <comando>` |
| Windows | `.\supremica.cmd <comando>` ou `python supremica.py <comando>` |

Os exemplos abaixo usam o formato Linux. No Windows, troque `python3 supremica.py` por `.\supremica.cmd`.

## Início rápido

```bash
python3 supremica.py doctor                    # confere Java e JARs
python3 supremica.py model build examples/machine.json -o machine.wmod
python3 supremica.py verify machine.wmod nonblocking --json
python3 supremica.py verify machine.wmod controllable --json
python3 supremica.py synthesize machine.wmod -o machine-supervisor.wmod --json
```

- O exemplo é uma máquina (`Machine`) com a especificação `RequireReset`. A especificação exige `reset` após cada ciclo.
- O supervisor resultante tem 3 estados.
- Se o arquivo de saída já existir, adicione `--overwrite` em `model build` e `synthesize`.

## Exemplos por recurso

### Criar modelo passo a passo

```bash
python3 supremica.py model new motor.wmod --name MotorControl
python3 supremica.py event add motor.wmod ligar --kind controllable
python3 supremica.py event add motor.wmod desligar --kind uncontrollable
python3 supremica.py automaton add motor.wmod Motor --kind plant
python3 supremica.py state add motor.wmod Motor Parado --initial --marked
python3 supremica.py state add motor.wmod Motor Ligado
python3 supremica.py transition add motor.wmod Motor Parado ligar Ligado
python3 supremica.py transition add motor.wmod Motor Ligado desligar Parado
```

### Editar estados e transições

```bash
python3 supremica.py state set motor.wmod Motor Ligado --marked        # marcar (--no-marked remove)
python3 supremica.py state set motor.wmod Motor Parado --initial       # trocar estado inicial
python3 supremica.py transition remove motor.wmod Motor Parado ligar Ligado
```

### Especificação que proíbe um evento

```bash
python3 supremica.py automaton add motor.wmod NuncaLigar --kind spec
python3 supremica.py state add motor.wmod NuncaLigar Seguro --initial --marked
python3 supremica.py automaton alphabet motor.wmod NuncaLigar ligar
python3 supremica.py synthesize motor.wmod -o motor-supervisor.wmod
```

### Construir a partir de JSON

```bash
python3 supremica.py model build examples/machine.json -o machine.wmod
```

Formato do JSON em [examples/machine.json](examples/machine.json) e em [docs/MODELING.md](docs/MODELING.md).

### Consultar modelo

```bash
python3 supremica.py model show machine.wmod --json    # estados, eventos, transições
python3 supremica.py inspect machine.wmod              # resumo do XML
python3 supremica.py count machine.wmod --json         # número de estados
python3 supremica.py sync machine.wmod                 # produto síncrono (texto)
```

### Verificar propriedades

```bash
python3 supremica.py verify machine.wmod nonblocking
python3 supremica.py verify machine.wmod controllable
python3 supremica.py verify machine.wmod deadlock
```

Propriedades: `nonblocking`, `controllable`, `deadlock`, `language-inclusion`, `diagnosable`, `coobservable`, `loop`. Para `deadlock` e `loop`, `satisfied: true` significa que não há deadlock/loop.

### Sintetizar supervisor

```bash
python3 supremica.py synthesize machine.wmod -o machine-supervisor.wmod
python3 supremica.py synthesize machine.wmod -o sup.wmod --algorithm mono --stats
```

### Desenhar no editor (layout)

```bash
python3 supremica.py model layout machine.wmod            # só completa o que falta
python3 supremica.py model layout machine.wmod --force    # refaz o desenho
```

No Waters/Supremica, abra o `.wmod` e dê dois cliques no autômato na lista **Components** (a visão geral do módulo pode aparecer vazia). Feche e reabra o arquivo depois de alterar o layout.

### CLI nativa do Supremica

```bash
python3 supremica.py native-help --algorithm mono --operation synth
python3 supremica.py native -- -mono -synth -stats -o native-supervisor.wmod machine.wmod
```

## Opções globais

| Opção | Função |
| --- | --- |
| `--json` | Saída em JSON |
| `--home DIR` | Pasta do Waters/Supremica (ou variável `SUPREMICA_HOME`) |
| `--java EXE` | Executável do Java (ou variável `SUPREMICA_JAVA`) |
| `--heap 1g` | Memória da JVM (padrão `512m`) |
| `--timeout 300` | Limite em segundos (padrão 120) |

Os JARs são achados automaticamente em `waters/` (criada por `make init`).

## Resultado e códigos de saída

- `satisfied` é o resultado lógico da propriedade; `stdout` traz detalhes e contraexemplos.
- Propriedade falsa retorna código `0` (a análise terminou). Erro retorna `1`. Interrupção retorna `130`.

## Limites

Só modela FSMs simples. Não há EFSM (variáveis, guardas, ações, instâncias). O resultado é um autômato supervisor. Integração com sensores/atuadores e firmware são etapas posteriores.

## Instalação opcional

```bash
python3 -m pip install -e .
supremica-cli --help
```

Cria o comando `supremica-cli`, equivalente a `supremica.py`.

## Testes

```bash
python3 -m unittest discover -s tests -v
```

Detalhes em [docs/TESTING.md](docs/TESTING.md).

## Estrutura do repositório

```
src/supremica_harness/   código da CLI
  cli.py                 argparse, dispatch e prompt interativo
  engine.py              localiza o Waters/Java e executa a CLI nativa
  analysis.py            verify, synthesize, sync e count
  inspection.py          resumo da estrutura XML
  modeling/              edição de .wmod (xmlio, editing, layout, storage, build, describe, commands)
tests/                   testes de integração com o motor real
docs/                    MODELING.md e TESTING.md
examples/                definições JSON de exemplo
scripts/configure.py     baixa e prepara o Waters/Supremica (make init)
AGENTS.md                guia para agentes de IA
```

Também funciona como módulo: `PYTHONPATH=src python -m supremica_harness <comando>`.
