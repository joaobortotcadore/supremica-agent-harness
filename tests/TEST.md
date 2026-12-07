# Validação do Supremica Agent Harness

Rode `make init` antes. Os testes usam os JARs reais em `waters/windows/waters` (Windows) ou `waters/linux/waters` (Linux), o exemplo JSON e o modelo existente `modelling/sampleExhauster/sampleExhauster.wmod`. Não simulam resultados de análise.

```powershell
python -m unittest discover -s tests -v
```

Cobertura:

- Diagnóstico e inspeção a partir de outro diretório.
- Verificação positiva de não bloqueio e negativa de controlabilidade, com contraexemplo.
- Contagem, produto síncrono, síntese, releitura e proteção contra sobrescrita.
- Arquivo inexistente, XML inválido, timeout e algoritmo não suportado.
- Ajuda e passagem de argumentos para a CLI nativa do Supremica.
- Modelo JSON completo, síntese e cenário `start → finish → reset`; `start` fica desabilitado enquanto aguarda reset.
- Construção incremental, estado inicial, marcação, remoção de transições e alfabeto explícito que impede `on`.
- Rejeição de definições inválidas sem substituir o arquivo original.
- Geometria de estados, rótulos, setas e transições; preservação do comportamento após layout.

Não cobre todas as combinações de algoritmos, modelos grandes, interação visual automatizada, instalação via pip ou geração de firmware. Os artefatos dos testes são temporários.

## Resultado — 2026-11-02

Windows, Python 3.13, Java 1.8.0_391 (32 bits), Waters/Supremica IDE 2.7.1 em `waters/windows/waters`.

```text
test_build_json_and_controller_behavior ... ok
test_sync_count_and_synthesis_roundtrip ... ok
test_doctor_and_inspect_from_another_directory ... ok
test_graphical_layout ... ok
test_incremental_modeling_and_explicit_alphabet ... ok
test_invalid_definition_preserves_existing_model ... ok
test_invalid_files_timeout_and_unsupported_algorithm ... ok
test_native_help_and_passthrough ... ok
test_positive_and_negative_verification ... ok

Ran 9 tests in 14.137s
OK
```

A síntese real produziu o supervisor esperado com 3 estados, com geometria, e exigiu reset antes de novo start. O exemplo sampleExhauster produziu supervisor com 4 estados.
