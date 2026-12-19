# Executar demanda

Skill para planejar, implementar e retomar demandas de software. O agente organiza o trabalho dentro do escopo aprovado. A suíte completa e a revisão independente são obrigatórias nas mudanças de alto risco e no encerramento.

A [governança arquitetural](referencias/arquitetura.md) exige preparação antes de funcionalidades, conferência por área em cada onda e revisão independente por evento. Para retomar um plano anterior sem contrato arquitetural, preserve o estado e incorpore as decisões faltantes antes de prosseguir.

## Uso

Disponibilize a pasta inteira da skill no ambiente de agentes. Use Python 3, Git e os comandos de teste dos projetos. A partir da raiz, execute `python scripts/demanda.py --help`. Veja o [fluxo da skill](SKILL.md) e o [exemplo de plano](referencias/planejar.md).

A versão atual não instala nem consulta coletores de conversa. Em instalações antigas, remova apenas as inscrições de `registrar-fala-usuario.py` na configuração externa do ambiente ao atualizar. Os logs históricos ficam preservados. Uma instalação em outra pasta precisa receber a versão atualizada.

## Verificação

Execute `python scripts/autoteste.py` para a suíte da skill, `python scripts/autoteste.py --cenario autonomia` para a política de execução e os testes Windows e `python scripts/autoteste.py --cenario unidades` para as verificações unitárias. Os cenários usam diretórios descartáveis.

Os registros documentam decisões explícitas. Sem captura da conversa, os scripts não autenticam a autoria da resposta nem a independência de quem se identifica como revisor. O agente deve obter a autorização real e delegar a revisão a outra pessoa ou agente.
