# Plano adaptável

Use `PLANO.md` na pasta da demanda. Mantenha os identificadores ao mover itens. A seção de escopo contém um requisito ou critério por linha. O texto após os dois pontos integra a versão aprovada. Uma referência na onda usa apenas o ID. A marca de conclusão pode mudar livremente.

Inclua o bloco de [arquitetura](arquitetura.md) no contrato apresentado ao usuário. Neste exemplo, o repositório existente já possui uma referência em `docs/decisoes.md`.

````markdown
# Desconto
```arquitetura
{"api":{"origem":"brownfield","areas":{".":{"responsabilidade":"Calcular descontos","fontes":["docs/decisoes.md"],"regras":{"total":"Calcular o total sem chamadas externas"}}}}}
```
## Escopo aprovado
- R1: Aplicar o desconto indicado na análise.
- A1.1: Para um pedido elegível de R$ 100, o total é R$ 90.
## Fora do escopo
Outras promoções.
## Onda 1 — Cálculo
**Risco:** alto
**Aceite**
- [ ] A1.1
#### T1.1 — Calcular o total
- **Repo:** api
- **Onde:** src/total.py, tests/test_total.py
- **Aceite:** A1.1
- **Teste:** TestTotal
````

Configure cada repo com `configurar PROJ --repo api --caminho CAMINHO --perfil generico` e os comandos próprios do projeto. Confira `configurar --help` para perfis, comandos e permissões. Informe risco baixo, normal, moderado, alto ou crítico. Use o nível mais alto das mudanças da onda ou separe o trabalho sensível. O número de tarefas não determina o risco.

Valide o plano antes de apresentá-lo. Ao registrar a aprovação, o script preserva a cópia do plano e o escopo em `.execucao.json`. Use `plano diff PROJ` para explicar diferenças. Uma alteração textual no escopo protegido exige confirmação. Mantenha explicações técnicas nas tarefas.
