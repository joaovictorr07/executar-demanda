---
name: executar-demanda
description: Planejar, executar e retomar demandas de software com escopo aprovado, organização adaptável, validação por risco e revisão independente.
---

# Executar demanda

Use a pasta, os repositórios e as branches indicados pelo usuário. Não infira requisitos, decisões, aprovações, destinos ou permissões. Respeite as instruções aplicáveis do ambiente e do projeto. Em planejamento, faça apenas a análise e a proposta. Aguarde a autorização para implementar.

Localize a raiz que contém `scripts/demanda.py` (na distribuição aninhada, suba dois níveis). Execute `python scripts/demanda.py --help` a partir dessa raiz. Nos exemplos, PROJ representa o caminho absoluto da demanda. O script mantém `.execucao.json` e os blocos gerados. Não os edite manualmente.

## Governança arquitetural

Siga [Arquitetura](../../referencias/arquitetura.md) no planejamento e na retomada. Declare a origem, as áreas, referências, regras e verificadores de cada repositório no plano. Em greenfield, prepare `AGENTS.md` na raiz. Em brownfield, confira as referências equivalentes. Leia as instruções aplicáveis da raiz a cada destino antes de editar. Sem cobertura suficiente, limite o trabalho afetado ao bootstrap autorizado. Inclua decisões estruturantes na aprovação inicial.

Exija revisão independente na preparação, no primeiro uso antes de replicar, em mudanças estruturais, lacunas e na entrega integral. Combine com a revisão por risco quando possível. Em todas as ondas, valide arquitetura separadamente de estilo e comportamento. Use as ferramentas do projeto e registre a conformidade. Nunca reduza a cobertura para passar no gate.

## Ao iniciar ou retomar

- Se já houver estado, execute `estado reconciliar PROJ`. Confira Git, plano, análise, decisões, aprovações e pendências. Preserve alterações alheias. Continue o trabalho comprovadamente autorizado, inclusive quando faltar informação sobre outra parte. Consulte apenas lacunas relevantes. Veja [Retomada](../../referencias/retomar.md).
- Para uma demanda nova, identifique a necessidade, os limites e os critérios observáveis. Prepare o [plano](../../referencias/planejar.md), configure os repositórios e execute `validar-plano PROJ`. Apresente o escopo e peça aprovação inicial se ainda faltar.
- Registre uma aprovação inequívoca com `aprovar-plano PROJ --citacao "Aprovo"`, usando a resposta real. Uma resposta curta vale quando o contexto identifica a versão. Ressalvas, silêncio ou perguntas não autorizam mudanças. Não capture a conversa. Registre só decisões relevantes à retomada, conforme [Formatos](../../referencias/formatos.md).
- Você pode alterar estratégia, tarefas, sequenciamento e ondas. Preserve os identificadores e a cobertura do escopo. Se precisar alterar requisitos, limites ou critérios, mostre a diferença e obtenha decisão explícita antes de executar a parte afetada.

## Durante a execução

Avalie a consequência de uma falha e a dificuldade de reversão. Registre o risco na onda e reavalie quando o impacto mudar. Trate como alto o risco de perda de dados, falha de segurança, cobrança indevida, quebra de regra crítica ou indisponibilidade relevante. Para efeitos externos e operações sensíveis, confira a autorização e seus limites antes de agir. Não presuma permissão para banco, publicação, push, deploy ou operações destrutivas.

- Inicie uma onda por vez. Escolha os testes direcionados, a ordem e a divisão do trabalho. Faça commits locais coerentes por unidade lógica, com mensagens somente em PT-BR. Agrupe tarefas relacionadas ou divida uma tarefa entre commits. Veja [Execução](../../referencias/executar-onda.md).
- Investigue falhas, corrija regressões e avance no trabalho independente. Preserve evidências de falhas anteriores e comprove que não pioraram nem afetam o aceite. Exceções técnicas dependem de confirmação do revisor.
- Para mudanças de alto risco, antes de fechar a onda, exija a suíte completa dos repositórios afetados e uma [revisão independente](../../referencias/revisor.md). Fora desses casos, escolha verificações proporcionais ao impacto. [Testes de mutação](../../referencias/mutantes.md) são opcionais para autor e revisor, sem cotas.
- Marque critérios apenas com evidência. Use `fechar-onda PROJ N --simular` para diagnosticar pendências quando útil. Feche com `fechar-onda PROJ N`. Prossiga dentro do escopo autorizado sem pedir nova aprovação a cada onda.

## Ao encerrar

Exija suíte completa e revisão independente da demanda inteira. Avalie o reaproveitamento separadamente por cobertura e conteúdo. Uma revisão local não cobre automaticamente o restante. Solicite um revisor novo e independente quando faltar cobertura. Não apresente autoconferência como revisão independente.

Produza o [parecer](../../referencias/parecer.md). Informe o que foi verificado, o que ficou pendente, riscos, exceções e decisões que ainda dependem do usuário. Se uma verificação obrigatória for inviável, tente recuperar o ambiente e avance no trabalho possível. Para encerrar com ressalvas, explique o risco e obtenha autorização explícita específica. Sem ela, mantenha a validação pendente. Não declare sucesso de um teste ausente ou reprovado.

Consulte [Painel](../../referencias/painel.md), [Lições](../../referencias/licoes.md) e [Problemas](../../referencias/problemas.md) conforme a necessidade.
