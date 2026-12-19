# Revisão independente

Use um revisor novo, sem o raciocínio do autor. Forneça o escopo aprovado, o plano, a base Git, os repositórios e as evidências. No Codex use um subagente quando disponível. No Antigravity e em outros ambientes use o mecanismo de delegação disponível. Se não houver revisor independente, registre a indisponibilidade.

Para uma onda de alto risco, execute `revisao iniciar PROJ N`. Acrescente `--integral` quando a revisão também for cobrir a demanda inteira. Nesse caso, examine todas as ondas, repositórios, critérios, alterações, exceções e pendências. Confira cada linha de “Aceite a aceite” no arquivo gerado. Use `repo:caminho:linha` e trecho literal entre crases ou `evidencia:arquivo` para um artefato local. Cite o valor esperado entre crases e a fonte, como `plano:`, análise, ER ou D. Uma decisão do agente não fornece valor de negócio.

Verifique comportamento, qualidade dos testes, regressões, concorrência e limites da investigação. Use mutação quando ajudar. Informe APROVADA apenas quando cada critério tiver evidência suficiente. Em REPROVADA, indique as lacunas e seus impactos. O autor corrige e solicita nova avaliação sem limite arbitrário de rodadas.

Execute `revisao validar PROJ N`. Para uma falha preexistente, compare o caso, motivo e impacto antes e depois. Se não houver agravamento ou prejuízo ao aceite, o revisor pode acrescentar `--excecao "E2=comparação com a base e justificativa"`. Uma exceção exige evidência. Registre as limitações no relatório.

Quando a revisão integral válida cobrir a entrega, identifique-a no parecer final. Se só existirem revisões parciais, complete a revisão da demanda conforme [Parecer](parecer.md).

Confira a tabela Arquitetura por regra, fonte e caminho real. Rejeite provas genéricas e identifique violações fora dos aceites. Use a revisão por evento também em mudanças de risco baixo. Veja [Arquitetura](arquitetura.md).
