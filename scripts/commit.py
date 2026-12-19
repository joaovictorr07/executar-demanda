#!/usr/bin/env python3
"""Commits locais em PT-BR. Um hash pode servir a várias tarefas da mesma onda e repositório."""

import os
import re
import subprocess

import comum as C
import arquitetura as AR
import decisoes as DC
import padrao as PD
import plano as P

RE_PREFIXO = re.compile(r'\S+ \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} - ')


def _tarefa_e_repo(pasta, estado, tid):
    p = P.Plano(C.arquivo_plano(pasta))
    t = p.tarefa(tid)
    if not t:
        raise SystemExit('tarefa %s não está no plano' % tid)
    onda = estado['ondas'].get(t['onda'])
    if not onda or onda.get('estado') != 'em_execucao':
        if onda and onda.get('estado') == 'bloqueada':
            raise SystemExit('a onda %s está bloqueada (%s foi a 3ª revisão e reprovou) — o caminho é do '
                             'usuário: `onda desbloquear`' % (t['onda'], onda.get('bloqueada_por')))
        raise SystemExit('a onda %s não está em execução — `demanda.py iniciar-onda`' % t['onda'])
    erro_ap = DC.conferir_aprovacao(pasta, estado, t['onda'])
    if erro_ap:
        raise SystemExit('recusado: ' + erro_ap)
    erro_base = P.erro_baseline(p.onda(t['onda']), onda)
    if erro_base:
        raise SystemExit('recusado: ' + erro_base)
    repo = P.repo_de(t)
    cfg = C.repo_cfg(estado, repo)
    return p, t, onda, repo, cfg


def _registro(onda, tid):
    return onda.setdefault('tarefas', {}).setdefault(tid, {'commits': []})


def conferir_mensagem(msg, rel, prefixo_hook=False):
    if not msg.strip():
        rel.erro('mensagem vazia')
    assunto = msg.strip().splitlines()[0] if msg.strip() else ''
    if prefixo_hook and (RE_PREFIXO.match(assunto) or re.match(r'^T\d+-\w+\b', assunto)):
        rel.erro('a mensagem já traz o prefixo de branch/data — o hook global põe; passe só a '
                 'parte descritiva')
    if re.search(r'co-authored-by', msg, re.IGNORECASE):
        rel.erro('Co-Authored-By não entra em commit nenhum')
    if len(assunto) > 150:
        rel.aviso('assunto com %d caracteres' % len(assunto))


def conferir_marcadores(real, rel, diff=None):
    sigla = C.git(real, 'config', 'user.sigladev', checar=False)
    if not sigla:
        return
    padrao = re.compile(r'(DEBUG|WIP)-%s' % re.escape(sigla), re.IGNORECASE)
    if diff is None:
        diff = C.git(real, 'diff', '--cached', '-U0', '--no-color')
    arquivo = None
    for ln in diff.splitlines():
        if ln.startswith('+++ '):
            arquivo = ln[6:] if ln.startswith('+++ b/') else ln[4:]
        elif ln.startswith('+') and padrao.search(ln):
            rel.erro('marcador %s em linha adicionada de %s: %s'
                     % (padrao.search(ln).group(0), arquivo, ln[1:].strip()[:80]))


def conferir_padrao(estado, cfg, itens_sem_padrao, rel, conferir, modo='commit', h=None):
    """Gate de padrão do repositório (campo `padrao`): `conferir(padrao, dispensadas)` devolve as regras
    dispensadas que foram de fato usadas. Sem o campo, nada muda. Devolve esse {regra: {'decisao', 'arquivos'}}."""
    padrao = cfg.get('padrao')
    if not padrao:
        if itens_sem_padrao:
            rel.aviso('--sem-padrao ignorado: o repositório não tem padrão configurado')
        return {}
    dispensadas = PD.dispensas(estado, itens_sem_padrao, rel)
    usadas = conferir(padrao, dispensadas)
    if not rel.erros:
        usadas.update(PD.rodar_lint(padrao, cfg['caminho'], rel, dispensadas, modo, h))
    return usadas


def vizinho(f, onde):
    """O arquivo está na mesma pasta de um item do Onde (o DTO irmão, o teste ao lado)."""
    return any(os.path.dirname(f) == os.path.dirname(x) for x in onde)


def fora_do_onde(estado, decisoes, fora, onde):
    """(D<n> usadas, erro). Arquivo fora do Onde pede decisão do usuário ou decisão de engenharia
    devidamente autorizada pelo usuário (`--para fora-do-onde`)."""
    return DC.exigir_varias(estado, decisoes, para='fora-do-onde', engenharia=True)


def _grupo(pasta, estado, valor):
    ids = list(dict.fromkeys(x.strip() for x in valor.split(',')))
    grupo = [_tarefa_e_repo(pasta, estado, tid) for tid in ids]
    if len({(t['onda'], repo) for _, t, _, repo, _ in grupo}) != 1:
        raise SystemExit('uma unidade lógica usa o mesmo repositório e onda ativa')
    onde = [arq for _, t, *_ in grupo for arq in P.onde_de(t)]
    return ids, onde, grupo[0]


def _ligar(pasta, estado, onda, ids, item, padrao):
    for tid in ids:
        _registro(onda, tid)['commits'].append(dict(item))
        PD.registrar(onda, tid, padrao, item['hash'][:9], item['repo'])
    C.salvar_estado(pasta, estado)
    for tid in ids:
        P.registrar_commits(pasta, tid, [c['hash'][:9] for c in _registro(onda, tid)['commits']])


def commit(pasta, args):
    estado = C.carregar_estado(pasta)
    ids, onde, (p, t, onda, repo, cfg) = _grupo(pasta, estado, args.tarefa)
    real = cfg['caminho']
    rel = C.Relatorio('commit %s (%s)' % (args.tarefa, repo))
    conferir_mensagem(args.m, rel, bool(C.git(real, 'config', 'user.sigladev', checar=False)))
    staged = [f for f in C.git(real, 'diff', '--cached', '--name-only').splitlines() if f]
    if not staged:
        rel.erro('nada staged em %s — `git add` os arquivos da tarefa antes' % real)
    correcao = getattr(args, 'correcao', None)
    fora = [f for f in staged if not C.casa_padrao(f, onde)]
    if fora:
        ds, erro_d = fora_do_onde(estado, args.decisao, fora, onde)
        if erro_d:
            for f in fora:
                rel.erro('%s está fora do Onde de %s (%s) — ampliar escopo é do usuário: '
                         '`--decisao D<n>` ou Onde corrigido e plano aprovado de novo (%s)'
                         % (f, args.tarefa, ', '.join(onde) or 'vazio', erro_d))
        else:
            rel.aviso('%d arquivo(s) fora do Onde de %s, autorizado(s) por %s: %s'
                      % (len(fora), args.tarefa, ', '.join(ds), ', '.join(fora)))
    caminhos = AR.registrar(estado, p, onda, repo, onde, rel, correcao=correcao)
    conferir_marcadores(real, rel)
    padrao_usado = conferir_padrao(
        estado, cfg, getattr(args, 'sem_padrao', None), rel,
        lambda pad, desp: PD.do_indice(real, pad, desp, rel, cfg.get('ignorar_no_codigo', ())))
    branch = C.branch_atual(real)
    if cfg.get('branch') and branch != cfg['branch']:
        rel.erro('repositório em %r; a branch do projeto é %r' % (branch, cfg['branch']))
    if rel.erros:
        return rel.imprimir()

    proc = subprocess.run(['git', '-C', real, 'commit', '-m', args.m], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    saida = proc.stdout.decode('utf-8', 'replace')
    if proc.returncode != 0:
        print(saida)
        print('ERRO: git commit falhou (exit %d) — nada registrado' % proc.returncode)
        return 1
    h = C.git(real, 'rev-parse', 'HEAD')
    assunto = C.git(real, 'log', '-1', '--format=%s')
    if C.git(real, 'config', 'core.hooksPath', checar=False):
        n = len(RE_PREFIXO.findall(assunto))
        if n != 1:
            rel.aviso('o assunto final tem o prefixo %d vez(es): %r — confira o hook antes de '
                      'seguir (não corrijo com --amend: o hook reprefixaria)' % (n, assunto))
    AR.ligar(estado, p, onda, repo, caminhos, h)
    _ligar(pasta, estado, onda, ids, {'hash': h, 'repo': repo, 'assunto': assunto, 'em': C.agora(),
                           'fora_do_onde': fora, 'decisao': ', '.join(ds) if fora else None,
                           'correcao': correcao}, padrao_usado)
    rel.nota('commit %s — %s' % (h[:9], assunto))
    rel.imprimir()
    return 0


def vincular(pasta, args):
    """Commit feito fora do `demanda.py commit` (à mão, pela IDE) ligado à sua tarefa."""
    estado = C.carregar_estado(pasta)
    if getattr(args, 'historico', False):
        import historico
        return historico.simular(pasta, args, estado)
    ids, onde, (p, t, onda, repo, cfg) = _grupo(pasta, estado, args.tarefa)
    real = cfg['caminho']
    if not C.commit_existe(real, args.hash):
        raise SystemExit('commit %s não existe em %s' % (args.hash, real))
    h = C.git(real, 'rev-parse', args.hash)
    base = onda['baseline'].get(repo, {}).get('head')
    if base and not onda['baseline'][repo].get('vazia') and (h == base or not C.eh_ancestral(real, base, h)):
        raise SystemExit('%s não é posterior ao início da onda (%s)' % (h[:9], base[:9]))
    for outro_tid, r in onda.get('tarefas', {}).items():
        if outro_tid in ids and any(c['hash'] == h for c in r.get('commits', [])):
            raise SystemExit('%s já está ligado a %s' % (h[:9], outro_tid))
    # O commit feito fora do script passa pelas mesmas regras do `commit`: está na branch do
    # projeto, mensagem sem Co-Authored-By e com o prefixo do hook uma vez só, sem marcador.
    rel = C.Relatorio('vincular %s a %s' % (h[:9], args.tarefa))
    if cfg.get('branch'):
        ref = 'refs/heads/%s' % cfg['branch']
        if not C.git_ok(real, 'rev-parse', '--verify', '-q', ref) or not (
                h == C.git(real, 'rev-parse', ref) or C.eh_ancestral(real, h, ref)):
            rel.erro('%s não está na branch do projeto (%s)' % (h[:9], cfg['branch']))
    caminhos = AR.registrar(estado, p, onda, repo, onde, rel, h=h, correcao=args.correcao)
    padrao_usado = conferir_externo(estado, cfg, h, rel, getattr(args, 'sem_padrao', None))
    correcao = getattr(args, 'correcao', None)
    if rel.erros:
        return rel.imprimir()
    fora = [f for f in caminhos if not C.casa_padrao(f, onde)]
    if fora:
        ds, erro_d = fora_do_onde(estado, args.decisao, fora, onde)
        if erro_d:
            raise SystemExit('recusado: %s traz arquivo(s) fora do Onde de %s (%s) — ampliar escopo é '
                             'do usuário: `--decisao D<n>` (%s)' % (h[:9], args.tarefa, ', '.join(fora), erro_d))
    AR.ligar(estado, p, onda, repo, caminhos, h)
    _ligar(pasta, estado, onda, ids, {'hash': h, 'repo': repo, 'assunto': C.git(real, 'log', '-1', '--format=%s', h),
                           'em': C.agora(), 'vinculado': True, 'fora_do_onde': fora,
                           'decisao': ', '.join(ds) if fora else None, 'correcao': correcao}, padrao_usado)
    print('%s ligado a %s' % (h[:9], args.tarefa))
    return 0


def conferir_externo(estado, cfg, h, rel, dispensas):
    real = cfg['caminho']
    msg = C.git(real, 'log', '-1', '--format=%B', h)
    if re.search(r'co-authored-by', msg, re.IGNORECASE):
        rel.erro('Co-Authored-By não entra em commit nenhum')
    assunto_h = msg.strip().splitlines()[0] if msg.strip() else ''
    if C.git(real, 'config', 'core.hooksPath', checar=False) and len(RE_PREFIXO.findall(assunto_h)) > 1:
        rel.erro('o assunto tem o prefixo de branch/data %d vezes: %r'
                 % (len(RE_PREFIXO.findall(assunto_h)), assunto_h))
    conferir_marcadores(real, rel, C.git(real, 'show', '-U0', '--no-color', '--format=', h))
    return conferir_padrao(
        estado, cfg, dispensas, rel,
        lambda pad, desp: PD.do_commit(real, h, pad, desp, rel, cfg.get('ignorar_no_codigo', ())), 'vinculo', h)


def sem_commit(pasta, args):
    estado = C.carregar_estado(pasta)
    p, t, onda, repo, cfg = _tarefa_e_repo(pasta, estado, args.tarefa)
    rel = C.Relatorio()
    AR.registrar(estado, p, onda, repo, P.onde_de(t), rel, sem=True)
    if rel.erros:
        return rel.imprimir()
    if len((args.motivo or '').strip()) < 20:
        raise SystemExit('motivo curto demais: diga por que a tarefa fecha sem commit')
    erro_d = DC.exigir(estado, args.decisao, para='sem-commit', alvo=args.tarefa)
    if erro_d:
        raise SystemExit('recusado: fechar tarefa sem commit é decisão do usuário — %s' % erro_d)
    if onda.get('tarefas', {}).get(args.tarefa, {}).get('commits'):
        raise SystemExit('%s já tem commit — sem-commit é para tarefa que não gera código' % args.tarefa)
    reg = _registro(onda, args.tarefa)
    reg['sem_commit'] = '%s (%s)' % (args.motivo.strip(), args.decisao)
    C.salvar_estado(pasta, estado)
    print('%s registrada sem commit: %s' % (args.tarefa, args.motivo.strip()))
    return 0
