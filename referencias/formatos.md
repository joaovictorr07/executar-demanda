# Decisões e registros

Use `decisao add PROJ --fonte usuario --texto "Decisão e alcance" --citacao "Resposta explícita"` para decisões relevantes. Se a fonte for um documento confirmado, identifique o arquivo na decisão e use `--doc arquivo.md`. O script preserva uma cópia. Use `--fonte analise --ref ASSUNTO` ou `--fonte er --ref 2.3` para fontes documentais.

Registre esclarecimentos de negócio, mudanças de escopo, decisões arquiteturais duradouras, riscos aceitos, exceções e permissões específicas. Para uma escolha técnica própria, use `--fonte agente`. Não atribua uma decisão técnica ao usuário. Evite dados sensíveis e transcrições extensas.

As referências D identificam decisões, AP aprovações, E execuções e RV revisões. Preserve finalidade, alvo, revogação e limite de uso. A opção `--autoriza testes` exige permissão real do projeto. Para autorização pontual, use `--para testar --alvo api` com o repositório autorizado. Informe o ID com `--decisao D1` na execução correspondente. A reserva consome a autorização uma vez. Operações sensíveis continuam sujeitas ao escopo de autorização.

O [plano](planejar.md) pode ter uma seção `## Decisões` com os delimitadores `<!-- gerado:decisoes:inicio -->` e `<!-- gerado:decisoes:fim -->` em linhas separadas. O script preenche essa tabela quando presente.
