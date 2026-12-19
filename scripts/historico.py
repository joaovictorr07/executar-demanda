"""Reconciliação em lote de commits anteriores à adoção da governança na onda ativa."""
import json
from pathlib import PurePosixPath

import arquitetura as A
import commit
import comum as C
import plano as P
from arquitetura import exigir


def versao(real, h, caminhos, fontes):
    """Objetos Git da época, inclusive instruções locais removidas posteriormente."""
    nomes = set(fontes)
    for caminho in caminhos:
        nomes.update((d / 'AGENTS.md').as_posix() for d in PurePosixPath(caminho).parents)
    blobs = {}
    for linha in C.git(real, 'ls-tree', '-rz', h, bruto=True).split(b'\0'):
        if not linha:
            continue
        meta, bruto = linha.split(b'\t', 1)
        nome = bruto.decode('utf8', 'surrogateescape')
        if nome in nomes:
            modo, tipo, oid = meta.decode().split()
            exigir(tipo == 'blob' and modo != '120000', 'fonte histórica indireta: ' + nome)
            blobs[nome] = oid
    exigir(blobs, 'sem fonte local recuperável no commit ' + h)
    return blobs


def levantar(pasta, e, tid):
    exigir(tid and ',' not in tid, 'informe uma tarefa para o lote')
    p, t, eo, repo, cfg = commit._tarefa_e_repo(pasta, e, tid)
    b = eo['baseline'][repo]
    oid = t['onda']
    # A versão com governança registra "vazia" inclusive quando há HEAD.
    # Trocar/incluir uma base não pode fazer uma onda moderna parecer legada.
    exigir('vazia' not in b and (b.get('fingerprint') or {}).get('head') == b['head']
           and not eo.get('bases_anteriores') and not eo.get('repos_incluidos')
           and any(oid in ap.get('hash_ondas', {}) and 'arquitetura' not in ap
                   for ap in e['aprovacoes_plano']), 'reconciliação exclusiva de onda legada com base original')
    real = cfg['caminho']
    exigir(not eo.get('tarefas', {}).get(tid, {}).get('sem_commit'), 'tarefa encerrada sem commit')
    exigir(cfg.get('branch') and C.branch_atual(real) == cfg['branch']
           and not C.git(real, 'status', '--porcelain'), 'exige a branch configurada e árvore limpa')
    arq = A.aprovada(e, p, repo)
    onde = P.onde_de(t)
    areas = A.delimitar(A.raiz(e, repo), arq, onde)
    exigir(len(areas) == 1, 'o lote deve pertencer a uma única área')
    nome = next(iter(areas))
    foto = A.retrato(e, repo, arq, nome)
    prep = A.preparada(e, foto)
    exigir(not foto['contrato'].get('verificadores'), 'verificador sem comprovação histórica por commit')
    revisoes = A.historico(e, repo, nome)
    primeira = next(r for r in revisoes if r['etapa'] == 'preparacao')
    corte = primeira['fingerprint'].get('head')
    fp = C.fingerprint(real)
    exigir(primeira.get('onda') == oid and corte and C.eh_ancestral(real, b['head'], corte)
           and C.eh_ancestral(real, corte, fp['head']), 'marco histórico ausente ou fora da linha da onda')
    exigir(revisoes[-1]['veredito'] == 'APROVADA' or revisoes[-1]['etapa'] == 'historico',
           'corrija a reprovação aberta antes da reconciliação')
    evento = eo.get('eventos_arquitetura', {}).get(repo, {}).get(nome)
    if evento and not C.eh_ancestral(real, evento, corte):
        exigir(A.uso_valido(e, foto, evento), 'revise o evento posterior ao marco pelo fluxo normal')
    ligados = set(A.commits_da_onda(e, oid, repo))
    fontes = [x for x in foto['fontes'] if ':' not in x]
    lote = dict(onda=oid, repo=repo, tarefa=tid, area=nome, base=b['head'], corte=corte,
                preparacao=prep['id'], head=fp['head'], conteudo=fp['conteudo'], foto=foto,
                branch=cfg['branch'], padrao=A.selo(cfg.get('padrao')),
                plano=C.hash_da_onda(p.texto, oid), ligados=sorted(ligados), versoes={}, commits={})
    todos = set()
    for linha in C.git(real, 'rev-list', '--reverse', '--parents', '--ancestry-path',
                       b['head'] + '..' + corte).splitlines():
        h, *pais = linha.split()
        if h in ligados:
            continue
        exigir(len(pais) == 1, 'merge exige análise separada: ' + h)
        caminhos = A.nomes_git(real, 'diff-tree', '--no-commit-id', '--no-renames', '-r', '--name-only', '-z', h)
        exigir(caminhos and all(C.casa_padrao(x, onde) for x in caminhos), h + ' fora do Onde da tarefa')
        exigir(A.delimitar(A.raiz(e, repo), arq, caminhos) == areas, 'commit atravessa áreas: ' + h)
        rel = C.Relatorio()
        commit.conferir_externo(e, cfg, h, rel, [])
        exigir(not rel.erros, h + ': ' + '; '.join(rel.erros))
        fontes_git = versao(real, h, caminhos, fontes)
        chave = A.selo(fontes_git)[:16]
        lote['versoes'][chave] = fontes_git
        eventos = [x for x in caminhos if C.casa_padrao(x, foto['contrato'].get('eventos', []))]
        lote['commits'][h] = dict(versao=chave, eventos=eventos, assunto=C.git(real, 'show', '-s', '--format=%s', h))
        todos.update(caminhos)
    exigir(todos, 'nenhum vínculo histórico pendente até o marco')
    lote['atuais'] = versao(real, fp['head'], todos, fontes)
    return lote, fp, arq, eo, todos


def simular(pasta, args, estado):
    exigir(not (args.decisao or args.sem_padrao or args.correcao), 'o lote não admite dispensas')
    lote, *_ = levantar(pasta, estado, args.tarefa)
    print(json.dumps(lote, ensure_ascii=False, indent=2))
    print('Lote: ' + A.selo(lote))
    return 0


def revisar(pasta, args):
    exigir(args.lote and args.diferenca and not args.decisao, 'informe --lote e --diferenca, sem dispensas')
    exigir(A.texto(args.revisor) and args.revisor.strip().casefold() not in ('autor', 'executor', 'auto'),
           'identifique o revisor independente')
    e = C.carregar_estado(pasta)
    lote, fp, cfg, eo, caminhos = levantar(pasta, e, args.tarefa)
    exigir(lote['repo'] == args.repo and lote['area'] == args.area and A.selo(lote) == args.lote,
           'lote divergente ou vencido. Simule novamente')
    diferencas = {}
    for item in args.diferenca:
        chave, _, conclusao = item.partition('=')
        exigir(chave not in diferencas and A.texto(conclusao) and len(conclusao.strip()) >= 16,
               'informe VERSAO=análise da diferença e do impacto')
        diferencas[chave] = conclusao
    exigir(diferencas.keys() == lote['versoes'].keys(), 'examine cada versão histórica')
    exigir(len(set(x.strip().casefold() for x in diferencas.values())) == len(diferencas),
           'fundamente cada versão separadamente')
    foto = lote['foto']
    provas = A.validar_provas(e, foto, cfg, 'uso', args.prova)
    exigir(any(A.caminho_prova(x) in caminhos for x in provas.values()),
           'cite a implementação atual de pelo menos um arquivo do lote')
    repo = args.repo
    real = e['repos'][repo]['caminho']
    exigir(fp == C.fingerprint(real) and foto == A.retrato(e, repo, cfg, args.area)
           and C.branch_atual(real) == lote['branch'] and not C.git(real, 'status', '--porcelain')
           and C.hash_da_onda(C.ler(C.arquivo_plano(pasta)), lote['onda']) == lote['plano'],
           'código ou referências mudaram durante a conferência')
    rid = C.proximo_id(e, 'RV')
    agora = C.agora()
    if args.veredito == 'APROVADA':
        reg = commit._registro(eo, args.tarefa)
        for h, info in lote['commits'].items():
            reg['commits'].append(dict(hash=h, repo=repo, assunto=info['assunto'], em=agora,
                                       vinculado=True, historico=rid, fora_do_onde=[]))
    rv = dict(id=rid, etapa='historico', onda=lote['onda'], area=args.area, revisor=args.revisor,
              veredito=args.veredito, provas=provas, selo=A.selo(foto), fingerprint=fp,
              implementacao=True, commits=A.commits_da_onda(e, lote['onda'], repo),
              validada_em=agora, lote=lote, selo_lote=args.lote, diferencas=diferencas)
    e['repos'][repo]['revisoes_arquitetura'].append(rv)
    C.salvar_estado(pasta, e)
    if args.veredito == 'APROVADA':
        P.registrar_commits(pasta, args.tarefa, [x['hash'][:9] for x in reg['commits']])
    print('%s: %s (%d commits examinados)' % (rid, args.veredito, len(lote['commits'])))
    return 0


def conferir_vinculos(e, eo, repo):
    """Nenhum vínculo retroativo conta sem a aprovação de todo o respectivo lote."""
    grupos = {}
    for tid, tarefa in eo.get('tarefas', {}).items():
        for c in tarefa.get('commits', []):
            if c['repo'] == repo and 'historico' in c:
                grupos.setdefault((tid, c['historico']), set()).add(c['hash'])
    for (tid, rid), hashes in grupos.items():
        rv = next((r for r in e['repos'][repo].get('revisoes_arquitetura', []) if r['id'] == rid), {})
        lote = rv.get('lote', {})
        exigir(rv.get('etapa') == 'historico' and rv.get('veredito') == 'APROVADA'
               and rv.get('revisor') and rv.get('selo_lote') == A.selo(lote)
               and rv['selo'] == A.selo(lote['foto']) and set(rv['provas']) == set(lote['foto']['contrato']['regras'])
               and lote['tarefa'] == tid and lote['repo'] == repo and lote['onda'] == C.onda_ativa(e)
               and lote['base'] == eo['baseline'][repo]['head']
               and set(lote['commits']) == hashes and set(rv.get('diferencas', {})) == set(lote['versoes']),
               'vínculo histórico sem revisão íntegra: ' + str(rid))
