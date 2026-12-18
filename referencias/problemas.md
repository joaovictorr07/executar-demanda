# Recuperação

- **Escopo incompleto** — compare a cópia aprovada, os identificadores e as decisões. Consulte apenas lacunas que impeçam a próxima ação. Veja [Retomada](retomar.md).
- **Estado mudou durante a operação** — releia o estado, reconcilie com Git e confira se a operação já ocorreu antes de repetir.
- **Falha de teste** — investigue o primeiro erro, valide o ambiente, compare com a base e corrija regressões. Uma falha preexistente precisa de confirmação independente.
- **Evidência desatualizada** — confira o conteúdo alterado e o alcance da evidência. Refaça o que perdeu validade.
- **Revisão indisponível** — tente outro revisor independente. Se o impedimento persistir, siga [Parecer](parecer.md).
- **Sessão de mutação interrompida** — confira o identificador e execute `mutante limpar PROJ --sessao S1` para a sessão correta. Preserve o trabalho do usuário.
