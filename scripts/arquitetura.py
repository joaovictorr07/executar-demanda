"""Cobertura por área. O contrato fica no plano, as provas em revisões e execuções."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re

import comum as C
import decisoes as D
import plano as P


class Lacuna(ValueError):
    pass


def exigir(ok, motivo):
    if not ok:
        raise Lacuna('arquitetura: ' + motivo)


def selo(dados):
    return hashlib.sha256(json.dumps(dados, sort_keys=True).encode()).hexdigest()


def unico(pares):
    exigir(len(dict(pares)) == len(pares), 'chave JSON repetida')
    return dict(pares)


def contrato(p):
    blocos = re.findall(r'^```arquitetura[ \t]*\n(.*?)^```[ \t]*$', p.texto, re.M | re.S)
    exigir(len(blocos) == 1, 'declare um bloco ```arquitetura no plano (inclusive na retomada)')
    try:
        dados = json.loads(blocos[0], object_pairs_hook=unico)
    except json.JSONDecodeError as exc:
        raise Lacuna('arquitetura: JSON inválido: %s' % exc) from exc
    exigir(isinstance(dados, dict) and dados and all(re.fullmatch(r'[\w.-]+', x) for x in dados),
           'informe os repositórios por apelido')
    return dados


def raiz(e, repo):
    cfg = e['repos'].get(repo)
    exigir(cfg and cfg.get('caminho'), repo + ' sem configuração')
    return _raiz(repo, cfg['caminho'])


@lru_cache(maxsize=64)
def _raiz(repo, caminho):
    real = Path(caminho).resolve()
    exigir(real.is_dir() and os.path.normcase(C.git(str(real), 'rev-parse', '--show-toplevel'))
           == os.path.normcase(str(real)), repo + ' deve apontar à raiz Git')
    return real


def local(base, nome):
    exigir(isinstance(nome, str) and nome and nome.strip() == nome and not re.search(r'[:\\\x00-\x1f]', nome)
           and not any(x in ('', '.', '..', '.git') for x in nome.split('/')),
           'caminho relativo inválido: %r' % nome)
    arq = base / nome
    try:
        exigir(arq.resolve() == arq and base in arq.parents, 'link ou escape: ' + nome)
    except (OSError, RuntimeError) as exc:
        raise Lacuna('arquitetura: caminho inacessível: ' + nome) from exc
    return arq


def lista(d, chave):
    itens = d.get(chave, [])
    exigir(isinstance(itens, list) and all(isinstance(x, str) and x.strip() for x in itens),
           'lista inválida: ' + chave)
    return itens


def texto(s):
    return isinstance(s, str) and C.tem_conteudo(s) and bool(s.strip())


def especificacao(dados, repo):
    cfg = dados.get(repo)
    exigir(isinstance(cfg, dict) and cfg.get('origem') in ('greenfield', 'brownfield'),
           repo + ': informe origem greenfield ou brownfield')
    exigir(not set(cfg) - {'origem', 'preparar', 'areas'}, repo + ': campo desconhecido')
    exigir(isinstance(cfg.get('areas'), dict) and cfg['areas'], repo + ': faltam áreas')
    lista(cfg, 'preparar')
    for nome, a in cfg['areas'].items():
        msg = repo + '/' + nome
        exigir('|' not in nome and nome.strip() == nome, 'área inválida: ' + msg)
        exigir(isinstance(a, dict) and not set(a) - {
            'responsabilidade', 'regras', 'fontes', 'eventos', 'verificadores'}, msg + ': área inválida')
        exigir(texto(a.get('responsabilidade')) and isinstance(a.get('regras'), dict) and a['regras']
               and all(re.fullmatch(r'[\w.-]+', k) and texto(v) for k, v in a['regras'].items()),
               msg + ': declare responsabilidade e regras verificáveis')
        lista(a, 'fontes')
        lista(a, 'eventos')
        exigir(isinstance(a.get('verificadores', {}), dict), msg + ': verificadores inválidos')
        for k, v in a.get('verificadores', {}).items():
            exigir(re.fullmatch(r'[\w.-]+', k) and isinstance(v, dict)
                   and not set(v) - {'comando', 'versao', 'entradas', 'regras', 'timeout', 'diretorio',
                                     'sucesso', 'controle', 'violacao', 'relatorio'}
                   and all(texto(v.get(x)) for x in ('comando', 'versao', 'sucesso', 'controle', 'violacao'))
                   and lista(v, 'regras') and set(v['regras']) <= set(a['regras'])
                   and type(v.get('timeout', 900)) is int and v.get('timeout', 900) > 0,
                   msg + ': verificador inválido: ' + k)
            exigir('entradas' in v, 'declare entradas do verificador, inclusive scripts e configurações')
            lista(v, 'entradas')
    return cfg


def area(cfg, caminho):
    nome = caminho.replace('\\', '/').removeprefix('./').rstrip('/')
    opcoes = [x for x in cfg['areas'] if x == '.' or nome == x or nome.startswith(x + '/')]
    exigir(opcoes, 'sem área para ' + caminho)
    return max(opcoes, key=lambda x: 0 if x == '.' else len(x))


def fonte(e, repo, nome):
    if ':' in nome:
        repo, nome = nome.split(':', 1)
    arq = local(raiz(e, repo), nome)
    try:
        conteudo = arq.read_bytes()
        exigir(conteudo.strip(), 'fonte vazia: ' + nome)
        if nome.lower().endswith('.md'):
            conteudo = conteudo.replace(b'\r\n', b'\n')
        return hashlib.sha256(conteudo).hexdigest()
    except OSError as exc:
        raise Lacuna('arquitetura: fonte ausente ou ilegível: %s:%s' % (repo, nome)) from exc


def retrato(e, repo, cfg, nome):
    """Cadeia raiz → área. Uma especialização requer área própria, sem contaminar os irmãos."""
    base = raiz(e, repo)
    pasta = base if nome == '.' else local(base, nome)
    a = cfg['areas'][nome]
    fontes = {}
    for d in reversed([pasta] + list(pasta.parents)[:len(pasta.parts) - len(base.parts)]):
        caminho = (d / 'AGENTS.md').relative_to(base).as_posix()
        if os.path.lexists(d / 'AGENTS.md') or (d == base and cfg['origem'] == 'greenfield'):
            fontes[caminho] = fonte(e, repo, caminho)
    for caminho in lista(a, 'fontes'):
        fontes[caminho] = fonte(e, repo, caminho)
    exigir(fontes, repo + '/' + nome + ': faltam referências arquiteturais')
    entradas = {}
    for v in a.get('verificadores', {}).values():
        for caminho in lista(v, 'entradas'):
            entradas[caminho] = fonte(e, repo, caminho)
        if 'diretorio' in v:
            exigir(local(base, v['diretorio']).is_dir(), 'diretório do verificador ausente')
        if 'relatorio' in v:
            local(base, v['relatorio'])
    return dict(repo=repo, raiz=str(base), area=nome, origem=cfg['origem'],
                exclusoes=e['repos'][repo].get('ignorar_no_codigo', []),
                contrato=a, fontes=fontes, entradas=entradas)


def delimitar(base, cfg, caminhos):
    areas = set()
    for item in caminhos:
        caminho = item.replace('\\', '/').removeprefix('./').rstrip('/')
        nome = area(cfg, caminho)
        areas.add(nome)
        literal = re.split(r'[*?]', caminho)[0].rstrip('/')
        if not literal or literal == '.':
            continue
        arq = local(base, literal)
        d = arq if arq.is_dir() else arq.parent
        limite = base if nome == '.' else local(base, nome)
        while d != limite and d != base:
            exigir(not os.path.lexists(d / 'AGENTS.md'),
                   'declare área específica para ' + d.relative_to(base).as_posix() + '/AGENTS.md')
            d = d.parent
    return areas


def selos_aprovados(e, dados):
    selos = {}
    for repo, cfg in dados.items():
        for nome in cfg['areas']:
            try:
                selos.setdefault(repo, {})[nome] = selo(retrato(e, repo, cfg, nome))
            except Lacuna:
                # Bootstrap delimitado já conferido por validar_plano. Não aprovar fontes inexistentes.
                continue
    return selos


def aprovada(e, p, repo):
    dados = contrato(p)
    cfg = especificacao(dados, repo)
    aps = e.get('aprovacoes_plano', [])
    exigir(aps and aps[-1].get('arquitetura', {}).get(repo) == cfg,
           repo + ': arquitetura ausente ou alterada desde a aprovação')
    return cfg


def validar_plano(e, p, rel):
    try:
        dados = contrato(p)
        tarefas = [t for o in p.ondas for t in o['tarefas'].values()]
        for repo in sorted(set(dados) | {P.repo_de(t) for t in tarefas}):
            cfg = especificacao(dados, repo)
            base = raiz(e, repo)
            preparo = set(cfg.get('preparar', []))
            for x in preparo:
                exigir(not re.search(r'[*?]', x) and not local(base, x).is_dir(),
                       'preparação exige arquivos exatos: ' + x)
            ativas = [t for t in tarefas if P.repo_de(t) == repo
                      and e['ondas'].get(t['onda'], {}).get('estado') not in C.TERMINAIS]
            exigir(all(P.onde_de(t) for t in ativas), repo + ': informe Onde nas tarefas ativas')
            destinos = [x for t in ativas for x in P.onde_de(t)]
            delimitar(base, cfg, destinos)
            for nome in cfg['areas']:
                try:
                    retrato(e, repo, cfg, nome)
                except Lacuna as exc:
                    obrigatorias = set()
                    if cfg['origem'] == 'greenfield':
                        obrigatorias.add('AGENTS.md')
                    obrigatorias.update(x for x in cfg['areas'][nome].get('fontes', []) if ':' not in x)
                    faltantes = {x for x in obrigatorias if not local(base, x).is_file()}
                    prontas = {x for t in ativas if set(P.onde_de(t)) <= preparo for x in P.onde_de(t)}
                    if not preparo or not faltantes <= preparo or not preparo <= prontas:
                        raise
                    rel.aviso('%s — somente preparação até revisão independente' % exc)
    except Lacuna as exc:
        rel.erro(str(exc))


def historico(e, repo, nome):
    return [r for r in e['repos'][repo].get('revisoes_arquitetura', []) if r['area'] == nome]


def preparada(e, foto):
    repo, nome = foto['repo'], foto['area']
    revisoes = historico(e, repo, nome)
    prep = next((r for r in reversed(revisoes) if r['etapa'] == 'preparacao'), {})
    exigir(prep.get('foto') == foto and prep.get('veredito') == 'APROVADA',
           '%s/%s: falta revisão de preparação vigente (revisao arquitetura)' % (repo, nome))
    if prep.get('decisao'):
        d = D.achar(e, prep['decisao'])
        exigir(d and d.get('alvo') == prep['alvo'] and not D.exigir(e, prep['decisao'], para='arquitetura', alvo=prep['alvo'], consumir=False),
               'decisão de arquitetura revogada')
    return prep


def conferir(e, p, repo, caminhos, correcao=None):
    cfg = aprovada(e, p, repo)
    base = raiz(e, repo)
    exigir(caminhos, repo + ': declare os caminhos em Onde')
    areas = delimitar(base, cfg, caminhos)
    if set(caminhos) <= set(cfg.get('preparar', [])):
        return {}
    fotos = {}
    for nome in areas:
        foto = retrato(e, repo, cfg, nome)
        preparada(e, foto)
        ultima = historico(e, repo, nome)[-1]
        exigir(ultima['veredito'] == 'APROVADA' or (correcao and ultima['id'] == correcao),
               'reprovação aberta em %s. Para corrigir, use --correcao %s' % (nome, ultima['id']))
        fotos[nome] = foto
    return fotos


def iniciar(e, p, o, rel, apenas=None):
    for tid, t in o['tarefas'].items():
        repo = P.repo_de(t)
        if apenas and repo != apenas:
            continue
        try:
            conferir(e, p, repo, P.onde_de(t))
        except Lacuna as exc:
            rel.erro('%s: %s' % (tid, exc))


def nomes_git(base, *args):
    bruto = C.git(str(base), *args, bruto=True)
    return [os.fsdecode(x) for x in bruto.split(b'\0') if x]


def alterados(base, b):
    return set(nomes_git(base, 'diff', '--no-renames', '--name-only', '-z', b['head'])) | set(
        C.nao_rastreados(str(base)))


def registrar(e, p, eo, repo, caminhos, rel, h=None, sem=False, correcao=None):
    try:
        base = raiz(e, repo)
        if sem:
            exigir(not any(C.casa_padrao(x, caminhos) for x in alterados(base, eo['baseline'][repo])),
                   'sem-commit não cobre caminhos alterados')
        elif h:
            caminhos = nomes_git(base, 'diff-tree', '--root', '-m', '--no-commit-id', '--no-renames',
                                 '-r', '--name-only', '-z', h)
        else:
            caminhos = nomes_git(base, 'diff', '--cached', '--no-renames', '--name-only', '-z')
        fotos = conferir(e, p, repo, caminhos, correcao)
        if not sem:
            for nome, foto in fotos.items():
                protegidos = {x for x in set(foto['fontes']) | set(foto['entradas']) if ':' not in x}
                if h and h != C.cabeca(str(base)):
                    exigir(not foto['contrato'].get('verificadores') and not C.git(
                        str(base), 'diff', '--name-only', h, '--', *protegidos),
                        'vínculo histórico sem prova das regras vigentes')
                exigir(not protegidos or not C.git(str(base), 'diff', '--name-only', '--', *protegidos),
                       'instruções ou verificador fora do índice')
                anteriores = eo.get('eventos_arquitetura', {}).get(repo, {}).get(nome)
                if anteriores:
                    ultima = historico(e, repo, nome)[-1]
                    corrigindo = ultima['veredito'] == 'REPROVADA' and ultima['id'] == correcao
                    exigir(corrigindo or uso_valido(e, foto, anteriores), 'revise o primeiro uso ou evento antes de replicar: ' + nome)
        return caminhos
    except Lacuna as exc:
        rel.erro(str(exc))
        return []


def uso_valido(e, foto, evento=None):
    prep = preparada(e, foto)
    for r in reversed(historico(e, foto['repo'], foto['area'])):
        if r == prep:
            break
        # Um parecer retroativo nunca substitui a revisão de um evento posterior ao lote.
        if r['etapa'] == 'historico' and evento and evento not in r['lote']['commits']:
            continue
        if r.get('veredito') == 'REPROVADA':
            return False
        if r.get('implementacao') and r['etapa'] in ('uso', 'integral', 'historico') and r['selo'] == selo(foto):
            return r['veredito'] == 'APROVADA' and (not evento or evento in r['commits'])
    return False


def ligar(e, p, eo, repo, caminhos, h):
    cfg = aprovada(e, p, repo)
    funcionais = set(caminhos) - set(cfg.get('preparar', []))
    for nome in {area(cfg, x) for x in funcionais}:
        foto = retrato(e, repo, cfg, nome)
        if not uso_valido(e, foto) or any(C.casa_padrao(x, foto['contrato'].get('eventos', [])) for x in funcionais):
            eo.setdefault('eventos_arquitetura', {}).setdefault(repo, {})[nome] = h


def verificar_provas(e, foto, fp):
    import testes
    for chave in foto['contrato'].get('verificadores', {}):
        reg = next((x for x in reversed(e['execucoes']) if x['tipo'] == 'arquitetura'
                    and x['repo'] == foto['repo'] and x.get('area') == foto['area']
                    and x.get('verificador') == chave and testes.vigente(x)), {})
        exigir(reg.get('ok') and reg.get('selo') == selo(foto)
               and C.mesmo_fp(reg.get('fingerprint'), fp), 'validador pendente ou reprovado: ' + chave)


def fechamento(e, p, repo, fp, eo=None):
    cfg = aprovada(e, p, repo)
    base = raiz(e, repo)
    if eo is None:
        bases = [o['baseline'][repo] for o in e['ondas'].values() if repo in o.get('baseline', {})]
        if bases:
            delimitar(base, cfg, alterados(base, bases[0]))
        areas = set(cfg['areas'])
        caminhos = set()
    else:
        b = eo['baseline'][repo]
        exigir(fp.get('head'), 'falta primeiro commit')
        exigir(b.get('vazia') or C.eh_ancestral(str(base), b['head'], fp['head']),
               'a base não é ancestral do conteúdo entregue')
        caminhos = alterados(base, b)
        areas = delimitar(base, cfg, caminhos)
        for t in p.onda(C.onda_ativa(e))['tarefas'].values():
            if P.repo_de(t) == repo:
                areas.update(delimitar(base, cfg, P.onde_de(t)))
        exigir(areas, 'onda sem área verificável')
        ligados = {c['hash'] for t in eo.get('tarefas', {}).values()
                   for c in t.get('commits', []) if c['repo'] == repo}
        import historico as H
        H.conferir_vinculos(e, eo, repo)
        sem_vinculo = set(C.git(str(base), 'rev-list', C.intervalo(b)).splitlines()) - ligados
        exigir(not sem_vinculo, 'há commits sem vínculo em ' + repo)
        exigir(all(C.eh_ancestral(str(base), h, fp['head']) for h in ligados),
               'há commits vinculados fora da entrega em ' + repo)
    for nome in areas:
        foto = retrato(e, repo, cfg, nome)
        prep = preparada(e, foto)
        verificar_provas(e, foto, fp)
        revisoes = historico(e, repo, nome)
        atual = revisoes[-1]
        exigir(atual['veredito'] == 'APROVADA', 'reprovação aberta: ' + nome)
        if eo is None:
            exigir(atual['etapa'] == 'integral' and atual['selo'] == selo(foto)
                   and C.mesmo_fp(atual['fingerprint'], fp), 'falta revisão arquitetural integral: ' + nome)
            continue
        mudancas = {x for x in caminhos if area(cfg, x) == nome}
        funcionais = mudancas - set(cfg.get('preparar', []))
        if mudancas and not funcionais:
            exigir(C.mesmo_fp(prep['fingerprint'], fp) or (atual['etapa'] in ('uso', 'integral')
                   and C.mesmo_fp(atual['fingerprint'], fp)), 'preparação alterada após revisão')
        evento = eo.get('eventos_arquitetura', {}).get(repo, {}).get(nome)
        if funcionais or evento:
            estrutural = any(C.casa_padrao(x, foto['contrato'].get('eventos', [])) for x in funcionais)
            exigir(uso_valido(e, foto, evento), 'falta revisão independente de primeiro uso: ' + nome)
            if estrutural or not C.mesmo_fp(atual['fingerprint'], fp):
                exigir(atual['etapa'] in (('uso', 'integral', 'historico') if estrutural else ('uso', 'integral', 'historico', 'conformidade'))
                       and C.mesmo_fp(atual['fingerprint'], fp), 'falta conferência atual: ' + nome)


def revisar(pasta, args):
    e = C.carregar_estado(pasta)
    p = P.Plano(C.arquivo_plano(pasta))
    repo, nome = args.repo, args.area
    cfg = aprovada(e, p, repo)
    exigir(nome in cfg['areas'], 'área desconhecida: ' + nome)
    foto = retrato(e, repo, cfg, nome)
    base = raiz(e, repo)
    etapa = args.etapa
    oid = C.onda_ativa(e)
    eo = e['ondas'].get(oid, {})
    fp = C.fingerprint(str(base))
    revisoes = historico(e, repo, nome)
    alvo = None
    if etapa == 'preparacao':
        anterior = next((x for x in reversed(revisoes) if x['etapa'] == etapa and x['veredito'] == 'APROVADA'), None)
        aprovado = e['aprovacoes_plano'][-1].get('fontes_arquitetura', {}).get(repo, {}).get(nome)
        anterior_selo = anterior['selo'] if anterior else aprovado
        if (anterior_selo and anterior_selo != selo(foto) and aprovado != selo(foto)
                and args.veredito == 'APROVADA'):
            alvo = '%s/%s:%s:%s' % (repo, nome, anterior_selo, selo(foto))
            d = D.achar(e, args.decisao)
            exigir(d and d.get('alvo') == alvo and not D.exigir(e, args.decisao, para='arquitetura', alvo=alvo),
                   'mudança protegida. Use a decisão específica --para arquitetura --alvo ' + alvo)
    else:
        preparada(e, foto)
        if etapa != 'integral':
            exigir(repo in eo.get('baseline', {}), 'sem onda ativa para o repositório')
        if args.veredito == 'APROVADA':
            verificar_provas(e, foto, fp)
    if etapa == 'uso':
        exigir(commits_da_onda(e, oid, repo), 'primeiro uso exige implementação vinculada')
    if etapa == 'conformidade':
        exigir(uso_valido(e, foto, eo.get('eventos_arquitetura', {}).get(repo, {}).get(nome))
               and revisoes[-1]['veredito'] == 'APROVADA',
               'autoconferência não substitui revisão independente')
    else:
        exigir(texto(args.revisor) and args.revisor.strip().casefold() not in ('autor', 'executor', 'auto'),
               'identifique o revisor independente')
    provas = validar_provas(e, foto, cfg, etapa, args.prova)
    if etapa == 'uso':
        alteracoes = alterados(base, eo['baseline'][repo])
        exigir(any(caminho_prova(x) in alteracoes for x in provas.values()),
               'cite ao menos um arquivo efetivamente alterado na área')
    return salvar_revisao(pasta, args, e, foto, etapa, oid, fp, provas, alvo, cfg)


def caminho_prova(item):
    return re.split(r':[1-9]\d*\s', item.split('=', 1)[1], maxsplit=1)[0]


def comprova_uso(provas, foto, cfg):
    fontes = set(foto['fontes']) | set(cfg.get('preparar', []))
    return any(caminho_prova(item) not in fontes for item in provas.values())


def validar_provas(e, foto, cfg, etapa, itens):
    base = raiz(e, foto['repo'])
    nome = foto['area']
    provas = {}
    for item in itens:
        m = re.fullmatch(r'([\w.-]+)=(.+?):([1-9]\d*)\s+(.+)', item)
        exigir(m and texto(m[4]) and len(m[4].strip()) >= 16, 'use REGRA=arquivo:linha conclusão fundamentada')
        k, arq, linha, motivo = m.groups()
        exigir(k not in provas, 'regra repetida: ' + k)
        if etapa == 'preparacao':
            exigir(arq in foto['fontes'], 'cite a fonte examinada: ' + arq)
        elif arq not in foto['fontes'] or etapa != 'integral':
            exigir(area(cfg, arq) == nome, 'prova de outra área')
            if etapa == 'uso':
                exigir(arq not in foto['fontes'] and arq not in cfg.get('preparar', []),
                       'primeiro uso exige localização na implementação')
        if ':' in arq and arq in foto['fontes']:
            outro, path = arq.split(':', 1)
            caminho = local(raiz(e, outro), path)
        else:
            caminho = local(base, arq)
        exigir(caminho.is_file() and int(linha) <= len(caminho.read_bytes().splitlines()),
               'localização inexistente: ' + arq)
        provas[k] = item
    exigir(set(provas) == set(foto['contrato']['regras']), 'cubra cada regra: ' + ', '.join(foto['contrato']['regras']))
    return provas


def commits_da_onda(e, oid, repo):
    eo = e['ondas'].get(oid, {})
    return [c['hash'] for t in eo.get('tarefas', {}).values() for c in t.get('commits', []) if c['repo'] == repo]


def salvar_revisao(pasta, args, e, foto, etapa, oid, fp, provas, alvo, cfg):
    repo, nome = foto['repo'], foto['area']
    commits = commits_da_onda(e, oid, repo)
    reg = dict(id=C.proximo_id(e, 'RV'), etapa=etapa, onda=oid, area=nome, revisor=args.revisor,
               veredito=args.veredito, provas=provas, selo=selo(foto), fingerprint=fp,
               implementacao=comprova_uso(provas, foto, cfg),
               commits=commits, validada_em=C.agora(), alvo=alvo, decisao=args.decisao if alvo else None)
    if etapa == 'preparacao':
        reg['foto'] = foto
        if not alvo:
            for antiga in reversed(historico(e, repo, nome)):
                if antiga.get('foto') == foto and antiga.get('decisao'):
                    reg.update(decisao=antiga['decisao'], alvo=antiga['alvo'])
                    break
    e['repos'][repo].setdefault('revisoes_arquitetura', []).append(reg)
    C.salvar_estado(pasta, e)
    print('%s: %s %s/%s %s' % (reg['id'], etapa, repo, nome, args.veredito))
    return 0


def executar(pasta, args):
    import testes
    e = C.carregar_estado(pasta)
    p = P.Plano(C.arquivo_plano(pasta))
    repo, nome, chave = args.repo, args.area, args.arquitetura
    cfg = aprovada(e, p, repo)
    exigir(nome in cfg['areas'], 'área desconhecida')
    foto = retrato(e, repo, cfg, nome)
    preparada(e, foto)
    v = foto['contrato'].get('verificadores', {}).get(chave)
    exigir(v, 'verificador não aprovado: ' + chave)
    base = raiz(e, repo)
    cwd = local(base, v['diretorio']) if 'diretorio' in v else base
    saida = local(base, v['relatorio']) if 'relatorio' in v else None
    antes = saida.stat().st_mtime_ns if saida and saida.is_file() else None
    cmd = v['comando']
    def reservar(estado):
        exigir(estado['repos'][repo] == e['repos'][repo], 'configuração mudou')
        return D.reservar_execucao(estado, repo, args.decisao, 'E', bool(testes.RE_D_BANCO.search(cmd + ' ' + v['controle'])))
    eid = C.atualizar(pasta, reservar)
    log = os.path.join('evidencias', 'testes', eid + '-arquitetura.log')
    fp = C.fingerprint(str(base))
    inicio = C.agora()
    controle = log.replace('.log', '-controle.log')
    negativo, msg = C.rodar(v['controle'], str(cwd), os.path.join(pasta, controle), timeout=v.get('timeout', 900))
    controle_ok = negativo == 1 and v['violacao'] in msg and C.mesmo_fp(fp, C.fingerprint(str(base)))
    try:
        controle_ok = controle_ok and foto == retrato(e, repo, cfg, nome)
    except Lacuna:
        controle_ok = False
    if controle_ok:
        codigo, resultado = C.rodar(cmd, str(cwd), os.path.join(pasta, log), timeout=v.get('timeout', 900))
    else:
        codigo, resultado = 125, ''
        log = controle
    ok = codigo == 0 and v['sucesso'] in resultado
    if saida:
        ok = ok and saida.is_file() and saida.stat().st_size > 0 and saida.stat().st_mtime_ns != antes
    def gravar(estado):
        try:
            atual = aprovada(estado, P.Plano(C.arquivo_plano(pasta)), repo)
            estavel = foto == retrato(estado, repo, atual, nome) and C.mesmo_fp(fp, C.fingerprint(str(base)))
        except Lacuna:
            estavel = False
        reg = dict(id=eid, tipo='arquitetura', repo=repo, area=nome, onda=C.onda_ativa(e),
                   inicio=inicio, fim=C.agora(), log=log, comando=cmd, decisao=args.decisao,
                   fingerprint=fp, selo=selo(foto), verificador=chave, regras=v['regras'],
                   controle=controle, exit_controle=negativo, versao=v['versao'], exit=codigo, ok=ok and estavel, suite_inteira=False)
        estado['execucoes'].append(reg)
        return reg['ok']
    passou = C.atualizar(pasta, gravar)
    print('%s %s: %s (%s)' % (eid, chave, 'OK' if passou else
          'pendente' if codigo in (0, 124, 125, 127, 9009) else 'reprovado', log))
    return int(not passou)


def diagnostico(e, p, repo):
    try:
        cfg = aprovada(e, p, repo)
        ativa = e['ondas'].get(C.onda_ativa(e), {})
        eventos = ativa.get('eventos_arquitetura', {}).get(repo, {})
        for nome in cfg['areas']:
            foto = retrato(e, repo, cfg, nome)
            preparada(e, foto)
            ultima = historico(e, repo, nome)[-1]
            exigir(ultima['veredito'] == 'APROVADA', 'reprovação aberta: ' + ultima['id'])
            if nome in eventos:
                exigir(uso_valido(e, foto, eventos[nome]), 'revisão de uso pendente: ' + nome)
    except Lacuna as exc:
        return str(exc)
    return None


def escopos_revisao(e, p, reg):
    """Congela as áreas da revisão normal para que ela também cubra os eventos."""
    res = {}
    for repo in reg['fingerprints']:
        cfg = aprovada(e, p, repo)
        if reg['integral']:
            nomes = cfg['areas']
        else:
            base = raiz(e, repo)
            destinos = alterados(base, e['ondas'][reg['onda']]['baseline'][repo])
            for t in p.onda(reg['onda'])['tarefas'].values():
                if P.repo_de(t) == repo:
                    destinos.update(P.onde_de(t))
            nomes = delimitar(base, cfg, destinos)
        for nome in sorted(nomes):
            foto = retrato(e, repo, cfg, nome)
            preparada(e, foto)
            res.setdefault(repo, {})[nome] = selo(foto)
    return res


def tabela(e, p, reg):
    linhas = ['', '## Arquitetura', '', '| Repo | Área | Regra | Evidência e conclusão |', '|---|---|---|---|']
    for repo, areas in reg['arquitetura'].items():
        for nome in areas:
            for k in aprovada(e, p, repo)['areas'][nome]['regras']:
                linhas.append('| %s | %s | %s | <arquivo:linha conclusão> |' % (repo, nome, k))
    return '\n'.join(linhas) + '\n'


def validar_tabela(e, p, reg, corpo):
    exigir(reg.get('arquitetura') == escopos_revisao(e, p, reg), 'cobertura alterada durante a revisão')
    linhas = C.linhas_de_tabela(C.secao(corpo, r'^arquitetura') or '')
    resultados = []
    for repo, areas in reg['arquitetura'].items():
        cfg = aprovada(e, p, repo)
        for nome in areas:
            foto = retrato(e, repo, cfg, nome)
            fp = reg['fingerprints'][repo]
            verificar_provas(e, foto, fp)
            itens = [c[2] + '=' + c[3] for c in linhas if len(c) == 4 and c[:2] == [repo, nome]]
            etapa = 'integral' if reg['integral'] else 'uso'
            provas = validar_provas(e, foto, cfg, etapa, itens)
            resultados.append((repo, dict(id=reg['id'], etapa=etapa, onda=reg['onda'], area=nome,
                                          revisor=reg['id'], veredito='APROVADA', provas=provas, selo=selo(foto),
                                          implementacao=comprova_uso(provas, foto, cfg),
                                          fingerprint=fp, commits=commits_da_onda(e, reg['onda'], repo),
                                          validada_em=C.agora())))
    return resultados
