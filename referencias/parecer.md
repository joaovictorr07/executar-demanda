# Parecer de liberação

Use `parecer iniciar PROJ` depois de concluir as ondas. Confira o histórico de todos os repositórios tocados. Para cada critério, identifique evidência, achados, limites e validação da versão atual. Examine as exceções técnicas e os riscos. Liste condições abertas com identificadores C1, C2 e assim por diante.

- A suíte completa é verificada por repositório. Evidências válidas de versões equivalentes podem ser reutilizadas. Uma execução focal isolada não substitui a suíte.
- Com uma revisão integral válida, use `parecer validar PROJ`. Se faltar cobertura, o revisor independente deve avaliar a demanda completa e executar `parecer validar PROJ --revisor IDENTIFICAÇÃO`. Registre no documento o trabalho realizado. Use `--excecao "E2=evidência da comparação"` somente após examinar a falha.
- Use GO quando a entrega estiver validada. Use GO COM CONDIÇÕES para condições explícitas e NO-GO para impedimentos. Uma reprovação ou regressão exige tratamento. A identificação de um revisor não reverte uma reprovação.

## Ressalvas por indisponibilidade

Quando uma verificação obrigatória permanecer inviável, informe a lacuna e o risco. Avance no trabalho independente. Aguarde autorização explícita para encerrar com ressalvas. Registre a decisão por `decisao add PROJ --fonte usuario --texto "Risco e limite aceitos" --citacao "Resposta real" --para ressalva --alvo ALVO`. Copie o alvo apontado pelo comando, como `onda-2:suite-api,revisao` ou `demanda:revisao`.

Repita `fechar-onda` ou `parecer validar` com `--ressalva D1`, substituindo D1 pela decisão específica. O parecer requer GO COM CONDIÇÕES e deve apresentar o risco e a decisão. Uma autorização vale para o alvo e a versão registrados. Nunca descreva um teste ausente como aprovado. A decisão não autoriza push, homologação ou deploy.

Confira a revisão integral de arquitetura por área. Um nome em `--revisor` não cobre uma prova ausente. Veja [Arquitetura](arquitetura.md).
