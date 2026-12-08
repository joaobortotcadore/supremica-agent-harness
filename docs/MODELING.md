# Modelagem pelo Supremica Agent Harness

O fluxo é: requisitos → eventos → plantas e especificações → `.wmod` → verificações → síntese do supervisor. A ferramenta cria o XML nativo e chama o Supremica para os cálculos.

## Construir por comandos

Na raiz do repositório:

```powershell
.\supremica.cmd model new motor.wmod --name MotorControl
.\supremica.cmd event add motor.wmod ligar --kind controllable
.\supremica.cmd event add motor.wmod desligar --kind uncontrollable
.\supremica.cmd automaton add motor.wmod Motor --kind plant
.\supremica.cmd state add motor.wmod Motor Parado --initial --marked
.\supremica.cmd state add motor.wmod Motor Ligado
.\supremica.cmd transition add motor.wmod Motor Parado ligar Ligado
.\supremica.cmd transition add motor.wmod Motor Ligado desligar Parado
```

As edições salvam no próprio arquivo, escrevendo um temporário antes de substituir o original. Duplicatas, referências inexistentes e transições conflitantes são rejeitadas. `model new` não substitui arquivos existentes.

Para alterar marcação e estado inicial:

```powershell
.\supremica.cmd state set motor.wmod Motor Ligado --marked
.\supremica.cmd state set motor.wmod Motor Ligado --no-marked
.\supremica.cmd state set motor.wmod Motor Ligado --initial
.\supremica.cmd state set motor.wmod Motor Parado --initial
```

`--initial` transfere a condição inicial para o estado escolhido nesse autômato; `--no-initial` remove a condição. `--marked` adiciona a proposição `:accepting`; `--no-marked` remove essa marcação. Outros atributos são preservados.

Para corrigir uma transição:

```powershell
.\supremica.cmd transition remove motor.wmod Motor Parado ligar Ligado
.\supremica.cmd transition add motor.wmod Motor Parado ligar Ligado
.\supremica.cmd model show motor.wmod --json
```

## Alfabeto das especificações

Este exemplo proíbe `ligar` em todos os estados da especificação:

```powershell
.\supremica.cmd automaton add motor.wmod NuncaLigar --kind spec
.\supremica.cmd state add motor.wmod NuncaLigar Seguro --initial --marked
.\supremica.cmd automaton alphabet motor.wmod NuncaLigar ligar
.\supremica.cmd synthesize motor.wmod -o motor-supervisor.wmod --json
```

O evento está no alfabeto da especificação, mas não tem transição habilitada. Se ele fosse simplesmente omitido do alfabeto, poderia ficar fora do escopo dessa restrição. `automaton alphabet` substitui o bloco explícito do grafo; eventos usados nas transições também integram o alfabeto compilado.

## Construir por JSON

[examples/machine.json](examples/machine.json) fornece um exemplo completo. Campos aceitos:

| Elemento | Campos |
| --- | --- |
| Modelo | `name`, `events`, `automata` |
| Evento | `name`, `kind`: `controllable` ou `uncontrollable` |
| Autômato | `name`, `kind`: `plant` ou `spec`, `states`, `transitions`, opcional `alphabet` |
| Estado | `name`, opcionais `initial` e `marked`, booleanos com padrão `false` |
| Transição | `source`, `event`, `target` |

A geração exige um estado inicial por autômato, nomes únicos por escopo, eventos declarados e transições determinísticas. Campos desconhecidos são rejeitados. Use o Supremica para a validação semântica adicional:

```powershell
.\supremica.cmd model build examples/machine.json -o machine.wmod
.\supremica.cmd verify machine.wmod nonblocking --json
.\supremica.cmd verify machine.wmod controllable --json
.\supremica.cmd synthesize machine.wmod -o machine-supervisor.wmod --json
.\supremica.cmd model show machine-supervisor.wmod --json
.\supremica.cmd verify machine-supervisor.wmod nonblocking --json
```

Use `--overwrite` em `model build` ou `synthesize` para substituir uma saída existente.

## Instruções para uma IA

1. Liste os eventos e justifique quais podem ser desabilitados pelo controlador. Eventos físicos incontroláveis não podem ser impedidos pelo supervisor.
2. Modele comportamentos possíveis nas plantas e restrições desejadas nas especificações. Eventos de mesmo nome sincronizam os autômatos.
3. Justifique o estado inicial e os estados marcados de cada autômato. Marcação representa conclusão ou operação aceitável; não significa simplesmente segurança.
4. Declare explicitamente o alfabeto das restrições quando houver eventos proibidos em todos os seus estados.
5. Gere o JSON, construa o `.wmod`. Execute verificações com `--json` e examine resultados e contraexemplos.
6. Se a controlabilidade falhar, examine o contraexemplo. Não altere artificialmente a controlabilidade de um evento físico. A síntese pode restringir ações controláveis anteriores para evitar a situação.
7. Sintetize um supervisor não vazio e confira cenários permitidos e proibidos, além da possibilidade de completar tarefas. Uma verificação do supervisor isolado não substitui a análise dos requisitos do sistema físico.
8. Entregue o JSON, o modelo, o supervisor, as justificativas e os resultados. Esclareça requisitos ambíguos antes de assumir comportamentos críticos.

Prompt sugerido:

> Leia docs/MODELING.md e examples/machine.json. A partir dos requisitos abaixo, crie plantas e especificações FSM, justifique eventos controláveis/incontroláveis e estados marcados, gere o JSON e use supremica.cmd para construir, verificar e sintetizar o supervisor. Confira os cenários permitidos e proibidos e entregue os arquivos e resultados. Requisitos: [...].

## Desenho e limites

Abra o `.wmod` no editor e dê dois cliques no componente à esquerda: Machine, RequireReset ou sup. A visão geral do módulo não mostra automaticamente o interior dos autômatos.

```powershell
.\supremica.cmd model layout machine.wmod
.\supremica.cmd model layout machine-supervisor.wmod --force
```

Sem `--force`, somente geometrias ausentes são preenchidas; com `--force`, as posições são reorganizadas. Reabra o arquivo no editor. A organização básica inclui estados, rótulos, setas iniciais, transições de ida/volta e laços.

A edição cobre FSMs simples e a marcação `:accepting`. Não há criação de variáveis, guardas/ações, instâncias ou exclusão de estados/eventos/autômatos. A geração de código executável para sensores e atuadores é uma etapa posterior ao supervisor.
