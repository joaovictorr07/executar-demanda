# Execução por risco

Use `python scripts/demanda.py` antes de cada comando abaixo. A pasta PROJ deve ser a escolhida pelo usuário.

1. Confira `estado reconciliar PROJ` e `repos PROJ`. Para trabalhar fora da ordem do plano, escolha a próxima onda independente e rode `iniciar-onda PROJ N`. Preserve o histórico das concluídas.
2. Implemente a unidade lógica e teste de acordo com o impacto. Use `testar PROJ --repo api --classes TestTotal` ou `testar PROJ --repo api --suite-inteira`. Confira a autorização de testes do projeto. Confira também a autorização específica para banco, recursos externos ou dados sensíveis. Para um projeto configurado sem testes automatizados, registre o build como evidência complementar. Se a suíte continuar inviável, peça autorização para encerrar com ressalvas.
3. Confira o índice e inclua apenas os arquivos da unidade. Execute `commit PROJ --tarefa T1.1,T1.2 -m "Corrige o cálculo do total"`. As tarefas devem pertencer à mesma onda ativa e ao mesmo repositório. Um segundo commit pode referenciar uma dessas tarefas. Para registrar um commit já existente use `vincular PROJ --tarefa T1.1 --hash HASH`. Ajuste o campo Onde para representar a estratégia adotada dentro do escopo. Preserve as regras de qualidade específicas do projeto.
4. Em mudanças de alto risco, valide a suíte completa e delegue a [revisão](revisor.md). Para as demais, selecione as verificações úteis. Investigue falhas. Se houver uma exceção técnica, preserve os resultados de comparação com a base para o revisor.
5. Marque os critérios comprovados no plano e registre limites na consolidação. Execute `fechar-onda PROJ N`. Quando uma verificação for inviável, siga o procedimento de [ressalvas](parecer.md). O fechamento da onda não autoriza publicação.

Para investigar uma lacuna sem alterar o repositório principal, consulte [Mutantes](mutantes.md). Para acompanhar progresso e commits sem vínculo, consulte [Painel](painel.md).

Confirme a preparação antes de editar. Submeta o primeiro uso à revisão independente antes de replicar. Registre a conformidade e execute os validadores aplicáveis antes de fechar. Veja [Arquitetura](arquitetura.md).
