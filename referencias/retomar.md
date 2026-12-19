# Retomada automática

Use `estado reconciliar PROJ` e confira a árvore Git, o histórico de commits, as tarefas e as evidências. A leitura combina o estado salvo com os campos atuais. Não requer comando de migração. Pastas antigas NN - AAAA preservam a convenção original de nomes.

A versão aprovada do escopo tem prioridade. Para o formato anterior, confira a cópia salva com o hash da aprovação. Na ausência da cópia, os selos do documento ou da parte comum e da onda podem comprovar o trabalho autorizado. Conserve os identificadores antigos. Não invente texto ausente nem use a mera existência de um commit como aprovação.

Se um item ficar incerto, peça apenas a informação necessária. Prossiga com os itens independentes e comprovados. Preserve ondas concluídas, autorizações revogadas, prazos e o histórico de decisões. Nunca reative uma permissão expirada. Para uma base Git ausente, esclareça a origem antes de associar evidências.

Na ausência de contrato ou diante de fontes alteradas, preserve o histórico e prepare apenas a área afetada antes da próxima alteração funcional. Veja [Arquitetura](arquitetura.md).

## Commits anteriores à adoção da governança

Quando uma onda já estava aberta antes da primeira aprovação arquitetural, preserve a base, as tarefas e as provas existentes. Use o procedimento abaixo apenas para reconciliar os commits sem vínculo entre a base original e o HEAD registrado na primeira preparação da área. Para trabalho posterior, mantenha o fluxo normal.

1. Rode `vincular PROJ --tarefa T11.2 --historico` com a tarefa real. É uma simulação. Confira o repositório, a tarefa, o intervalo, os commits, os eventos e as versões agrupadas no manifesto. O campo `atuais` mostra os objetos Git locais atuais. `foto` identifica também as fontes externas vigentes, cuja versão histórica não é deduzida pelo Git de outro repositório.
2. Entregue o manifesto e o plano ao revisor independente. Para cada commit, examine o diff e leia as fontes históricas com `git show HASH:caminho`. Compare as versões com as regras atuais, inclusive instruções locais removidas. Identifique mudanças de obrigação e procure violações remanescentes na entrega. Se faltar comprovação relevante, mantenha a reconciliação pendente.
3. O revisor registra o resultado com `revisao arquitetura PROJ --repo api --area . --etapa historico --tarefa T11.2 --lote SELO --revisor IDENTIFICACAO --veredito APROVADA --diferenca "VERSAO=análise da mudança e impacto" --prova "REGRA=arquivo:linha conclusão fundamentada"`. Substitua os exemplos pelos dados reais. Repita `--diferenca` para cada chave de `versoes` e `--prova` para cada regra vigente. Cite ao menos um arquivo de implementação do lote. Uma reprovação usa `REPROVADA` e não vincula commits.
4. A aprovação registra a revisão e todos os vínculos do lote na mesma atualização de estado. Mudanças no lote exigem nova simulação. Confira `fechar-onda PROJ 11 --simular`. Suítes, revisão por risco, eventos posteriores ao marco e parecer integral continuam obrigatórios quando aplicáveis.

O procedimento exige árvore limpa, branch configurada, base original, uma área e uma tarefa cujo campo Onde cubra todo o lote. Recusa merges sem vínculo, dispensas, fontes locais irrecuperáveis e verificadores cuja execução histórica não possa ser comprovada. Não recue a base, remova verificadores ou troque as regras para forçar a aprovação.
