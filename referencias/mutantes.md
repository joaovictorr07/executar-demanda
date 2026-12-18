# Testes de mutação opcionais

O autor e o revisor escolhem quando introduzir uma falha deliberada em uma cópia isolada para avaliar se os testes a detectam. Não há quantidade mínima ou cota por aceite. O resultado ajuda a investigar a qualidade da evidência.

1. Confira a autorização de testes. Execute `mutante preparar PROJ --repo api --autor` para uma investigação do autor. Para uma revisão em andamento, o revisor usa o mesmo comando sem `--autor`.
2. Escolha uma mudança plausível. Por exemplo, compare `>` com `>=` no limite de desconto. Use `mutante aplicar --help` para informar a sessão, arquivo, linha, valores, aceite e seleção de testes.
3. Confirme que os testes passaram antes da mutação. Investigue sobreviventes e diferencie equivalência, regressão, teste insuficiente e falha ambiental. Não confunda erro de infraestrutura com detecção do defeito.
4. Execute `mutante limpar PROJ --sessao S1` para a sessão usada. Preserve as evidências relevantes. Resultados do autor não substituem revisão independente.

## Paridade como oráculo

Numa migração, o oráculo pode ser a comparação com o legado em vez da suíte:

```powershell
demanda.py mutante aplicar … --comando 'python <pasta do projeto>/ferramental/comparar.py <ref> <saida-gerada-no-scratch> --modo chave --chave 1 --tolerancia 0.01 --excecoes …' --codigos-morto 1
```

O `--comando` roda dentro do scratch (`{scratch}` é substituído pelo caminho). Exit 0 é
sobrevivente, os códigos de `--codigos-morto` são morto, o resto é inválido. **Exige `--decisao D<n>`
do usuário** (finalidade `oraculo`), e o texto do comando fica no registro do mutante: um `grep`
qualquer "mataria" qualquer mutação sem teste nenhum. Por isso o morto por oráculo **não prova aceite
que tem teste automatizado**: serve ao aceite que não tem. Timeout
(exit 124) não é morte: vira inválido. E o scratch não pode mudar entre a rodada limpa e os mutantes:
arquivo rastreado alterado fora do mutante em curso recusa o seguinte (`mutante limpar` e `preparar`).
