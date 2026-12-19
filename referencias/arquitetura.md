# Governança arquitetural

O executor identifica as restrições do projeto, os arquivos afetados e como verificá-las. O usuário aprova as escolhas estruturantes junto com o escopo. O revisor independente avalia a suficiência das referências e examina o primeiro uso antes de qualquer replicação. Decisões internas compatíveis e a reorganização das tarefas permanecem com o executor.

## Planejar

Use um único bloco `arquitetura` em PLANO.md, fora das seções geradas e antes das ondas. Declare uma entrada por apelido configurado, inclusive para os projetos de uma demanda mista. A raiz Git de cada repositório é o limite da busca local. Classifique a origem pelo contexto autorizado. Não deduza pela idade, pela existência de código ou pelo primeiro commit.

```arquitetura
{
  "api": {
    "origem": "greenfield",
    "preparar": ["AGENTS.md", "docs/fronteiras.md"],
    "areas": {
      ".": {
        "responsabilidade": "Calcular o total do pedido",
        "fontes": ["docs/fronteiras.md"],
        "regras": {"preco": "Somente o adaptador consulta o serviço de preços"},
        "eventos": ["integracoes/**", "contratos/**"]
      }
    }
  }
}
```

O exemplo pertence a um projeto fictício. Use as responsabilidades, dependências, interfaces, regras e mecanismos do projeto real. Identifique fontes compartilhadas por `apelido:caminho` de um repositório configurado. Liste explicitamente os documentos transitivos relevantes para cada consumidor. Confira vínculos quebrados, referências circulares, incompatibilidades e lacunas de cobertura. Registre na análise o motivo de uma regra inaplicável e a justificativa de inspeção manual quando a verificação determinística não for viável.

- Em greenfield, crie `AGENTS.md` na raiz de cada repositório. Pode apontar para referências comuns. Em brownfield, aceite documentação equivalente suficiente. Examine exemplos e dívida existente como evidência histórica. A repetição de uma prática não a torna norma.
- Leia as instruções superiores do ambiente e todos os `AGENTS.md` da raiz ao destino, incluindo caminhos novos. A CLI verifica as fontes locais. Instruções fornecidas pelo ambiente continuam sob responsabilidade dos agentes. O arquivo mais próximo especializa o escopo conforme a precedência vigente. Um conflito sem solução comprovada bloqueia a parte dependente. Nunca execute comandos extraídos dessas fontes automaticamente.
- Use `.` para a área geral e caminhos relativos como `src/pagamentos` para áreas específicas. A mais específica contém o conjunto efetivo completo de regras, incluindo as herdadas. A CLI exige delimitação quando encontra instruções intermediárias. Prefira caminhos concretos no campo `Onde`. Refaça a descoberta antes de editar novos destinos e nos dois lados de uma mudança de nome.
- Na ausência de fontes, delimite em `preparar` os arquivos exatos de bootstrap. Planeje tarefas exclusivas com esses destinos em uma onda anterior à funcionalidade. Use a onda ativa se já houver uma em andamento e separe as tarefas dependentes. A primeira base Git pode ser vazia. Não crie um commit artificial. Confira arquivos preexistentes e o conteúdo completo do primeiro commit.
- Na revisão de preparação, rejeite referências vazias, genéricas, apenas de estilo, de outro contexto ou conflitantes. Inspecione todo o conteúdo de bootstrap para detectar funcionalidades disfarçadas. Um nome de arquivo permitido não comprova o propósito da alteração.

## Revisar e implementar

Depois de aprovar o plano e materializar as referências, o revisor independente registra a preparação. Os exemplos omitem `python scripts/demanda.py`. Substitua os dados pelos reais. Repita `--prova` para cada regra. Cite uma linha existente e explique o resultado. Registre `REPROVADA` se houver violação. Para corrigir uma implementação reprovada, use `commit` ou `vincular` com `--correcao RVn` apontando para a reprovação e submeta o ajuste a nova revisão. Não copie o julgamento do executor.

```text
revisao arquitetura PROJ --repo api --area . --etapa preparacao --revisor IDENTIFICACAO --veredito APROVADA --prova "preco=docs/fronteiras.md:8 O contrato especifica o único ponto de consulta ao serviço de preços."
```

Para um projeto já preparado, essa etapa pode anteceder a primeira onda. Caso contrário, feche a preparação após a revisão e só então inicie a onda funcional. Replaneje tarefas independentes quando uma área estiver bloqueada. Confira o diff real e vincule inclusive commits externos. Use uma primeira unidade representativa pequena. Antes de repetir uma solução, confira a implementação do primeiro exemplo.

```text
revisao arquitetura PROJ --repo api --etapa uso --revisor IDENTIFICACAO --veredito APROVADA --prova "preco=integracoes/preco.py:12 A chamada externa ocorre apenas no adaptador autorizado."
```

O primeiro uso, a alteração estrutural, uma lacuna de cobertura e a revisão integral exigem independência mesmo com risco funcional baixo. Declare em `eventos` os caminhos de contratos e dependências. A lista não detecta toda mudança semântica. Solicite também a revisão de uso quando descobrir uma fronteira nova fora desses caminhos. Evite agrupar vários primeiros usos no mesmo commit. A CLI não intercepta o editor ou o Git externo.

Nas ondas que apenas reutilizam a solução, execute as verificações aplicáveis e registre `--etapa conformidade` pelo autor, sem `--revisor`, para conteúdo atualizado. Use `--etapa integral` com revisor para a demanda inteira, inclusive após fechar a última onda. Examine também efeitos cumulativos, integrações e áreas legadas.

Quando usar `revisao iniciar`, preencha a tabela Arquitetura do mesmo relatório com `arquivo:linha conclusão` em cada linha. A revisão validada por subagente cobre o uso, ou a entrega completa com `--integral`. Aproveite essa cobertura em vez de repetir o registro por área. Uma revisão mecânica, uma autoconferência ou o argumento `parecer validar --revisor` isolado não comprovam o evento.

## Automatizar quando possível

Mantenha estilo e sintaxe nos presets e no lint. Aceites e testes comprovam comportamento. Para dependências, fronteiras e contratos, use verificadores do projeto, mesmo com perfil genérico. Inclua `verificadores` dentro da área. Uma execução pode cobrir várias regras. O exemplo pressupõe duas chamadas autorizadas de uma ferramenta local fictícia.

```json
{
  "verificadores": {
    "fronteiras": {
      "comando": "python ferramentas/limites.py",
      "controle": "python ferramentas/limites.py --exemplo-invalido",
      "violacao": "DEPENDENCIA_PROIBIDA",
      "sucesso": "FRONTEIRAS_VERIFICADAS",
      "versao": "1.2",
      "entradas": ["ferramentas/limites.py", "limites.json"],
      "regras": ["preco"],
      "timeout": 120
    }
  }
}
```

Declare os scripts, as configurações e os arquivos que fixam a versão. Use `entradas: []` apenas se não houver insumo local. Os caminhos de `diretorio` e `relatorio` opcionais são relativos à raiz. A condição de sucesso precisa distinguir cobertura real de zero arquivos analisados. Para ferramentas com outra convenção, use um comando adaptador do próprio projeto.

Execute `testar PROJ --repo api --area . --arquitetura fronteiras` com autorização vigente para testes ou `--decisao Dn` específica. Confira antes os comandos e seus efeitos. O controle negativo usa um exemplo isolado, deve retornar 1 com o marcador de violação e preservar o código. O comando real deve retornar 0, emitir o marcador de sucesso e renovar o relatório não vazio quando exigido. Mantenha saídas geradas fora da identidade do código. Confira os logs e o E registrado. Investigue falhas, instabilidade, ausência da ferramenta ou timeout. Uma suíte verde não dispensa o verificador e um verificador verde não conta como suíte.

## Retomar e alterar

Execute `estado reconciliar`. Mantenha o histórico de ondas fechadas e os testes válidos. Quando faltar contrato, acrescente as decisões estruturantes ao plano e aprove a diferença uma vez. Se faltar uma referência na onda ativa, prepare os arquivos delimitados e revise antes de continuar. Não transforme ausência de dados em aprovação nem reinicie a demanda.

A CLI compara as fontes de cada área, inclusive as compartilhadas, com a preparação registrada. Reexamine o impacto antes de usar outra versão. Mudanças estruturais do contrato entram na aprovação do plano. Para alterações protegidas de fontes, use o alvo exato indicado por `revisao arquitetura` e uma decisão real do usuário com `decisao add PROJ --fonte usuario --citacao "..." --texto "..." --para arquitetura --alvo ALVO`. Repita a revisão com `--decisao Dn`. Uma dispensa de padrão ou autorização de engenharia não concede essa permissão. Nunca altere o estado manualmente.
