"""Política comum de escopo, retomada e evidências. O agente informa o risco."""
import os
import re

import comum as C


def escopo(p):
    """Congela o contrato, sem incluir tarefas, ordem, quantidade ou porte de ondas."""
    if p.contrato is not None:
        return {'itens': p.contrato, 'limites': p.fora_do_escopo.strip()}
    return {'legado': C.selo_por_onda(p.texto)[0],
            'itens': {k: a['texto'].strip() for o in p.ondas for k, a in o['aceites'].items()}}


def _anterior(pasta, ap):
    if ap.get('escopo'):
        return ap['escopo']
    import plano
    caminho = os.path.realpath(os.path.join(pasta, ap.get('copia') or ''))
    if caminho.startswith(os.path.realpath(pasta) + os.sep) and os.path.isfile(caminho):
        antigo = plano.Plano(caminho)
        if ap.get('hash') == C.hash_plano(antigo.texto):
            return escopo(antigo)


def conferir(pasta, estado, p, onda=None):
    aps = estado.get('aprovacoes_plano') or []
    if not aps:
        return 'escopo sem aprovação explícita'
    ap = aps[-1]
    if not p.texto:
        return 'plano ausente'
    import plano
    erros = plano.inconsistencias(p, onda)
    if erros:
        return '; '.join(erros)
    anterior = _anterior(pasta, ap)
    atual = escopo(p)
    if not anterior:
        # Sem cópia, os selos originais ainda comprovam partes independentes.
        if ap.get('hash') == C.hash_plano(p.texto):
            return
        comum, ondas = C.selo_por_onda(p.texto)
        if (onda and ap.get('hash_comum') == comum and ondas.get(onda)
                and ondas[onda] == (ap.get('hash_ondas') or {}).get(onda)):
            return
        return 'aprovação incompleta: esclarecer o escopo de %s' % (onda or 'toda a demanda')
    if anterior == atual:
        return
    if {k: v for k, v in anterior.items() if k != 'itens'} != {
            k: v for k, v in atual.items() if k != 'itens'}:
        return 'limites ou contexto aprovado alterados; confirme a mudança'
    a, b = anterior['itens'], atual['itens']
    diff = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
    if onda:
        usados = set(p.onda(onda)['aceites'])
        # Requisitos sem mapa de dependências são comuns a todo o trabalho.
        diff = {k for k in diff if k in usados or not k.startswith('A')}
    if diff:
        return 'aprovação necessária para: ' + ', '.join(sorted(diff))


def versao(p, fps):
    return {'escopo': escopo(p), 'repos': {
        k: [v.get('conteudo') or v.get('assinatura'), v.get('excluir')] for k, v in fps.items()}}


def alto(o, eo):
    return any(r in ('alto', 'critico') for r in (o.get('risco'), eo.get('risco')))


def cobertura(p, oid=None):
    return {k: a['texto'] for o in p.ondas if oid is None or o['id'] == oid
            for k, a in o['aceites'].items() if not a['reclassificado']}


def revisao_atual(estado, p, fps, repos, oid=None):
    """A confirmação mecânica não substitui o parecer de outro agente."""
    for r in reversed(estado['revisoes']):
        if oid and r['onda'] != oid and not r.get('integral'):
            continue
        if not oid and not r.get('integral'):
            continue
        if r.get('invalidada_por_baseline') or not r.get('validada_em'):
            return None
        if r.get('tipo') != 'subagente' or r.get('veredito') != 'APROVADA':
            return None
        if not all(C.mesmo_fp(r.get('fingerprints', {}).get(k), fps.get(k)) for k in repos):
            return None
        if r.get('escopo') == escopo(p) and r.get('cobertura') == cobertura(p, None if r.get('integral') else oid):
            return r
        if oid and not r.get('escopo') and r.get('hash_onda') == C.hash_da_onda(p.texto, oid):
            return r
        return None


def ultima_suite(estado, repo, fp):
    import testes
    for e in reversed(estado['execucoes']):
        if e['repo'] != repo or not testes.vigente(e) or not C.mesmo_fp(e.get('fingerprint'), fp):
            continue
        if e['tipo'] in ('teste', 'build') and not e.get('ok'):
            return e
        if e['tipo'] == 'teste' and e.get('suite_inteira') and not e.get('classes'):
            return e


def exigencias(estado, p, fps, repos, oid=None):
    """Retorna faltas e falhas observadas separadamente. Só faltas admitem ressalva."""
    faltas, falhas = [], []
    for repo in sorted(repos):
        e = ultima_suite(estado, repo, fps.get(repo))
        if not e:
            faltas.append('suite-' + repo)
        elif not e.get('ok'):
            falhas.append(e)
    rv = revisao_atual(estado, p, fps, repos, oid)
    if not rv:
        faltas.append('revisao')
    return faltas, falhas, rv


def conferir_reprovacoes(rel, estado, p, oid=None):
    ondas = {oid} if oid else ({o['id'] for o in p.ondas} | set(estado['ondas']))
    for identificador in sorted(ondas):
        for r in reversed(estado['revisoes']):
            if r.get('onda') != identificador and not r.get('integral'):
                continue
            if not r.get('validada_em') or r.get('invalidada_por_baseline') or r.get('tipo') == 'mecanica':
                continue
            if r.get('veredito') == 'REPROVADA':
                rel.erro('revisão reprovada: %s. Corrija e solicite nova revisão' % r['id'])
            break


def validar_entrega(rel, estado, p, fps, repos, args, oid=None, revisor=None):
    import decisoes as D
    import testes
    conferir_reprovacoes(rel, estado, p, oid)
    faltas, falhas, rv = exigencias(estado, p, fps, repos, oid)
    if revisor and revisor.strip():
        if 'revisao' in faltas:
            faltas.remove('revisao')
    excecoes = dict((rv or {}).get('excecoes') or {})
    if revisor:
        excecoes.update(excecoes_de(args))
    for e in falhas:
        if not e.get('suite_inteira') or not testes.so_falhas_de_teste(e) or not excecoes.get(e['id']):
            rel.erro('%s: falha de %s exige correção ou preexistência comprovada pelo revisor' %
                     (e['repo'], e['id']))
        else:
            rel.aviso('%s: exceção confirmada pelo revisor: %s' % (e['id'], excecoes[e['id']]))
    if not faltas:
        return None
    alvo = (('onda-' + oid) if oid else 'demanda') + ':' + ','.join(faltas)
    did = getattr(args, 'ressalva', None)
    d = D.achar(estado, did) if did else None
    if (not d or d.get('alvo') != alvo or d.get('versao') != versao(p, fps)
            or d.get('usada_em') or D.exigir(estado, did, para='ressalva', alvo=alvo)):
        rel.erro('validação pendente: %s. Se inviável, registre autorização explícita com '
                 '--para ressalva --alvo %s e informe --ressalva D<n>' % (', '.join(faltas), alvo))
        return None
    rel.aviso('encerramento com ressalva %s: %s' % (did, alvo))
    return {'decisao': did, 'pendentes': faltas, 'risco': d['texto']}


def excecoes_de(args):
    resultado = {}
    for item in getattr(args, 'excecao', None) or []:
        eid, _, motivo = item.partition('=')
        if not re.fullmatch(r'E\d+', eid) or not motivo.strip():
            raise SystemExit('use --excecao "E<n>=evidência comparativa e justificativa do revisor"')
        resultado[eid] = motivo.strip()
    return resultado
