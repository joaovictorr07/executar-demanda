"""Regressões em repositórios descartáveis. Use --cenario unidades para o subconjunto unitário."""
import contextlib
import comum as C
C.configurar_saida()
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
DEMANDA = os.path.join(AQUI, 'demanda.py')


class Resultado(object):
    def __init__(self):
        self.ok = self.falhas = 0

    def registrar(self, nome, ok, detalhe=''):
        print('[%s] %s%s' % ('OK  ' if ok else 'FALHA', nome, '' if ok or not detalhe else '\n       ' +
                                 detalhe.strip().replace('\n', '\n       ')[:1500]))
        if ok:
            self.ok += 1
        else:
            self.falhas += 1

    def resumo(self):
        print('\n%d verificação(ões), %d falha(s)' % (self.ok + self.falhas, self.falhas))
        return 1 if self.falhas else 0


# ------------------------------------------------------------------------------ fixtures

CALC = '''# Python disfarçado de Java: o autoteste precisa das regras de caminho de Java.
def desconto(valor, vip):
    if vip:
        return valor * 0.9
    return valor


def grande(qtd):
    return qtd > 10
'''

TESTE = '''# @Test
def test_vip():
    assert desconto(100, True) == 90


# @Test
def test_normal():
    assert desconto(100, False) == 100


# @Test
def test_grande():
    assert grande(11) is True
'''

TESTE_FRONTEIRA = '''

# @Test
def test_grande_fronteira():
    assert grande(10) is False
'''

RUNNER = r'''import glob, os, sys, traceback
ns = {}
try:
    exec(open('src/main/Calc.java').read(), ns)
except Exception:
    traceback.print_exc()
    print('COMPILATION ERROR')
    sys.exit(2)
total = [0, 0, 0]
for padrao in (sys.argv[1].split(',') if len(sys.argv) > 1 and sys.argv[1] else ['*Test']):
    for arq in sorted(glob.glob('src/test/%s.java' % padrao)):
        classe = os.path.basename(arq)[:-5]
        tns = dict(ns)
        exec(open(arq).read(), tns)
        n = f = e = p = 0
        for nome, fn in sorted(tns.items()):
            if nome.startswith('pular_test_') and callable(fn):
                n += 1
                p += 1
                continue
            if nome.startswith('test_') and callable(fn):
                n += 1
                try:
                    fn()
                except AssertionError:
                    f += 1
                except Exception:
                    e += 1
        print('Tests run: %d, Failures: %d, Errors: %d, Skipped: %d, Time elapsed: 0.01 s - in %s' % (n, f, e, p, classe))
        total[0] += n; total[1] += f; total[2] += e
print('Tests run: %d, Failures: %d, Errors: %d, Skipped: 0' % tuple(total))
sys.exit(1 if total[1] or total[2] else 0)
'''

HOOK = '''#!/bin/sh
msg=$(cat "$1")
echo "$(git rev-parse --abbrev-ref HEAD) $(date +%F' '%T) - $msg" > "$1"
'''

ANALISE = '''# 999/2026 — Autoteste

## Requisitos por assunto

### DESCONTO

**Funcional** (→ ER)
- Cliente VIP paga 90% do valor.
- Pedido com mais de 10 itens é grande; com 10 itens, não é grande.

## Pontos em aberto

| Assunto | Pergunta | Quem responde |
|---|---|---|
| DESCONTO | Qual o percentual do desconto VIP? | analista |
'''

PLANO = '''# Autoteste da skill (999/2026)

> Análise: `analise-999-2026.md` · Repos: `api` · Branch: `T999-JVP`

## Contexto

Fixture do autoteste.

## Decisões

<!-- gerado:decisoes:inicio -->
<!-- gerado:decisoes:fim -->

## Fora do escopo

- Tudo o que não é desconto.

## Riscos

| # | Risco | Mitigação |
|---|---|---|
| R1 | Fronteira do "grande" errada. | Mutante de fronteira. |

## Matriz de gate

| Repo | Camada | Teste exigido | Comando |
|---|---|---|---|
| api | serviço | unitário | `python runner.py` |

## Pontos em aberto da análise

| Assunto | Pergunta | Situação |
|---|---|---|
| DESCONTO | Qual o percentual do desconto VIP? | {situacao} |

# Ondas

## Onda 1 — Desconto

**Origem:** DESCONTO
**Risco:** normal
{extra}
**Aceite 1**

- [{m}] A1.1 Cliente VIP paga 90% do valor (análise: DESCONTO #1).
- [{m}] A1.2 Pedido com mais de 10 itens é grande; com 10, não (análise: DESCONTO #2).

### Tarefas

#### T1.1 — Desconto e porte do pedido

- **Repo:** api
- **Onde:** `src/main/Calc.java`, `src/test/CalcTest.java`
- **Aceite:** A1.1, A1.2
- **Teste:** `CalcTest`
- **Gate:** rapido
- **Depende de:** —
'''

PLANO_TORTO = '''# Torto (999/2026)

## Contexto

x

## Premissas assumidas

- o VIP é 10%

## Matriz de gate

| Repo | Camada | Teste exigido | Comando |
|---|---|---|---|
| api | serviço | unitário | x |

# Ondas

## Onda 1 — Desconto

**Origem:** DESCONTO
**Risco:** qualquer

**Aceite 1**

- [ ] A1.1 Coberto.
- [ ] A1.2 Sem tarefa.

### Tarefas

#### T1.1 — Algo

- **Repo:** web
- **Onde:** `a`
- **Aceite:** A1.1, A1.9
- **Teste:** `XTest`
- **Depende de:** T2.1

## Onda 2 — Depois

**Origem:** DESCONTO
**Risco:** normal

**Aceite 2**

- [ ] A2.1 Coisa.

### Tarefas

#### T2.1 — Outra

- **Repo:** api
- **Onde:** `b`
- **Aceite:** A2.1
- **Teste:** nenhum — só build
- **Gate:** build
'''


# ------------------------------------------------------------------------------ utilidades

PROJ = '999 - 2026'
EXTRA16 = ''.join('\n#### T1.%d — Extra %d\n\n- **Repo:** api\n- **Onde:** `src/main/Calc.java`\n'
                  '- **Aceite:** A1.1\n- **Teste:** `CalcTest`\n- **Gate:** rapido\n' % (k, k) for k in range(2, 18))


class Ambiente(object):
    def __init__(self):
        self.base = tempfile.mkdtemp(prefix='autoteste-demanda-')
        self.raiz = os.path.join(self.base, 'projetos')
        self.proj = os.path.join(self.raiz, PROJ)
        self.repo = os.path.join(self.base, 'repo-api')
        # a marca que `demanda.py` exige para aceitar EXEC_DEMANDA_*: só pasta de teste sob o temporário
        with open(os.path.join(self.base, '.autoteste-demanda'), 'w') as fh:
            fh.write('pasta do autoteste da skill executar-demanda\n')
        self.env = dict(os.environ, EXEC_DEMANDA_AUTOTESTE=self.base, EXEC_DEMANDA_RAIZ=self.raiz,
                        EXEC_DEMANDA_SCRATCH=os.path.join(self.base, 'scratch'),
                        EXEC_DEMANDA_LICOES=os.path.join(self.base, 'licoes'),
                        EXEC_DEMANDA_SKILL_DIR=os.path.join(self.base, 'skill'),
                        GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, PYTHONUTF8='1')
        os.makedirs(self.proj)
        # Uma "skill" de mentira, versionada, para provar o congelamento sem tocar na real.
        self.skill = os.path.join(self.base, 'skill')
        os.makedirs(self.skill)
        for args in (('init', '-q'), ('config', 'user.name', 'x'), ('config', 'user.email', 'x@x.invalid'),
                     ('config', 'core.hooksPath', os.devnull), ('commit', '-q', '--allow-empty', '-m', 'v1')):
            subprocess.run(['git', '-C', self.skill] + list(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def decidir(self, fala, texto, para=None, alvo=None):
        """O usuário diz `fala`; registra a decisão citando-a (com a finalidade `para`, se o gate pede). Devolve o D<n>."""
        extra = (['--para', para] if para else []) + (['--alvo', alvo] if alvo else [])
        c, o = self.demanda('decisao', 'add', PROJ, '--texto', texto, '--fonte', 'usuario', '--citacao', fala, *extra)
        m = re.search(r'(D\d+) registrada', o)
        if not m:
            raise AssertionError('decisão não registrada: ' + o)
        return m.group(1)

    def decisao_fixture(self):
        """Decisão D0 do usuário plantada direto no livro (sem gastar o contador): autoriza o comando de teste do
        perfil genérico, que o `configurar` pede com decisão e que vem antes do D1 dos cenários."""
        import comum as C_
        e = C_.carregar_estado(self.proj)
        e.setdefault('decisoes', []).append({
            'id': 'D0', 'fonte': 'usuario', 'texto': 'comando de teste do autoteste', 'citacao': 'fixture', 'para': 'configurar',
            'ref': '', 'registrada_em': '2026-01-01T00:00:00-03:00', 'onda': None, 'revogada_por': None})
        C_.salvar_estado(self.proj, e)

    def skill_git(self, *args):
        subprocess.run(['git', '-C', self.skill] + list(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def demanda(self, *args):
        proc = subprocess.run([sys.executable, DEMANDA] + list(args), env=self.env, cwd=self.base,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        return proc.returncode, proc.stdout.decode('utf-8', 'replace')

    def git(self, *args):
        proc = subprocess.run(['git', '-C', self.repo] + list(args), env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        return proc.stdout.decode('utf-8', 'replace').strip()

    def escrever(self, rel, texto, no_repo=True):
        caminho = os.path.join(self.repo if no_repo else self.proj, rel)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, 'w', encoding='utf-8') as fh:
            fh.write(texto)
        return caminho

    def ler(self, rel, no_repo=False):
        with open(os.path.join(self.repo if no_repo else self.proj, rel), encoding='utf-8') as fh:
            return fh.read()

    def estado(self):
        with open(os.path.join(self.proj, '.execucao.json'), encoding='utf-8') as fh:
            return json.load(fh)

    def plano(self, situacao='Respondido — D1', extra='', marcado=' ', trocas=()):
        texto = "```arquitetura\n{\"api\":{\"origem\":\"brownfield\",\"areas\":{\".\":{\"responsabilidade\":\"Calcular valores\",\"regras\":{\"R\":\"Cálculo local sem acesso à rede\"}}}}}\n```\n" + PLANO.format(situacao=situacao, extra=extra, m=marcado)
        for de, para in trocas:
            assert de in texto, de
            texto = texto.replace(de, para)
        self.escrever('PLANO-999-2026.md', texto, no_repo=False)

    def linha_de(self, rel, trecho):
        for i, ln in enumerate(self.ler(rel, no_repo=True).splitlines(), 1):
            if trecho in ln:
                return i
        raise AssertionError('%s não achado em %s' % (trecho, rel))


def preparar_repo(a, legado=False):
    os.makedirs(a.repo)
    a.git('init', '-q', '-b', 'T999-JVP')
    a.git('config', 'user.name', 'Autoteste')
    a.git('config', 'user.email', 'autoteste@exemplo.invalid')
    a.git('config', 'user.sigladev', 'DES-TST')
    hooks = os.path.join(a.base, 'hooks')
    os.makedirs(hooks)
    with open(os.path.join(hooks, 'prepare-commit-msg'), 'w') as fh:
        fh.write(HOOK)
    os.chmod(os.path.join(hooks, 'prepare-commit-msg'), 0o755)
    a.git('config', 'core.hooksPath', hooks)
    a.escrever('AGENTS.md', 'Cálculo local sem acesso à rede')
    a.escrever('runner.py', RUNNER)
    a.escrever('src/main/Calc.java', 'def desconto(valor, vip):\n    return valor\n\n\ndef grande(qtd):\n    return False\n')
    a.escrever('src/test/CalcTest.java', '# @Test\ndef test_normal():\n    assert desconto(100, False) == 100\n')
    a.escrever('.gitignore', 'target/\n__pycache__/\n')
    if legado:
        # uma classe que já falhava antes da demanda: a suíte inteira nunca passa, e o fechamento só a aceita se
        # o usuário a registrar como preexistente
        a.escrever('src/test/LegadoTest.java', '# @Test\ndef test_legado():\n    assert 1 == 2\n')
    a.git('add', '-A')
    a.git('commit', '-q', '-m', 'base')


# ------------------------------------------------------------------------------ cenário

def checar_unidades(r):
    sys.path.insert(0, AQUI)
    import testes as T
    import comum as C
    import plano as P_
    q4 = {'ordem_tarefas': ['T1', 'T2', 'T3', 'T4'], 'risco': 'normal'}
    r.registrar('porte: até 4 tarefas e risco normal é leve', P_.porte(q4) == 'leve'
                and P_.porte(dict(q4, ordem_tarefas=['a'])) == 'leve', '')
    r.registrar('porte: 5 tarefas não é leve; risco alto não é leve; mais de 10 é grande',
                P_.porte(dict(q4, ordem_tarefas=['a'] * 5)) == 'normal'
                and P_.porte(dict(q4, risco='alto')) == 'normal'
                and P_.porte(dict(q4, ordem_tarefas=['a'] * 11)) == 'grande', '')
    r.registrar('onda histórica: sem `consolidada` é histórica, com rótulo pelo campo regras',
                C.historica({'regras': 3}) and C.historica({}) and not C.historica({'consolidada': True})
                and C.rotulo_regras({}) == 'r1' and C.rotulo_regras({'regras': 2}) == 'r2'
                and C.rotulo_regras({'consolidada': True}) == 'atual', '')
    _pv = os.path.join(tempfile.mkdtemp(prefix='autoteste-plano-'), 'PLANO-1-2026.md')
    with open(_pv, 'w', encoding='utf-8') as fh:
        fh.write('# X (1/2026)\n\n## Decisões\n\n<!-- gerado:decisoes:inicio -->\n'
                 '| D2 | código [A VERIFICAR] | usuário: “Fica [A VERIFICAR]” | 27/10/2026 |\n'
                 '<!-- gerado:decisoes:fim -->\n\n## Riscos\n\nbase [A VERIFICAR]\n')
    r.registrar('[A VERIFICAR] no bloco gerado de decisões não conta como fora das ondas; fora do bloco conta',
                P_.Plano(_pv).a_verificar_fora == 1, str(P_.Plano(_pv).a_verificar_fora))
    import mutantes as M_
    import revisao as RV_
    m1 = {'id': 'M1', 'resultado': 'morto'}
    m2 = {'id': 'M2', 'resultado': 'morto', 'reconfirma': 'M1', 'heranca': 'relaxada', 'herdado_de': 'RV2'}
    m3 = {'id': 'M3', 'resultado': 'morto', 'reconfirma': 'M1'}
    m4 = {'id': 'M4', 'resultado': 'morto', 'reaplica': 'M2'}
    m5 = {'id': 'M5', 'resultado': 'sobrevivente', 'reconfirma': 'M1'}
    m6 = {'id': 'M6', 'resultado': 'morto', 'reconfirma': 'M1', 'herdado_de': 'RV2'}
    m7 = {'id': 'M7', 'resultado': 'morto', 'heranca': 'relaxada', 'herdado_de': 'RV2'}
    m8 = {'id': 'M8', 'resultado': 'morto', 'reconfirma': 'M7'}
    est_m = {'sessoes_mutacao': [{'mutantes': [m1]}, {'mutantes': [m2, m7]}, {'mutantes': [m3, m4, m5, m6, m8]}]}
    r.registrar('amostra relaxada: a origem segue reconfirma e reaplica até o primeiro mutante',
                [M_.origem_do_mutante(est_m, m) for m in (m1, m2, m3, m4, m7)] == ['M1', 'M1', 'M1', 'M1', 'M7'], '')
    r.registrar('amostra relaxada: a reconfirmação do original conta para o relaxado que já o reconfirmava',
                RV_.amostra_reaplicada(est_m, [m2, m3], [m2]) == {'M1'}, '')
    r.registrar('amostra relaxada: a reconfirmação direta do relaxado segue contando',
                RV_.amostra_reaplicada(est_m, [m7, m8], [m7]) == {'M7'}, '')
    r.registrar('amostra relaxada: sobrevivente, herdado e mutação de outra origem não contam',
                RV_.amostra_reaplicada(est_m, [m2, m5, m6, m8], [m2]) == set(), '')
    # o original relaxado e a reconfirmação dele (também relaxada) são uma mutação só: exige 1, não 2
    m9 = {'id': 'M9', 'resultado': 'morto', 'reconfirma': 'M7', 'heranca': 'relaxada', 'herdado_de': 'RV3'}
    est_m['sessoes_mutacao'].append({'mutantes': [m9]})
    r.registrar('amostra relaxada: a exigência conta pela origem (original + reconfirmação dele = 1)',
                RV_.exigencia_amostra(est_m, [m7, m9]) == ({'M7'}, 1)
                and RV_.exigencia_amostra(est_m, [m2, m7, m9]) == ({'M1', 'M7'}, 2)
                and len(RV_.amostra_reaplicada(est_m, [m7, m9, m8], [m7, m9])) >= RV_.exigencia_amostra(est_m, [m7, m9])[1],
                '')
    ciclo = {'sessoes_mutacao': [{'mutantes': [{'id': 'X1', 'reconfirma': 'X2'}, {'id': 'X2', 'reconfirma': 'X1'}]}]}
    r.registrar('amostra relaxada: um ciclo de reaplicações não trava a busca da origem',
                M_.origem_do_mutante(ciclo, ciclo['sessoes_mutacao'][0]['mutantes'][0]) in {'X1', 'X2'}, '')
    import onda as O_
    # o critério do fechamento, compartilhado com a trava da rodada de confirmação: morto em linha fora
    # do diff da onda não cobre o aceite nem conta para o mínimo; linha repetida cobre e conta uma vez
    _o_fake = {'aceites': {'A1.1': {}, 'A1.2': {}}, 'tarefas': {}, 'risco': 'normal', 'ordem_tarefas': ['T1.1']}
    _vm = [{'id': 'X1', 'aceite': 'A1.1', 'resultado': 'morto', 'morto_por': 'falha', 'repo': 'api', 'arquivo': 'a', 'linha': 1},
           {'id': 'X2', 'aceite': 'A1.1', 'resultado': 'morto', 'morto_por': 'falha', 'repo': 'api', 'arquivo': 'a', 'linha': 1},
           {'id': 'X3', 'aceite': 'A1.2', 'resultado': 'morto', 'morto_por': 'falha', 'repo': 'api', 'arquivo': 'b',
            'linha': 9, 'no_diff_da_onda': False, 'classes_que_falharam': ['BTest']}]
    _mortos, _cob, _av = O_.avaliar_mortos({'repos': {}}, _o_fake, {}, _vm + [_vm[0]])
    r.registrar('avaliar_mortos: fora do diff não cobre, linha repetida conta uma vez, id repetido é ignorado',
                [m['id'] for m in _mortos] == ['X1'] and _cob == {'A1.1'} and len(_av) == 2, str((_mortos, _cob, _av)))
    from unittest.mock import patch
    def _skip_record(identidade, run, skipped, ok=True, classe='a.SchemaTest', conteudo='skip-fp'):
        return {'id': identidade, 'repo': 'api', 'tipo': 'teste', 'ok': ok,
                'fingerprint': {'conteudo': conteudo, 'excluir': 'x'},
                'por_classe': {classe: {'run': run, 'pulados': skipped, 'falhas': 0, 'erros': 0}}}
    def _skips(execs, legado=0):
        fresh = T.execucoes_frescas({'execucoes': execs}, 'api', {'conteudo': 'skip-fp', 'excluir': 'x'})
        rel_ = C.Relatorio()
        with patch.object(O_, '_desligados_na_base', return_value=legado):
            O_._pulados(rel_, 'unused', 'base', 'api', {'SchemaTest'}, fresh)
        return rel_
    skipped = _skip_record('E1', 2, 2)
    complete = _skip_record('E2', 2, 0)
    r.registrar('pulados: execução posterior completa supera skip e preserva aviso do histórico',
                not _skips([skipped, complete]).erros and bool(_skips([skipped, complete]).avisos), '')
    r.registrar('pulados: execução parcial não supera casos pulados',
                bool(_skips([skipped, _skip_record('E2', 1, 0)]).erros), '')
    r.registrar('pulados: novo skip depois da execução completa volta a recusar',
                bool(_skips([skipped, complete, _skip_record('E3', 2, 1)]).erros), '')
    r.registrar('pulados: execução falha não supera skip',
                bool(_skips([skipped, _skip_record('E2', 2, 0, ok=False)]).erros), '')
    r.registrar('pulados: outro fingerprint não supera skip do código atual',
                bool(_skips([skipped, _skip_record('E2', 2, 0, conteudo='outro')]).erros), '')
    r.registrar('pulados: outra classe não supera skip',
                bool(_skips([skipped, _skip_record('E2', 2, 0, classe='a.OutraTest')]).erros), '')
    r.registrar('pulados: relatório vazio não supera skip',
                bool(_skips([skipped, _skip_record('E2', 0, 0)]).erros), '')
    r.registrar('pulados: skip sem execução posterior continua recusado', bool(_skips([skipped]).erros), '')
    r.registrar('pulados: somente execução completa não cria aviso de supersessão',
                not _skips([complete]).erros and not _skips([complete]).avisos, '')
    r.registrar('pulados: quantidade desligada na baseline mantém a regra anterior',
                not _skips([_skip_record('E1', 2, 1)], legado=1).erros, '')
    falha_leg = {'id': 'E1', 'repo': 'api', 'tipo': 'teste', 'ok': False, 'suite_inteira': True,
                 'fingerprint': {'conteudo': 'c1', 'excluir': 'x'}, 'problemas': ['exit 1', '1 falha(s), 0 erro(s)'],
                 'por_classe': {'a.LegadoTest': {'run': 1, 'falhas': 1, 'erros': 0, 'pulados': 0},
                                'a.CalcTest': {'run': 3, 'falhas': 0, 'erros': 0, 'pulados': 0}}}
    r.registrar('suíte inteira: falha sem contagem por classe não é falha de teste aceitável',
                not T.so_falhas_de_teste(dict(falha_leg, por_classe={}, problemas=['nenhuma contagem de testes encontrada']))
                and not T.so_falhas_de_teste(dict(falha_leg, problemas=['exit 1', 'o código mudou durante a execução (fingerprint antes ≠ depois)'])), '')
    r.registrar('testar: sem relatório, a causa provável vem junto',
                'spec não compilou ou a seleção não casou nenhum spec' in T._causa_sem_contagem({'relatorios': 'x/*.xml'}, ''), '')
    # congelamento da skill num repositório com outros packs: só conta o commit que toca a pasta da skill
    _tmp = tempfile.mkdtemp(prefix='autoteste-skill-')
    try:
        def _g(*args):
            return subprocess.run(['git', '-C', _tmp] + list(args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode().strip()
        for args in (('init', '-q'), ('config', 'user.name', 'x'), ('config', 'user.email', 'x@x.invalid'),
                     ('config', 'core.hooksPath', os.devnull)):
            _g(*args)
        os.makedirs(os.path.join(_tmp, 'pack', 'skill')), os.makedirs(os.path.join(_tmp, 'outro'))
        open(os.path.join(_tmp, 'pack', 'skill', 'a.py'), 'w').write('1\n')
        _g('add', '-A'), _g('commit', '-q', '-m', 'skill 1')
        c_skill = _g('rev-parse', 'HEAD')
        _antes = C.SKILL_DIR
        C.SKILL_DIR = os.path.join(_tmp, 'pack', 'skill')
        v1 = C.versao_skill()
        open(os.path.join(_tmp, 'outro', 'b.py'), 'w').write('x\n')
        r.registrar('skill congelada: arquivo não commitado fora da pasta da skill não a suja',
                    v1['commit'] == c_skill and C.versao_skill()['sujo'] is False, str(C.versao_skill()))
        _g('add', '-A'), _g('commit', '-q', '-m', 'outro pack')
        v2 = C.versao_skill()
        r.registrar('skill congelada: commit em outro pack não muda a versão da skill',
                    v2['commit'] == c_skill and C.skill_mudou({'skill': v1}) is None, str(v2))
        open(os.path.join(_tmp, 'pack', 'skill', 'a.py'), 'w').write('2\n')
        r.registrar('skill congelada: alteração não commitada na pasta da skill a suja', C.versao_skill()['sujo'] is True, '')
        _g('add', '-A'), _g('commit', '-q', '-m', 'skill 2')
        r.registrar('skill congelada: commit que toca a pasta da skill a muda',
                    C.versao_skill()['commit'] != c_skill and bool(C.skill_mudou({'skill': v1})), '')
        C.SKILL_DIR = _antes
    finally:
        shutil.rmtree(_tmp, ignore_errors=True)
    import estado as E_
    import datetime as _dt
    def _i(h, m=0): return _dt.datetime(2026, 10, 9, h, m).astimezone().isoformat()
    ev = [E_._t(_i(9)), E_._t(_i(9, 20)), E_._t(_i(14))]
    r.registrar('tempo ativo: intervalo acima do corte conta só o corte', abs(E_.tempo_ativo_h(ev) - (20 * 60 + 45 * 60) / 3600.0) < 1e-6, '')
    iv = [(E_._t(_i(9)), E_._t(_i(10))), (E_._t(_i(9, 30)), E_._t(_i(10, 30))), (E_._t(_i(12)), E_._t(_i(13)))]
    r.registrar('conferência: a união não conta duas vezes a sobreposição', abs(E_.uniao_h(iv) - 2.5) < 1e-6, str(E_.uniao_h(iv)))
    r.registrar('tempo ativo: sem eventos, zero', E_.tempo_ativo_h([]) == 0 and E_.tempo_ativo_h([ev[0]]) == 0, '')
    base_ = {'tempo': {'ativo_h': 4.0, 'conferencia_h': 1.0}, 'esforco': {'rodadas': 3, 'mutantes': 10, 'decisoes': 2, 'linhas_producao': 100},
             'qualidade': {'taxa_sobrevivencia': 0.1, 'defeitos_no_processo': 1, 'defeitos_escapados': 0}}
    res_ = E_.resumo_por_regras([dict(base_, regras='atual', estado='fechada'),
                                 dict(base_, regras='atual', estado='em_execucao', tempo={'ativo_h': 0.1, 'conferencia_h': 0.0})])
    r.registrar('medianas por regras: onda em andamento fica fora da mediana e é contada à parte',
                res_[0]['ondas'] == 1 and res_[0]['em_andamento'] == 1 and res_[0]['ativo_h'] == 4.0 and res_[0]['defeitos'] == 2, str(res_))
    r.registrar('mediana: ignora o que não tem valor', E_._mediana([None, 3, 1, 2]) == 2 and E_._mediana([None]) is None, '')
    d = tempfile.mkdtemp(prefix='autoteste-xml-')
    try:
        os.makedirs(os.path.join(d, 'target', 'surefire-reports'))
        with open(os.path.join(d, 'target', 'surefire-reports', 'TEST-a.b.FooTest.xml'), 'w') as fh:
            fh.write('<?xml version="1.0"?><testsuite name="a.b.FooTest" tests="5" failures="1" '
                     'errors="0" skipped="2"><testcase name="x"/></testsuite>')
        tot, por = T.extrair_totais(d, 'target/surefire-reports/TEST-*.xml', 0, '')
        r.registrar('Surefire XML: contagem por classe, pelo nome qualificado', tot == {'run': 5, 'falhas': 1, 'erros': 0, 'pulados': 2}
                    and 'a.b.FooTest' in por, str((tot, por)))
        tot, por = T.extrair_totais(d, 'target/surefire-reports/TEST-*.xml', 10 ** 11, '')
        r.registrar('Surefire XML: relatório velho é ignorado', tot is None, str(tot))
        padrao = 'target/surefire-reports/TEST-*.xml'
        antes = T.retratar_relatorios(d, padrao)
        tot, por = T.extrair_totais(d, padrao, os.path.getmtime(os.path.join(d, 'target', 'surefire-reports',
                                                                          'TEST-a.b.FooTest.xml')), '', antes)
        r.registrar('Surefire XML: relatório de menos de 1 s antes, não reescrito, é ignorado (mutante que não compila)',
                    tot is None, str(tot))
        with open(os.path.join(d, 'target', 'surefire-reports', 'TEST-a.b.FooTest.xml'), 'w') as fh:
            fh.write('<?xml version="1.0"?><testsuite name="a.b.FooTest" tests="5" failures="0" '
                     'errors="0" skipped="0"><testcase name="x"/></testsuite>')
        os.utime(os.path.join(d, 'target', 'surefire-reports', 'TEST-a.b.FooTest.xml'),
                 ns=(antes[os.path.normpath(os.path.join(d, padrao.replace('TEST-*', 'TEST-a.b.FooTest')))] + 1000,) * 2)
        tot, por = T.extrair_totais(d, padrao, 0, '', antes)
        r.registrar('Surefire XML: relatório reescrito pela execução é lido', tot == {'run': 5, 'falhas': 0, 'erros': 0,
                                                                                    'pulados': 0}, str(tot))
        saida = ('Tests run: 3, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 1 s - in a.BarTest\n'
                 'Results:\nTests run: 3, Failures: 0, Errors: 0, Skipped: 0\n')
        tot, por = T.extrair_totais(d, '', 0, saida)
        r.registrar('Surefire texto: linha por classe', tot and tot['run'] == 3 and 'a.BarTest' in por, str((tot, por)))
        # Homônimas: a antiga passa com 16, a nova falha; o total tem de somar as duas.
        for f in os.listdir(os.path.join(d, 'target', 'surefire-reports')):
            os.remove(os.path.join(d, 'target', 'surefire-reports', f))
        for nome, n, falhas in (('x.velho.ProdutoServiceTest', 16, 0), ('x.service.ProdutoServiceTest', 7, 1)):
            with open(os.path.join(d, 'target', 'surefire-reports', 'TEST-%s.xml' % nome), 'w') as fh:
                fh.write('<?xml version="1.0"?><testsuite name="%s" tests="%d" failures="%d" errors="0" '
                         'skipped="0"><testcase name="x"/></testsuite>' % (nome, n, falhas))
        tot, por = T.extrair_totais(d, padrao, 0, '')
        r.registrar('Surefire: classes homônimas em pacotes diferentes somam, sem uma sobrescrever a outra',
                    tot == {'run': 23, 'falhas': 1, 'erros': 0, 'pulados': 0} and len(por) == 2, str((tot, por)))
        r.registrar('Surefire: nome simples pedido é apontado como ambíguo entre homônimas',
                    T.homonimos('ProdutoServiceTest', por) == ['x.service.ProdutoServiceTest', 'x.velho.ProdutoServiceTest']
                    and T.homonimos('x.service.ProdutoServiceTest', por) == [], str(T.homonimos('ProdutoServiceTest', por)))
        casos = [('ProdutoServiceTest', 'x.service.ProdutoServiceTest', True),
                 ('x.service.ProdutoServiceTest', 'x.service.ProdutoServiceTest', True),
                 ('x.service.ProdutoServiceTest', 'x.velho.ProdutoServiceTest', False),
                 ('x.service.ProdutoServiceTest', 'ProdutoServiceTest', True),
                 ('Produto*Test', 'x.velho.ProdutoServiceTest', True), ('x.service.*Test', 'x.velho.ProdutoServiceTest', False),
                 ('CalcTest', 'CalcTest', True), ('DataGridSpec', 'DataGridSpec', True)]
        errados = [c for c in casos if T.casa_classe(c[0], c[1]) != c[2]]
        r.registrar('classe pedida casa pelo nome simples ou qualificado, sem confundir homônimas', not errados, str(errados))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    import revisao as RVS
    d_t = tempfile.mkdtemp(prefix='autoteste-trecho-')
    try:
        arq_t = os.path.join(d_t, 'FooTest.java')
        with open(arq_t, 'w') as fh:
            fh.write('a\nb\nc\nd\ne\nassertEquals(90, x);\n')
        msg = RVS._onde_esta(arq_t, 'assertEquals(90, x);', 1)
        r.registrar('revisão: trecho citado na linha errada aponta a linha certa',
                    'está na(s) linha(s) 6' in msg and '1: a' in msg, msg)
    finally:
        shutil.rmtree(d_t, ignore_errors=True)
    import revisao as RVS
    r.registrar('revisão: decisão sem fonte disponível não confere esperado',
                'não está disponível' in (RVS.conferir_esperado('D7: `31 dias`', {'analise': None, 'er': None,
                                                                                   'decisoes': {'D7': None}}) or ''))
    fontes = {'analise': None, 'er': None, 'decisoes': {'D35': C.chave('o resource de cada uma das 6 análises chama a fila')}}
    r.registrar('revisão: "análise" dentro do literal da decisão não vira âncora da análise',
                RVS.conferir_esperado('D35: `cada uma das 6 análises`', fontes) is None,
                str(RVS.conferir_esperado('D35: `cada uma das 6 análises`', fontes)))
    r.registrar('revisão: nome de classe com Analise não vira âncora da análise',
                RVS.conferir_esperado('AbstractAnaliseRentabilidadeRepository, D35: `6 análises`', fontes) is None)
    r.registrar('revisão: "análise:" sem análise na pasta continua recusado',
                'nenhum dos documentos está presente na pasta' in (RVS.conferir_esperado('análise: `paga 90%`', fontes) or ''))
    import onda as OND
    so = {'so_testes': True}
    base_m = {'repo': 'api', 'morto_por': 'falha', 'classes_que_falharam': ['FooTest']}
    novos = {'api': {'FooTest'}}
    r.registrar('Só testes: morto por asserção numa classe da onda conta fora do diff',
                OND.conta_fora_do_diff(so, base_m, novos))
    r.registrar('Só testes: morto só por classe antiga não conta',
                not OND.conta_fora_do_diff(so, dict(base_m, classes_que_falharam=['VelhoTest']), novos))
    r.registrar('Só testes: morto por erro (exceção) não conta',
                not OND.conta_fora_do_diff(so, dict(base_m, morto_por='erro'), novos))
    r.registrar('onda comum: mutante fora do diff não conta, mesmo morto por classe da onda',
                not OND.conta_fora_do_diff({'so_testes': False}, base_m, novos))
    def _t(aceite, *onde):
        return {'campos': {'Aceite': aceite, 'Onde': ', '.join('`%s`' % i for i in onde)}}
    comum = {'so_testes': False, 'tarefas': {
        'T1.1': _t('A1.1', 'src/test/java/a/FooTest.java'),
        'T1.2': _t('A1.2', 'src/main/java/a/Foo.java', 'src/test/java/a/FooTest.java'),
        'T1.3': _t('A1.3', 'web/src/app/app-shortcut.spec.ts')}}
    r.registrar('onda comum: aceite cujas tarefas só mexem em teste conta fora do diff (morto por classe da onda)',
                OND.conta_fora_do_diff(comum, dict(base_m, aceite='A1.1'), novos))
    r.registrar('onda comum: aceite com tarefa que mexe em produção não conta fora do diff',
                not OND.conta_fora_do_diff(comum, dict(base_m, aceite='A1.2'), novos))
    r.registrar('onda comum: aceite só de testes, morto só por classe antiga, não conta',
                not OND.conta_fora_do_diff(comum, dict(base_m, aceite='A1.1', classes_que_falharam=['VelhoTest']), novos))
    r.registrar('onda comum: aceite só de testes, morto por erro, não conta',
                not OND.conta_fora_do_diff(comum, dict(base_m, aceite='A1.1', morto_por='erro'), novos))
    r.registrar('onda comum: aceite só de testes com spec .ts conta (classe no padrão do testar.mjs)',
                OND.conta_fora_do_diff(comum, {'repo': 'web', 'aceite': 'A1.3', 'morto_por': 'falha',
                                               'classes_que_falharam': ['AppShortcutSpec']},
                                       {'web': {'AppShortcutSpec'}}))
    r.registrar('fora do diff: falha da homônima antiga não conta pela classe nova da onda',
                not OND.conta_fora_do_diff(so, dict(base_m, classes_que_falharam=['x.velho.FooTest']), {'api': {'x.service.FooTest'}})
                and OND.conta_fora_do_diff(so, dict(base_m, classes_que_falharam=['x.service.FooTest']), {'api': {'x.service.FooTest'}}))
    r.registrar('classe Java alterada ganha o nome qualificado pelo caminho',
                OND._classe_java('src/test/java/x/service/FooTest.java') == 'x.service.FooTest'
                and OND._classe_java('src/test/FooTest.java') == 'FooTest')
    with tempfile.TemporaryDirectory(prefix='autoteste-flutter-') as repo_dart:
        C.git(repo_dart, 'init', '-q')
        C.git(repo_dart, 'config', 'user.name', 'Autoteste')
        C.git(repo_dart, 'config', 'user.email', 'autoteste@exemplo.invalid')
        C.git(repo_dart, 'config', 'core.hooksPath', os.devnull)
        C.git(repo_dart, 'commit', '-q', '--allow-empty', '-m', 'Criar base do autoteste Flutter')
        base_dart = C.git(repo_dart, 'rev-parse', 'HEAD').strip()
        casos_dart = {
            'test/sales_persistence_test.dart': "void main() { test('persistência', () {}); }",
            'test/ui/pdv_ux_regression_test.dart': "void main() { testWidgets('foco', (tester) async {}); }",
            'test/apoio_test.dart': 'int auxiliar() => 1;',
            'lib/fora_do_teste_test.dart': "void main() { test('fora da pasta de testes', () {}); }",
        }
        for rel, texto in casos_dart.items():
            caminho = os.path.join(repo_dart, rel)
            os.makedirs(os.path.dirname(caminho), exist_ok=True)
            with open(caminho, 'w', encoding='utf-8') as fh:
                fh.write(texto + '\n')
        antes_do_commit = OND._testes_alterados(repo_dart, base_dart)
        C.git(repo_dart, 'add', '.')
        C.git(repo_dart, 'commit', '-q', '-m', 'Acrescentar casos Dart ao autoteste')
        head_dart = C.git(repo_dart, 'rev-parse', 'HEAD').strip()
        alterados_dart = OND._testes_alterados(repo_dart, base_dart, head_dart)
        esperadas_dart = {'SalesPersistenceTest', 'PdvUxRegressionTest'}
        r.registrar('Flutter: reconhece classes Dart de test e testWidgets no diff, inclusive de um commit',
                    antes_do_commit == alterados_dart == esperadas_dart,
                    str((antes_do_commit, alterados_dart)))
        onda_dart = {'so_testes': False, 'tarefas': {'T1.1': _t('A1.1', 'test/sales_persistence_test.dart')}}
        morto_dart = {'repo': 'pdv', 'aceite': 'A1.1', 'morto_por': 'falha',
                      'classes_que_falharam': ['SalesPersistenceTest']}
        r.registrar('Flutter: asserção em teste Dart alterado conta em aceite só de testes; erro não conta',
                    OND.conta_fora_do_diff(onda_dart, morto_dart, {'pdv': alterados_dart})
                    and not OND.conta_fora_do_diff(onda_dart, dict(morto_dart, morto_por='erro'),
                                                   {'pdv': alterados_dart}))
    r.registrar('onda comum: aceite sem tarefa não conta fora do diff',
                not OND.conta_fora_do_diff(comum, dict(base_m, aceite='A1.9'), novos))
    import mutantes as MUT
    d_l = tempfile.mkdtemp(prefix='autoteste-loc-')
    try:
        arq_l = os.path.join(d_l, 'X.java')
        with open(arq_l, 'w') as fh:
            fh.write('a\nreturn qtd > 10;\nb\nif (x > 1) y();\nif (z > 1) w();\n')
        r.registrar('reaplicar: acha o trecho na linha original, na única linha que o tem, ou diz que sumiu',
                    MUT.localizar(arq_l, 'qtd > 10', 2) == (2, 'ok') and MUT.localizar(arq_l, 'qtd > 10', 9) == (2, 'ok')
                    and MUT.localizar(arq_l, 'qtd >= 10', 2) == (None, 'codigo_removido')
                    and MUT.localizar(arq_l, '> 1)', 1) == ([4, 5], 'ambiguo'))
        import argparse as _ap
        os.makedirs(os.path.join(d_l, 'proj'))
        C.salvar_estado(os.path.join(d_l, 'proj'), dict(C.estado_vazio(), sessoes_mutacao=[
            {'id': 'S9', 'repo': 'api', 'onda': '1', 'tipo': 'autor', 'autoconferencia': 'AC1', 'mutantes': []}]))
        e_ = C.carregar_estado(os.path.join(d_l, 'proj'))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            MUT._registrar_removido(os.path.join(d_l, 'proj'), e_['sessoes_mutacao'][0],
                                    _ap.Namespace(reaplica='M7', aceite='A1.2', arquivo='X.java', de='qtd >= 10', para='qtd > 10'))
        m_ = C.carregar_estado(os.path.join(d_l, 'proj'))['sessoes_mutacao'][0]['mutantes']
        r.registrar('reaplicar: trecho que sumiu do código fica registrado como codigo_removido',
                    len(m_) == 1 and m_[0]['resultado'] == 'codigo_removido' and m_[0]['reaplica'] == 'M7', buf.getvalue())
    finally:
        shutil.rmtree(d_l, ignore_errors=True)
    d_h = tempfile.mkdtemp(prefix='autoteste-heranca-')
    try:
        g = lambda *a_: subprocess.run(['git', '-C', d_h] + list(a_), check=True, capture_output=True)
        g('init', '-q'); g('config', 'user.email', 'a@b'); g('config', 'user.name', 'a'); g('config', 'core.hooksPath', os.devnull)
        os.makedirs(os.path.join(d_h, 'src', 'test', 'java', 'x'))
        with open(os.path.join(d_h, 'Calc.java'), 'w') as fh:
            fh.write('a\nreturn qtd > 10;\n')
        with open(os.path.join(d_h, 'src', 'test', 'java', 'x', 'CalcTest.java'), 'w') as fh:
            fh.write('// @Test\n')
        g('add', '.'); g('commit', '-q', '-m', 'base')
        est_h = {'repos': {'api': {'caminho': d_h}}}
        m_h = {'repo': 'api', 'resultado': 'morto', 'arquivo': 'Calc.java', 'linha': 2, 'de': 'qtd > 10',
               'sha_arquivo': C.sha1_arquivo(os.path.join(d_h, 'Calc.java')),
               'sha_testes': {f: C.sha1_arquivo(os.path.join(d_h, f)) for f in MUT.arquivos_de_classe(d_h, 'x.CalcTest')}}
        ok_igual = MUT.herdavel(est_h, m_h)
        sem_sha = MUT.herdavel(est_h, dict(m_h, sha_arquivo=None))
        sobrev = MUT.herdavel(est_h, dict(m_h, resultado='sobrevivente'))
        with open(os.path.join(d_h, 'src', 'test', 'java', 'x', 'CalcTest.java'), 'a') as fh:
            fh.write('// mudou\n')
        teste_mudou = MUT.herdavel(est_h, m_h)
        g('checkout', '--', '.')
        with open(os.path.join(d_h, 'Calc.java'), 'a') as fh:
            fh.write('\n')
        codigo_mudou = MUT.herdavel(est_h, m_h)
        r.registrar('herança: morto com arquivo e teste iguais herda; arquivo ou teste mudado, sem sha ou sobrevivente não',
                    ok_igual and not teste_mudou and not codigo_mudou and not sem_sha and not sobrev
                    and m_h['sha_testes'] and list(m_h['sha_testes']) == ['src/test/java/x/CalcTest.java'],
                    str((ok_igual, teste_mudou, codigo_mudou, sem_sha, sobrev, m_h['sha_testes'])))
    finally:
        shutil.rmtree(d_h, ignore_errors=True)
    import revisao as RVT
    r.registrar('spec JS/TS: nome de classe no padrão do testar.mjs',
                OND.classe_de_spec('p/buttons/src/app-shortcut.spec.ts') == 'AppShortcutSpec'
                and OND.classe_de_spec('core/theme.service.spec.ts') == 'ThemeServiceSpec'
                and OND.classe_de_spec('x/cpf-cnpj.test.js') == 'CpfCnpjTest'
                and OND.classe_de_spec('x/data-grid.ts') is None and OND.classe_de_spec('x/FooTest.java') is None)
    d = tempfile.mkdtemp(prefix='autoteste-spec-')
    try:
        g = lambda *a: subprocess.run(['git', '-C', d] + list(a), check=True, capture_output=True)
        g('init', '-q'); g('config', 'user.email', 'a@b'); g('config', 'user.name', 'a')
        g('config', 'core.hooksPath', os.devnull)
        os.makedirs(os.path.join(d, 'src'))
        with open(os.path.join(d, 'src', 'velho.spec.ts'), 'w') as fh:
            fh.write("it('a', () => {});\n")
        g('add', '.'); g('commit', '-q', '-m', 'base')
        base_git = subprocess.run(['git', '-C', d, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        with open(os.path.join(d, 'src', 'data-grid.spec.ts'), 'w') as fh:
            fh.write("describe('x', () => { it.each([1])('a', () => {}); });\n")
        with open(os.path.join(d, 'src', 'vazio.spec.ts'), 'w') as fh:
            fh.write('export const x = 1;\n')
        with open(os.path.join(d, 'src', 'data-grid.ts'), 'w') as fh:
            fh.write("it('nao e teste', () => {});\n")
        r.registrar('classes alteradas: spec .ts novo com caso entra; sem caso, produção e velho não',
                    OND._testes_alterados(d, base_git) == {'DataGridSpec'}, str(OND._testes_alterados(d, base_git)))
        with open(os.path.join(d, 'src', 'velho.spec.ts'), 'w') as fh:
            fh.write("// it('a', () => {});\nit.skip('b', () => {});\n")
        rel_js = C.Relatorio('x')
        OND._integridade_testes(d, base_git, rel_js, 'web')
        txt = ' | '.join(rel_js.erros)
        r.registrar('integridade JS: it( comentado e it.skip novos são pegos',
                    'teste comentado' in txt and 'teste desligado' in txt, txt)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    r.registrar('comando: seleção vazia recusada (nunca a suíte inteira por engano)',
                _levanta(lambda: T.montar_comando({'teste': 'mvn test -Dtest={classes}'}, [], False, False)))
    r.registrar('comando: --suite-inteira remove o -Dtest',
                T.montar_comando({'teste': 'mvn -o test -Dtest={classes} -X'}, [], False, True) == 'mvn -o test -X')
    casos = [('package.json', ['package.json'], True), ('projects/x/package.json', ['package.json'], False),
             ('src/app/a/b.ts', ['src/app/'], True), ('src/app2/b.ts', ['src/app'], False),
             ('src/a/b.ts', ['src/*'], False), ('src/b.ts', ['src/*'], True), ('src/a/b.ts', ['src/**'], True),
             ('core/src/x.spec.ts', ['core/src/*.spec.ts'], True), ('core/src/a/x.spec.ts', ['core/src/*.spec.ts'], False)]
    errados = [c for c in casos if C.casa_padrao(c[0], c[1]) != c[2]]
    r.registrar('Onde: nome solto é a raiz, * não atravessa pasta, ** atravessa', not errados, str(errados))
    t, achou = C.trocar_bloco('a\n<!-- gerado:x:inicio -->\nvelho\n<!-- gerado:x:fim -->\nb', 'x', 'novo')
    r.registrar('bloco gerado: troca só o miolo', achou and 'novo' in t and 'velho' not in t and t.endswith('b'))
    r.registrar('classe executada é a do relatório, não a pedida',
                T.classes_executadas([{'classes': ['FantasmaTest'], 'por_classe': {'CalcTest': {}}}]) == {'CalcTest'})
    cab_rot = '| Passo | Esperado | Obtido | Evidência | Aceite |\n|---|---|---|---|---|\n'
    r.registrar('roteiro: Obtido "pendente" é recusado',
                'não executado' in (T.conferir_roteiro(cab_rot + '| 1 | abre | pendente | evidencias/x.txt | A1.1 |\n') or ''))
    r.registrar('roteiro: passo sem Obtido é recusado',
                'sem Obtido' in (T.conferir_roteiro(cab_rot + '| 1 | abre | | evidencias/x.txt | A1.1 |\n') or ''))
    base = 'x\n<!-- gerado:decisoes:inicio -->\n| D1 | a |\n<!-- gerado:decisoes:fim -->\n- [ ] A1.1 y\n- **Commits:** `abc`\n'
    outro = base.replace('| D1 | a |', '| D1 | a |\n| D2 | b |').replace('[ ]', '[x]').replace('`abc`', '`abc`, `def`')
    r.registrar('selo do plano: ignora decisões, [x] e Commits; pega o resto',
                C.hash_plano(base) == C.hash_plano(outro) and C.hash_plano(base) != C.hash_plano(base.replace(' y', ' z')))
    _checar_concorrencia(r, C)
    _checar_fingerprint(r, C)
    _checar_timeout(r, C)
    _checar_padrao(r, C)
    import revisao as RV_
    r.registrar('revisão: asserção tautológica não vale como prova do aceite',
                all(RV_.trecho_tautologico(t) for t in ('assertTrue(true);', 'assertEquals(1, 1);',
                                                        'assertEquals(esperado, esperado);', 'expect(true).toBe(true);',
                                                        'assert True', 'assertNotNull("x");')))
    r.registrar('revisão: asserção de verdade não é tautologia (valor, chamada, coleção, referência)',
                not any(RV_.trecho_tautologico(t) for t in ('assertEquals(90, desconto(100, true));', 'assertTrue(grande(11));',
                                                            'expect(l.paginas()).toBe(3);', 'assertNotNull(resultado);',
                                                            'assertEquals(Arrays.asList(null, null), gravados);')))


def _checar_padrao(r, C):
    """Gate de padrão (padrao.py): EOL preservado, colunas, comentário e import, só nas linhas
    adicionadas. Repositório de teste com core.autocrlf=false: o índice guarda o que se escreve."""
    import padrao as PD
    d = tempfile.mkdtemp(prefix='autoteste-padrao-')
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    try:
        def g(*a):
            return subprocess.run(['git', '-C', d] + list(a), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, env=env).stdout.decode('utf-8', 'replace')

        def w(rel, dados):
            caminho = os.path.join(d, rel)
            os.makedirs(os.path.dirname(caminho), exist_ok=True)
            with open(caminho, 'wb') as fh:
                fh.write(dados)

        def volta():
            g('reset', '-q', '--hard')
            g('clean', '-qfd')

        def ver(padrao=None, desp=None):
            g('add', '-A')
            rel = C.Relatorio()
            usadas = PD.do_indice(d, padrao or PD.PRESETS['maven'], desp or {}, rel)
            return rel, usadas

        def tem(msgs, trecho):
            return any(trecho in m for m in msgs)

        longa = b'// ' + b'x' * 130 + b'\n'
        for a in (('init', '-q'), ('config', 'user.name', 'x'), ('config', 'user.email', 'x@x.invalid'),
                  ('config', 'core.autocrlf', 'false'), ('config', 'core.hooksPath', os.devnull)):
            g(*a)
        w('pages/crlf.html', b'a\r\nb\r\n')
        w('pages/lf.html', b'a\nb\n')
        w('pages/misto.html', b'a\r\nb\n')
        w('src/A.java', b'class A {\n}\n' + longa)
        w('novo/s1.html', b'a\r\n')
        w('novo/s2.html', b'a\r\n')
        w('novo/s3.html', b'a\n')
        w('sozinho/x.txt', b'a\n')
        g('add', '-A')
        g('commit', '-q', '-m', 'base')

        w('pages/crlf.html', b'a\r\nb\r\nc\n')
        rel, _ = ver()
        r.registrar('padrão/eol: linha LF acrescentada em arquivo CRLF é recusada',
                    tem(rel.erros, '(eol)') and tem(rel.erros, 'já tem CRLF'), str(rel.erros))
        volta()
        w('pages/lf.html', b'a\nb\nc\r\n')
        rel, _ = ver()
        r.registrar('padrão/eol: linha CRLF acrescentada em arquivo LF é recusada', tem(rel.erros, '(eol)'), str(rel.erros))
        volta()
        w('pages/crlf.html', b'a\r\nb\r\nc\r\n')
        rel, _ = ver()
        r.registrar('padrão/eol: linha CRLF em arquivo CRLF passa', not rel.erros, str(rel.erros))
        volta()
        w('pages/crlf.html', b'a\r\nb\r\nultima')
        rel, _ = ver()
        r.registrar('padrão/eol: última linha sem quebra ("\\ No newline") não conta como LF', not rel.erros, str(rel.erros))
        volta()
        bruto = (b'diff --git a/x.java b/x.java\n--- a/x.java\n+++ b/x.java\n@@ -3 +3 @@\n-a\n+b\r\n'
                 b'@@ -9 +9 @@\n-velha\n\\ No newline at end of file\n+nova\r\n'
                 b'\\ No newline at end of file\n')
        linhas = PD.ler_diff(bruto)[0]['linhas']
        r.registrar('padrão/eol: "\\ No newline" depois de linha removida não marca a linha acrescentada anterior; '
                    'depois de acrescentada, marca',
                    [x[2] for x in linhas] == [False, True], str(linhas))
        w('pages/misto.html', b'a\r\nb\nc\n')
        rel, _ = ver()
        r.registrar('padrão/eol: arquivo de EOL misto pede decisão', tem(rel.erros, 'EOL misto'), str(rel.erros))
        rel, usadas = ver(desp={'eol': 'D1'})
        r.registrar('padrão/eol: a dispensa por regra libera e é devolvida para registro',
                    not rel.erros and usadas == {'eol': {'decisao': 'D1', 'arquivos': ['pages/misto.html']}},
                    str(rel.erros) + str(usadas))
        volta()
        w('src/A.java', b'class A {\n}\n' + longa + longa)
        w('src/B.java', longa)
        onda_ = {'padrao_dispensado': [{'regra': 'colunas', 'decisao': 'D1', 'arquivos': ['src/A.java'], 'repo': 'api'}]}
        rel, usadas = ver(desp=PD.dispensadas_da_onda(onda_, repo='api'))
        r.registrar('padrão/dispensa: no fechamento, a dispensa de um commit vale só no arquivo em que foi usada',
                    tem(rel.erros, 'src/B.java') and not tem(rel.erros, 'src/A.java')
                    and usadas == {'colunas': {'decisao': 'D1', 'arquivos': ['src/A.java']}}, str(rel.erros) + str(usadas))
        rel, _ = ver(desp=PD.dispensadas_da_onda(onda_, repo='web'))
        r.registrar('padrão/dispensa: a dispensa de um repositório não vale noutro',
                    tem(rel.erros, 'src/A.java'), str(rel.erros))
        rel, _ = ver(desp=PD.dispensadas_da_onda({'padrao_dispensado': [{'regra': 'colunas', 'decisao': 'D1'}]}))
        r.registrar('padrão/dispensa: registro anterior, sem arquivos, vale para a regra inteira',
                    not tem(rel.erros, '(colunas)'), str(rel.erros))
        volta()
        w('novo/n.html', b'x\n')
        rel, _ = ver()
        r.registrar('padrão/eol: arquivo novo segue a maioria dos irmãos (CRLF) e LF é recusado',
                    tem(rel.erros, 'a maioria dos arquivos .html da pasta tem CRLF'), str(rel.erros))
        volta()
        w('novo/n.html', b'x\r\n')
        rel, _ = ver()
        r.registrar('padrão/eol: arquivo novo em CRLF na pasta de maioria CRLF passa', not rel.erros, str(rel.erros))
        volta()
        w('vazia/y.txt', b'x\r\n')
        rel, _ = ver()
        r.registrar('padrão/eol: arquivo novo sem maioria de irmãos só avisa',
                    not rel.erros and tem(rel.avisos, 'maioria'), str(rel.erros) + str(rel.avisos))
        volta()

        w('src/A.java', b'class A {\n}\n' + longa + b'// ok\n')
        rel, _ = ver()
        r.registrar('padrão/colunas: linha antiga longa não é da tarefa', not tem(rel.erros, '(colunas)'), str(rel.erros))
        volta()
        w('src/A.java', b'class A {\n}\n' + longa + longa)
        rel, _ = ver()
        r.registrar('padrão/colunas: linha adicionada acima de 120 é recusada',
                    tem(rel.erros, '(colunas)') and tem(rel.erros, 'acima de 120'), str(rel.erros))
        volta()
        w('src/grande.xml', b'<a>' + b'x' * 130 + b'</a>\n')
        rel, _ = ver()
        r.registrar('padrão/colunas: extensão fora do preset não é conferida', not tem(rel.erros, '(colunas)'), str(rel.erros))
        volta()
        w('pages/lf.html', b'a\nb\n<p>' + b'x' * 130 + b'</p>\n')
        rel, _ = ver()
        r.registrar('padrão/colunas: HTML fica fora do limite (o legado já passa de 120 em dezenas de linhas)',
                    not tem(rel.erros, '(colunas)'), str(rel.erros))
        volta()

        w('src/A.java', b'class A {\n}\n' + longa + b'// TODO ajustar\n')
        rel, _ = ver()
        r.registrar('padrão/comentário: TODO em comentário é recusado', tem(rel.erros, 'TODO em comentário'), str(rel.erros))
        volta()
        w('src/A.java', b'class A {\n}\n' + longa + b'// CPF no formato XXX.XXX.XXX-XX\n')
        rel, _ = ver()
        r.registrar('padrão/comentário: XXX de máscara em comentário não é TODO', not tem(rel.erros, '(comentario)'), str(rel.erros))
        volta()
        w('src/A.java', b'class A {\n}\n' + longa + b'String s = "TODOS os itens";\n')
        rel, _ = ver()
        r.registrar('padrão/comentário: TODOS em texto de negócio não é TODO', not tem(rel.erros, '(comentario)'), str(rel.erros))
        volta()
        w('src/A.java', b'class A {\n}\n' + longa + b'// criado por JVP em outubro\n')
        rel, _ = ver()
        r.registrar('padrão/comentário: comentário sobre a própria mudança só avisa',
                    not rel.erros and tem(rel.avisos, 'própria mudança'), str(rel.erros) + str(rel.avisos))
        volta()

        w('src/A.java', b'import java.util.List;\nimport java.util.Map;\nclass A {\n    List<String> x;\n}\n' + longa)
        rel, _ = ver()
        r.registrar('padrão/import: import sem uso avisa e o usado não',
                    not rel.erros and tem(rel.avisos, 'import sem uso: Map') and not tem(rel.avisos, 'sem uso: List'),
                    str(rel.erros) + str(rel.avisos))
        volta()
        w('src/x.ts', b"import { a, b as c } from './m';\nconsole.log(a);\n")
        rel, _ = ver(PD.PRESETS['angular'])
        r.registrar('padrão/import: TS usa o nome local do "as"',
                    tem(rel.avisos, 'sem uso: c') and not tem(rel.avisos, 'sem uso: a') and not tem(rel.avisos, 'sem uso: b'),
                    str(rel.avisos))
        volta()

        estado = {'decisoes': [{'id': 'D1', 'fonte': 'usuario', 'para': 'sem-padrao'}, {'id': 'D2', 'fonte': 'analise'}]}
        rel = C.Relatorio()
        ok = PD.dispensas(estado, ['eol=D1', 'colunas=D1'], rel)
        r.registrar('padrão/dispensa: regra=D<n> com decisão do usuário vale', ok == {'eol': 'D1', 'colunas': 'D1'} and not rel.erros,
                    str(ok) + str(rel.erros))
        rel = C.Relatorio()
        PD.dispensas(estado, ['xyz=D1', 'eol', 'eol=D2', 'eol=D9'], rel)
        r.registrar('padrão/dispensa: regra desconhecida, sem decisão, decisão de outra fonte e inexistente são recusadas',
                    len(rel.erros) == 4, str(rel.erros))
        mv = PD.PRESETS['maven']
        r.registrar('padrão/config: ligar o preset pela primeira vez não pede decisão',
                    PD.configurar(None, 'maven', None, None, None)[1] == [])
        r.registrar('padrão/config: desligar regra, subir o limite e trocar o lint pedem decisão; baixar o limite não',
                    PD.configurar(mv, None, 'colunas', None, None)[1] != []
                    and PD.configurar(mv, None, None, 200, None)[1] != []
                    and PD.configurar(mv, None, None, None, 'true')[1] != []
                    and PD.configurar(mv, None, None, 100, None)[1] == [])
        r.registrar('padrão/config: `--padrao nenhum` num repositório com padrão pede decisão',
                    PD.configurar(mv, 'nenhum', None, None, None)[1] != [])
        r.registrar('padrão/config: `--padrao-colunas 0` desliga o limite e pede decisão',
                    PD.configurar(mv, None, None, 0, None)[1] != [])
        sem_col = PD.configurar(mv, None, 'colunas', None, None)[0]
        r.registrar('padrão/config: religar o limite desligado (preset ou `--padrao-colunas 120`) não pede decisão',
                    PD.configurar(sem_col, 'maven', None, None, None)[1] == []
                    and PD.configurar(sem_col, None, None, 120, None)[1] == [])
        try:
            PD.configurar(mv, None, None, -1, None)
            negativo = False
        except SystemExit as e:
            negativo = 'positivo' in str(e)
        r.registrar('padrão/config: limite de colunas negativo é recusado', negativo)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _checar_fingerprint(r, C):
    """Identidade por conteúdo: commit sem mudança não vence evidência; exclusões; evidência legada."""
    d = tempfile.mkdtemp(prefix='autoteste-fp-')
    try:
        def g(*a):
            subprocess.run(['git', '-C', d] + list(a), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        g('init', '-q')
        g('config', 'user.name', 'x'); g('config', 'user.email', 'x@x.invalid'); g('config', 'core.hooksPath', os.devnull)
        with open(os.path.join(d, 'a.txt'), 'w') as fh:
            fh.write('um\n')
        g('add', '-A'); g('commit', '-q', '-m', 'base')
        with open(os.path.join(d, 'a.txt'), 'w') as fh:
            fh.write('dois\n')
        sujo = C.fingerprint(d)
        g('add', '-A'); g('commit', '-q', '-m', 'mesmo conteúdo')
        limpo = C.fingerprint(d)
        r.registrar('fingerprint: commitar sem mudar conteúdo mantém a identidade',
                    C.mesmo_fp(sujo, limpo) and sujo['head'] != limpo['head'], str((sujo, limpo)))
        os.makedirs(os.path.join(d, '.playwright-mcp'))
        with open(os.path.join(d, '.playwright-mcp', 'snap.yml'), 'w') as fh:
            fh.write('x\n')
        r.registrar('fingerprint: .playwright-mcp/ não muda a identidade', C.mesmo_fp(limpo, C.fingerprint(d)))
        with open(os.path.join(d, 'novo.txt'), 'w') as fh:
            fh.write('n\n')
        com_novo = C.fingerprint(d)
        r.registrar('fingerprint: arquivo não rastreado muda a identidade', not C.mesmo_fp(limpo, com_novo))
        os.remove(os.path.join(d, 'novo.txt'))
        os.remove(os.path.join(d, 'a.txt'))
        r.registrar('fingerprint: arquivo apagado muda a identidade', not C.mesmo_fp(limpo, C.fingerprint(d)))
        g('checkout', '--', 'a.txt')
        shutil.rmtree(os.path.join(d, '.playwright-mcp'))  # o formato antigo contava esta pasta
        legado = {k: limpo[k] for k in ('head', 'diff', 'nao_rastreados')}
        legado['assinatura'] = limpo['assinatura_v1']
        r.registrar('fingerprint: evidência gravada no formato antigo ainda se compara',
                    C.mesmo_fp(legado, C.fingerprint(d)))
        r.registrar('fingerprint: formato antigo de outro código não casa', not C.mesmo_fp(legado, sujo))
        outra = C.fingerprint(d, excluir=('.playwright-mcp', 'docs'))
        r.registrar('fingerprint: lista de exclusão diferente cai na comparação antiga',
                    C.mesmo_fp(outra, limpo) and outra['excluir'] != limpo['excluir'])
        r.registrar('fingerprint: assinatura tem 12 hex (casa a linha Código: do roteiro)',
                    re.fullmatch(r'[0-9a-f]{12}', limpo['assinatura']) is not None)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    _checar_fingerprint_crlf(r, C)


def _checar_fingerprint_crlf(r, C):
    """Arquivo guardado em CRLF num repo com autocrlf=input (ex.: WebContent/pages): o hash com
    filtros normalizava o alterado e não staged para LF, e o mesmo conteúdo mudava de identidade no
    commit feito com -c core.autocrlf=false."""
    d = tempfile.mkdtemp(prefix='autoteste-fp-crlf-')
    try:
        def g(*a):
            subprocess.run(['git', '-C', d] + list(a), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        g('init', '-q')
        g('config', 'user.name', 'x'); g('config', 'user.email', 'x@x.invalid'); g('config', 'core.hooksPath', os.devnull)
        g('config', 'core.autocrlf', 'input')
        caminho = os.path.join(d, 'tela.html')
        with open(caminho, 'wb') as fh:
            fh.write(b'um\r\ndois\r\n')
        g('-c', 'core.autocrlf=false', 'add', '-A'); g('commit', '-q', '-m', 'base')
        with open(caminho, 'wb') as fh:
            fh.write(b'um\r\ntres\r\n')
        sujo = C.fingerprint(d)
        g('-c', 'core.autocrlf=false', 'add', '-A'); g('commit', '-q', '-m', 'mesmo conteúdo')
        limpo = C.fingerprint(d)
        r.registrar('fingerprint: arquivo em CRLF no índice mantém a identidade no commit (autocrlf=input)',
                    C.mesmo_fp(sujo, limpo) and sujo['head'] != limpo['head'], str((sujo, limpo)))
        with open(caminho, 'wb') as fh:
            fh.write(b'um\ntres\n')
        r.registrar('fingerprint: trocar o fim de linha de arquivo em CRLF muda a identidade',
                    not C.mesmo_fp(limpo, C.fingerprint(d)))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _checar_timeout(r, C):
    d = tempfile.mkdtemp(prefix='autoteste-timeout-')
    try:
        marca = os.path.join(d, 'filho.pid')
        t0 = time.time()
        filho = os.path.join(d, 'filho.py')
        pai = os.path.join(d, 'pai.py')
        with open(filho, 'w', encoding='utf-8') as f:
            f.write("import os,time; open(%r,'w').write(str(os.getpid())); time.sleep(600)" % marca)
        with open(pai, 'w', encoding='utf-8') as f:
            f.write("import subprocess,sys; subprocess.run([sys.executable, %r])" % filho)
        codigo, saida = C.rodar(subprocess.list2cmdline([sys.executable, pai]), d,
                                os.path.join(d, 'log.txt'), timeout=2)
        pid = int(open(marca).read().strip())
        if os.name == 'nt':
            out = subprocess.check_output(['tasklist', '/FI', 'PID eq %d' % pid, '/FO', 'CSV']).decode(errors='replace')
            vivo = ('"%d"' % pid) in out
        else:
            try:
                os.kill(pid, 0); vivo = True
            except ProcessLookupError:
                vivo = False
        r.registrar('timeout: exit 124 e nenhum filho órfão (o grupo inteiro é encerrado)',
                    codigo == 124 and not vivo and time.time() - t0 < 30 and 'grupo de processos' in saida,
                    'exit=%s vivo=%s' % (codigo, vivo))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _checar_concorrencia(r, C):
    d = tempfile.mkdtemp(prefix='autoteste-conc-')
    try:
        # Oito processos, cada um com dez transações que leem, esperam e gravam: sem lock, IDs se
        # repetem e escritas somem.
        prog = ('import sys, time; sys.path.insert(0, %r); import comum as C\n'
                'for _ in range(10):\n'
                '    with C.transacao(%r) as e:\n'
                '        i = C.proximo_id(e, "E"); time.sleep(0.002); e["execucoes"].append({"id": i})\n') % (AQUI, d)
        procs = [subprocess.Popen([sys.executable, '-c', prog]) for _ in range(8)]
        codigos = [p.wait() for p in procs]
        e = C.carregar_estado(d)
        ids = [x['id'] for x in e['execucoes']]
        r.registrar('concorrência: 8 processos × 10 transações, sem perda e sem ID repetido',
                    codigos == [0] * 8 and len(ids) == 80 and len(set(ids)) == 80 and e['contadores']['E'] == 80,
                    str((codigos, len(ids), len(set(ids)))))
        velho = C.carregar_estado(d)
        novo = C.carregar_estado(d)
        novo['execucoes'].append({'id': 'X'})
        C.salvar_estado(d, novo)
        r.registrar('concorrência: gravar sobre leitura velha é recusado (guarda otimista)',
                    _levanta(lambda: C.salvar_estado(d, velho)))
        r.registrar('concorrência: nenhum temporário sobra na pasta',
                    not [f for f in os.listdir(d) if f.endswith('.tmp')], str(os.listdir(d)))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _levanta(fn):
    try:
        fn()
    except SystemExit:
        return True
    return False


def _preencher_rv(b, onda, veredito, linhas, lacunas='1. nenhuma'):
    rv = b.ler('revisao-onda-%s.md' % onda)
    rv = rv.replace('**<APROVADA | REPROVADA>**', '**%s**' % veredito)
    for aid, linha in linhas.items():
        rv = re.sub(r'\| %s \|[^\n]*' % re.escape(aid), lambda _m: linha, rv)
    rv = re.sub(r'(?s)(## Asserções rasas\n\n)<[^>]*>', r'\1CalcTest lida inteira: asserções sobre valor, nenhuma rasa.', rv)
    rv = re.sub(r'(?s)(## Testes sem aceite\n\n)<[^>]*>', r'\1nenhum: CalcTest lida inteira, todo teste serve a um aceite.', rv)
    rv = re.sub(r'(?s)(## Qualidade e riscos fora dos aceites\n\n)<[^>]*>', r'\1Calc.java lido inteiro: nada fora do pedido.', rv)
    rv = re.sub(r'(?s)(## Lacunas ranqueadas\n\n)<[^>]*>', lambda m_: m_.group(1) + lacunas, rv)
    rv = rv.replace('<o que esta revisão não cobre>', 'Não cobre arredondamento de centavos.')
    b.escrever('revisao-onda-%s.md' % onda, rv, no_repo=False)


def _preencher_consolidacao(b, onda):
    cons = b.ler('ONDA-%s-consolidacao.md' % onda)
    cons = cons.replace('<veredito da onda em uma frase: o que ficou entregue e o que falta>', 'Entregue com a prova pedida.')
    cons = cons.replace('<o que foi executado e deu certo, com número>', '- A%s.1 provado: testes verdes e mutantes mortos.' % onda)
    cons = cons.replace('<o que não foi executado, e por quê — "nada" só se for verdade>', 'nada')
    b.escrever('ONDA-%s-consolidacao.md' % onda, cons, no_repo=False)


def _projeto_com_onda1(b, legado=False, antes=None, trocas=()):
    """Projeto 999 configurado, plano aprovado, testes autorizados e onda 1 iniciada (consolidada).
    `legado`: o repositório já tem uma classe de teste que falha. `antes`: o que acontece no repositório
    logo antes do `iniciar-onda`."""
    preparar_repo(b, legado)
    b.escrever('analise-999-2026.md', ANALISE, no_repo=False)
    b.escrever('.documentacao.json', json.dumps({'branch': 'T999-JVP'}), no_repo=False)
    b.decisao_fixture()
    b.demanda('configurar', PROJ, '--repo', 'api', '--caminho', b.repo, '--perfil', 'generico',
              '--teste', 'python runner.py {classes}', '--build', 'python -m py_compile runner.py',
              '--decisao', 'D0')

    b.demanda('decisao', 'add', PROJ, '--texto', 'Desconto VIP de 10% sobre o valor.', '--fonte', 'usuario',
              '--citacao', 'Dez por cento, sobre o valor bruto')
    b.plano(trocas=trocas)
    b.demanda('validar-plano', PROJ)

    b.demanda('aprovar-plano', PROJ, '--citacao', 'Aprovado, pode iniciar a onda 1')
    b.decidir('Pode rodar as classes das tarefas e os mutantes sem perguntar', 'Testes autorizados.')
    c, o = b.demanda('decisao', 'add', PROJ, '--texto', 'Testes das tarefas autorizados.', '--fonte', 'usuario',
                     '--citacao', 'Pode rodar as classes das tarefas e os mutantes sem perguntar', '--autoriza', 'testes')
    c, o = b.demanda('revisao', 'arquitetura', PROJ, '--repo', 'api', '--etapa', 'preparacao',
                     '--revisor', 'Teste independente', '--veredito', 'APROVADA',
                     '--prova', 'R=AGENTS.md:1 A regra restringe o cálculo ao processo local.')
    if c:
        return c, o
    if antes:
        antes()
    return b.demanda('iniciar-onda', PROJ, '1')


def cenario_mutante_oraculo(r, b):
    """Mutante por oráculo (`--comando`): exige decisão, não prova aceite que tem teste, timeout não é morte e
    o scratch não pode mudar desde a rodada limpa."""
    import mutantes as M_
    r.registrar('mutante: timeout (exit 124) não é morte',
                M_._classificar('testes:CalcTest', 124, None, {1}) == 'invalido'
                and M_._classificar('comando:cmp', 124, None, {1}) == 'invalido')
    c, o = _projeto_com_onda1(b)
    r.registrar('oráculo: onda 1 inicia', c == 0, o)
    b.escrever('src/main/Calc.java', CALC)
    b.escrever('src/test/CalcTest.java', TESTE)
    b.git('add', '-A')
    b.demanda('testar', PROJ, '--repo', 'api', '--classes', 'CalcTest')
    b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: VIP e porte')
    b.demanda('revisao', 'iniciar', PROJ, '1')
    lv = b.linha_de('src/main/Calc.java', 'valor * 0.9')
    b.demanda('mutante', 'preparar', PROJ, '--repo', 'api')
    cmd = subprocess.list2cmdline([sys.executable, '-c',
        "import pathlib,sys; sys.exit(0 if 'valor * 0.9' in pathlib.Path(sys.argv[1]).read_text() else 1)"])
    cmd += ' "{scratch}/src/main/Calc.java"' 
    args = ['mutante', 'aplicar', PROJ, '--arquivo', 'src/main/Calc.java', '--linha', str(lv), '--de', '0.9',
            '--para', '0.8', '--aceite', 'A1.1', '--comando', cmd]
    c, o = b.demanda(*args)
    r.registrar('oráculo: --comando sem decisão é recusado (grep "mataria" qualquer mutante)',
                c != 0 and '--comando exige --decisao' in o, o)
    d = b.decidir('Pode usar a comparação Python como oráculo nesse mutante de teste', 'Oráculo do autoteste.', 'oraculo')
    c, o = b.demanda(*args, '--decisao', d)
    r.registrar('oráculo: com a decisão do usuário o mutante roda e morre', c == 0 and 'MORTO' in o, o)
    mut = [m for s_ in b.estado()['sessoes_mutacao'] for m in s_['mutantes']][-1]
    r.registrar('oráculo: o mutante guarda a causa e a decisão que o autorizou',
                mut.get('morto_por') == 'oraculo' and mut.get('oraculo_decisao') == d, str(mut))
    b.demanda('mutante', 'limpar', PROJ)
    c, o = b.demanda('fechar-onda', PROJ, '1', '--simular')
    r.registrar('oráculo: fechamento sem cota de mutantes',
                'nenhum mutante morto' not in o and 'Traceback' not in o, o)

    b.demanda('mutante', 'preparar', PROJ, '--repo', 'api')
    c, o = b.demanda('mutante', 'aplicar', PROJ, '--arquivo', 'src/main/Calc.java', '--linha', str(lv), '--de', '0.9',
                     '--para', '0.8', '--aceite', 'A1.1', '--testes', 'CalcTest')
    r.registrar('scratch: mutante por teste real roda e morre (rodada limpa registra o estado do scratch)',
                c == 0 and 'MORTO' in o, o)
    scratch = b.estado()['sessoes_mutacao'][-1]['scratch']
    with open(os.path.join(scratch, 'src', 'test', 'CalcTest.java'), 'a', encoding='utf-8') as fh:
        fh.write('\n# teste quebrado a mão no scratch\n')
    c, o = b.demanda('mutante', 'aplicar', PROJ, '--arquivo', 'src/main/Calc.java', '--linha', str(lv), '--de', '0.9',
                     '--para', '0.7', '--aceite', 'A1.1', '--testes', 'CalcTest')
    r.registrar('scratch: arquivo rastreado alterado depois da rodada limpa recusa o mutante seguinte',
                c != 0 and 'scratch mudou desde a rodada limpa' in o, o)


def cenario_padrao(r, b):
    """Gate de padrão pela CLI: `configurar --padrao`, commit recusado ou dispensado com decisão, `--lint`
    e o fechamento sobre o diff da onda inteira."""
    c, o = _projeto_com_onda1(b)
    r.registrar('padrão: onda 1 inicia', c == 0, o)
    b.git('config', 'core.autocrlf', 'false')
    base_cfg = ['configurar', PROJ, '--repo', 'api', '--caminho', b.repo]
    c, o = b.demanda(*base_cfg, '--padrao', 'maven')
    pad = b.estado()['repos']['api'].get('padrao') or {}
    r.registrar('padrão: configurar --padrao maven liga o gate sem decisão',
                c == 0 and pad.get('colunas') == 120 and pad.get('preset') == 'maven', o)
    c, o = b.demanda(*base_cfg, '--padrao-desligar', 'colunas')
    r.registrar('padrão: desligar uma regra sem decisão é recusado', c != 0 and 'decisão do usuário' in o, o)
    c, o = b.demanda(*base_cfg, '--lint', 'true')
    r.registrar('padrão: --lint sem decisão é recusado', c != 0 and 'decisão do usuário' in o, o)

    longa = '# ' + 'x' * 130 + '\n'
    b.escrever('src/test/CalcTest.java', TESTE)
    b.escrever('src/main/Calc.java', CALC + longa)
    b.git('add', '-A')
    b.demanda('testar', PROJ, '--repo', 'api', '--classes', 'CalcTest')
    c, o = b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: VIP e porte')
    r.registrar('padrão: commit com linha acima de 120 colunas é recusado', c != 0 and 'acima de 120' in o, o)
    c, o = b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: VIP e porte', '--sem-padrao', 'colunas=D99')
    r.registrar('padrão: --sem-padrao com decisão inexistente é recusado', c != 0 and 'D99' in o, o)
    d1 = b.decidir('Pode ignorar o limite de colunas nessa linha, é texto gerado', 'Dispensa do limite de colunas.', 'sem-padrao')
    c, o = b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: VIP e porte', '--sem-padrao', 'colunas=' + d1)
    r.registrar('padrão: --sem-padrao colunas=D<n> libera o commit e deixa o aviso', c == 0 and 'dispensado por' in o, o)
    disp = b.estado()['ondas']['1'].get('padrao_dispensado') or []
    r.registrar('padrão: a dispensa usada fica registrada na onda',
                len(disp) == 1 and disp[0]['regra'] == 'colunas' and disp[0]['decisao'] == d1
                and disp[0]['arquivos'] == ['src/main/Calc.java'] and disp[0]['repo'] == 'api', str(disp))

    b.demanda('revisao', 'arquitetura', PROJ, '--repo', 'api', '--etapa', 'uso',
              '--revisor', 'Teste independente', '--veredito', 'APROVADA',
              '--prova', 'R=src/main/Calc.java:1 O cálculo de desconto não tem acesso externo.')
    arq_eol = b.escrever('src/main/Calc.java', CALC + longa)
    # Bytes explícitos: não deixar o Windows transformar LF em CRLF nesta fixture.
    with open(arq_eol, 'wb') as fh:
        fh.write((CALC + longa + 'y = 1\r\n').encode('utf-8'))
    b.git('add', '-A')
    b.demanda('testar', PROJ, '--repo', 'api', '--classes', 'CalcTest')
    c, o = b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: CRLF')
    r.registrar('padrão: mistura LF e CRLF é recusada no commit', c != 0 and '(eol)' in o, o)

    b.escrever('src/main/Calc.java', CALC + longa + 'y = 1\n')
    b.git('add', '-A')
    b.demanda('testar', PROJ, '--repo', 'api', '--classes', 'CalcTest')
    d2 = b.decidir('Pode usar um lint que sempre falha, só para o teste', 'Lint de teste.', 'configurar')
    c, o = b.demanda(*base_cfg, '--lint', 'false', '--decisao', d2)
    r.registrar('padrão: --lint com decisão é gravado', c == 0 and b.estado()['repos']['api']['padrao'].get('lint') == 'false', o)
    c, o = b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: segundo')
    r.registrar('padrão: lint que falha recusa o commit', c != 0 and 'lint (false)' in o, o)
    b.escrever('solto.txt', 'fora do índice\n')
    c, o = b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: segundo')
    r.registrar('padrão: com lint, alteração fora do índice recusa o commit (o lint vê o working tree)',
                c != 0 and 'fora do índice' in o and 'saiu com' not in o, o)
    d3 = b.decidir('Pode pular o lint nesse commit', 'Dispensa do lint num commit.', 'sem-padrao')
    b.demanda('testar', PROJ, '--repo', 'api', '--classes', 'CalcTest')  # o arquivo solto entra no fingerprint
    c, o = b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: segundo', '--sem-padrao', 'lint=' + d3)
    disp = b.estado()['ondas']['1'].get('padrao_dispensado') or []
    r.registrar('padrão: --sem-padrao lint=D<n> pula o lint e fica registrado na onda',
                c == 0 and 'lint (false) dispensado' in o and any(x['regra'] == 'lint' for x in disp), o)
    os.remove(os.path.join(b.repo, 'solto.txt'))
    b.escrever('src/main/Calc.java', CALC + longa + 'y = 3\n')
    b.git('add', '-A')
    b.git('commit', '-q', '-m', 'Desconto: fora 1')
    h1 = b.git('rev-parse', 'HEAD').strip()
    b.escrever('src/main/Calc.java', CALC + longa + 'y = 4\n')
    b.git('add', '-A')
    b.git('commit', '-q', '-m', 'Desconto: fora 2')
    c, o = b.demanda('vincular', PROJ, '--tarefa', 'T1.1', '--hash', h1)
    r.registrar('padrão: com lint, vincular commit que não é o HEAD é recusado', c != 0 and 'não é o HEAD com a árvore' in o
                and 'lint (false)' in o, o)
    b.git('reset', '-q', '--hard', 'HEAD~2')
    b.escrever('src/main/Calc.java', CALC + longa + 'y = 2\n')
    b.git('add', '-A')
    b.demanda('testar', PROJ, '--repo', 'api', '--classes', 'CalcTest')
    c, o = b.demanda(*base_cfg, '--lint', '', '--decisao', d2)
    r.registrar('padrão: tirar o lint também é decisão, e o commit passa depois',
                c == 0 and not b.estado()['repos']['api']['padrao'].get('lint'), o)
    c, o = b.demanda('commit', PROJ, '--tarefa', 'T1.1', '-m', 'Desconto: segundo')
    r.registrar('padrão: sem o lint, o commit limpo passa', c == 0, o)

    b.escrever('src/main/Calc.java', CALC + longa + 'y = 1\n# TODO depois\n')
    b.git('add', '-A')
    b.git('commit', '-q', '-m', 'Desconto: TODO por fora')
    c, o = b.demanda('fechar-onda', PROJ, '1', '--simular')
    r.registrar('padrão: o fechamento acha o TODO que entrou por fora do script',
                any('ERRO' in ln and '(comentario)' in ln for ln in o.splitlines()), o)
    r.registrar('padrão: o fechamento respeita a dispensa de colunas registrada na onda',
                not any('ERRO' in ln and '(colunas)' in ln for ln in o.splitlines()), o)


ER_GRAFO = '''## Especificação de Requisitos

### Requisitos detalhados  <!-- 2 -->

#### Desconto  <!-- 2.1 -->

- O cliente VIP paga 90% do valor.  <!-- 2.1.1 -->
- Pedido com mais de 10 itens é grande.  <!-- 2.1.2 -->

[[PRINT: so-er.png]]
'''

ET_GRAFO = '''## Especificação Técnica

### Requisitos detalhados  <!-- 2 -->

#### Desconto  <!-- 2.1 -->

- `Calc.preco` aplica 0,9 ao VIP.  <!-- 2.1.1 -->

[[PRINT: desconto-tela.png]]
'''


def cenario_grafo(r, b):
    """O painel unificado e o grafo de rastreabilidade: nós e arestas de cada elo, uma lacuna plantada de cada tipo, o
    HTML autônomo com o JSON embutido, o layout em colunas, a privacidade, a regeneração pelo `reconciliar` e a
    degradação sem plano, sem ER e sem análise."""
    import comum as C_
    import grafo as G_
    c, o = _projeto_com_onda1(b)
    r.registrar('grafo: onda 1 inicia', c == 0, o)
    b.escrever('analise-999-2026.md', ANALISE.replace('## Pontos em aberto', '### FRETE\n\n**Funcional** (→ ER)\n- Frete grátis acima de 500.\n\n## Pontos em aberto', 1),
               no_repo=False)
    b.plano(trocas=(('(análise: DESCONTO #1).', '(análise: DESCONTO #1; ER 9.9; D1).'),
                    ('(análise: DESCONTO #2).\n', '(análise: DESCONTO #2).\n- [ ] A1.3 Aceite sem tarefa (análise: DESCONTO #2).\n'
                     '- [ ] A1.4 Aceite longo e sem tarefa, ' + 'com muita palavra ' * 30 + '(análise: DESCONTO #2).\n')))
    b.escrever('docx-fonte/ER.md', ER_GRAFO, no_repo=False)
    b.escrever('docx-fonte/ET.md', ET_GRAFO, no_repo=False)
    for png in ('desconto-tela.png', 'solto.png', 'so-er.png'):
        b.escrever('docx-fonte/prints/' + png, 'x', no_repo=False)
    antes = os.path.getmtime(os.path.join(b.proj, '.execucao.json'))
    c, o = b.demanda('grafo', PROJ, '--json')
    r.registrar('grafo --json sai com 0 e imprime JSON', c == 0 and o.lstrip().startswith('{'), o[:200])
    m = json.loads(o)
    nos = {n['id']: n for n in m['nodes']}
    arestas = {(e['de'], e['para'], e['rotulo']) for e in m['edges']}
    msgs = {(l['no'], l['msg']) for l in m['lacunas']}
    r.registrar('grafo: só leitura (o estado não foi regravado)', os.path.getmtime(os.path.join(b.proj, '.execucao.json')) == antes, '')
    for nome, aresta in (('onda→assunto', ('onda:1', 'assunto:desconto', 'origem')),
                         ('aceite→item', ('aceite:A1.1', 'item:desconto#1', 'cobre')),
                         ('aceite→decisão', ('aceite:A1.1', 'decisao:D1', 'decisão')),
                         ('tarefa→aceite', ('tarefa:T1.1', 'aceite:A1.2', 'cobre')),
                         ('assunto→ER', ('assunto:desconto', 'er:2.1', 'vira')),
                         ('assunto→ET', ('assunto:desconto', 'et:2.1', 'vira')),
                         ('título→requisito da ER', ('er:2.1', 'er_req:2.1.1', 'contém')),
                         ('ER↔ET pela coordenada', ('er_req:2.1.1', 'et_req:2.1.1', 'espelho')),
                         ('ET→esboço (requisito)', ('et_req:2.1.1', 'esboco:desconto-tela.png', 'mostra')),
                         ('ET→esboço (título, o visível por padrão)', ('et:2.1', 'esboco:desconto-tela.png', 'mostra')),
                         ('ER→esboço', ('er_req:2.1.2', 'esboco:so-er.png', 'mostra'))):
        r.registrar('grafo: aresta %s' % nome, aresta in arestas, str(sorted(arestas)[:5]))
    for nome, no, trecho in (('assunto sem onda', 'assunto:frete', 'assunto sem onda'),
                             ('item sem aceite', 'item:frete#1', 'item sem aceite'),
                             ('ER citada que não existe', 'aceite:A1.1', 'ER 9.9'),
                             ('aceite sem tarefa', 'aceite:A1.3', 'aceite sem tarefa'),
                             ('requisito da ER sem par na ET', 'er_req:2.1.2', 'sem par na ET'),
                             ('esboço sem PRINT na ET', 'esboco:solto.png', 'esboço sem [[PRINT]] na ET'),
                             ('esboço só na ER (o padrão é a ET)', 'esboco:so-er.png', 'só na ER'),
                             ('assunto sem #### na ER', 'assunto:frete', 'sem #### de mesmo nome na ER')):
        r.registrar('grafo: lacuna — %s' % nome, any(n == no and trecho in t for n, t in msgs), str(sorted(msgs)))
    r.registrar('grafo: esboço que está na ET não vira lacuna', not nos['esboco:desconto-tela.png']['lacunas'], '')
    r.registrar('grafo: o que está amarrado não vira lacuna',
                not nos['item:desconto#1']['lacunas'] and not any('sem tarefa' in x for x in nos['aceite:A1.2']['lacunas'])
                and ('aceite:A1.2', 'aceite de onda iniciada sem mutante, revisão OK nem roteiro') in msgs, str(nos['aceite:A1.2']['lacunas']))
    r.registrar('grafo: requisitos de ER/ET nascem recolhidos', {'er_req', 'et_req'} <= set(m['recolhidos']), str(m['recolhidos']))

    col = {t: next(n['c'] for n in m['nodes'] if n['tipo'] == t) for t in ('analise', 'assunto', 'onda', 'item', 'aceite', 'tarefa')}
    r.registrar('layout: o fio principal anda da esquerda para a direita (análise → assunto → onda → item → aceite → tarefa)',
                col['analise'] < col['assunto'] < col['onda'] < col['item'] < col['aceite'] < col['tarefa'], str(col))
    r.registrar('layout: todo nó tem coluna, subcoluna e y finitos',
                all(isinstance(n.get('c'), int) and isinstance(n.get('s'), int) and isinstance(n.get('y'), (int, float))
                    and n['y'] == n['y'] and abs(n['y']) < 1e6 for n in m['nodes']), '')
    cs = [x['c'] for x in m['colunas']]
    r.registrar('layout: colunas em ordem e sem buraco (só existe a que tem nó)',
                cs == sorted(set(cs)) and all(any(n['c'] == x['c'] for n in m['nodes']) for x in m['colunas']), str(cs))
    r.registrar('layout: cada coluna traz os tipos por faixa (a do aceite tem a decisão noutra faixa)',
                all(set(sum(x['faixas'].values(), [])) == set(x['tipos']) for x in m['colunas'])
                and any('aceite' in x['faixas'].get('0', []) and 'decisao' in x['faixas'].get('2', []) for x in m['colunas']),
                str([x['faixas'] for x in m['colunas']]))
    ys = {n['id']: n['y'] for n in m['nodes']}
    r.registrar('layout: a coluna segue a ordem do plano, não o baricentro (A1.1 < A1.2 < A1.3 < A1.4; T1.1 < T1.2)',
                ys['aceite:A1.1'] < ys['aceite:A1.2'] < ys['aceite:A1.3'] < ys['aceite:A1.4']
                and ('tarefa:T1.2' not in ys or ys['tarefa:T1.1'] < ys['tarefa:T1.2']), str([(k, v) for k, v in ys.items() if k.startswith('aceite')]))
    r.registrar('grafo: o texto do aceite vai inteiro (sem corte em 240/400)',
                len(nos['aceite:A1.4']['detalhe']) > 500 and not nos['aceite:A1.4']['detalhe'].endswith('…'), str(len(nos['aceite:A1.4']['detalhe'])))

    # o painel (uma página só): o grafo é uma aba
    c, o = b.demanda('pendencia', 'add', PROJ, '--onda', '1', '--origem', 'usuario', '--severidade', 'baixa',
                     '--texto', 'Texto com </script><b>x</b> e @@CARDS@@ no meio, para provar o escape da página')
    r.registrar('painel: pendência com texto hostil registrada', c == 0, o)
    c, o = b.demanda('grafo', PROJ)
    arq = os.path.join(b.proj, 'PAINEL-999-2026.html')
    html = b.ler('PAINEL-999-2026.html') if os.path.exists(arq) else ''
    r.registrar('painel: `grafo` grava o painel unificado (não existe mais GRAFO-*.html)',
                c == 0 and 'lacuna(s)' in o and 'aba Grafo' in o and not os.path.exists(os.path.join(b.proj, 'GRAFO-999-2026.html')), o)
    r.registrar('painel: todas as abas estão na página',
                all(('id="aba-%s"' % a) in html for a in ('geral', 'grafo', 'ondas', 'metricas', 'pendencias', 'repos')), '')
    mj = re.search(r'<script type="application/json" id="dados">(.*?)</script>', html, re.S)
    dados = json.loads(mj.group(1).replace('<\\/', '</')) if mj else {}
    r.registrar('painel: o JSON embutido é o modelo do grafo (mesmos nós e arestas)',
                len(dados.get('grafo', {}).get('nos', [])) == len(m['nodes']) + 1 and len(dados['grafo']['arestas']) >= len(m['edges']), '')
    r.registrar('painel: nenhuma URL externa, nenhum src/href remoto, nenhuma biblioteca',
                not re.search(r'(https?:)?//[a-z]', re.sub(r'<link rel="icon"[^>]*>', '', html)) and '<script src' not in html
                and '<link rel="stylesheet"' not in html, str(re.findall(r'(?:https?:)?//[a-z][^\s"\']*', html)[:3]))
    r.registrar('painel: lacunas com a mesma mensagem aparecem agrupadas na Visão geral (2× aceite sem tarefa)',
                '<summary>2× aceite sem tarefa</summary>' in html and 'grafo/aceite%3AA1.4' in html, '')
    r.registrar('painel: o JSON leva a onda em execução (o grafo abre focado nela) e os cards e lacunas levam data-no',
                dados.get('ativa') == '1' and 'data-no="onda:1"' in html and 'data-no="aceite:A1.4"' in html, str(dados.get('ativa')))
    r.registrar('painel: a cadeia realça sem caixa (não há #rastrear) e Isolar é um botão; o balão fica no body',
                'id="rastrear"' not in html and '<button type="button" id="isolar"' in html
                and re.search(r'</main>\s*<div id="dica"', html) is not None, '')
    r.registrar('painel: o texto da decisão aparece, a citação e a fala do usuário nunca',
                'Desconto VIP de 10%' in html and 'Dez por cento' not in html, '')
    r.registrar('painel: texto com </script> não fecha o bloco de dados e @@X@@ não é expandido de novo',
                '</script><b>' not in html and html.count('</script>') == 4 and 'e @@CARDS@@ no meio' in html
                and '@@CSS@@' not in html and '@@DADOS@@' not in html, str(html.count('</script>')))
    js = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'painel', 'painel.js')
    if shutil.which('node'):
        p = subprocess.run(['node', '--check', js], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        r.registrar('painel: o JavaScript passa no node --check', p.returncode == 0, p.stdout.decode('utf-8', 'replace'))
    else:
        r.registrar('painel: node não encontrado, o JavaScript não foi conferido (só o que o Python prova)', True, '')
    c, o = b.demanda('estado', 'reconciliar', PROJ)
    r.registrar('painel: o reconciliar mantém em dia o HTML (com o grafo)', 'painel HTML atualizado' in o, o)

    shutil.rmtree(os.path.join(b.proj, 'docx-fonte'))
    c, o = b.demanda('grafo', PROJ, '--json')
    m2 = json.loads(o) if c == 0 else {}
    r.registrar('grafo: sem ER/ET ainda sai (análise e plano)', c == 0 and m2.get('contagem', {}).get('assunto') == 2
                and not any(n['tipo'] in ('er', 'et') for n in m2['nodes']) and not any('ER' in l['msg'] and 'existe' in l['msg'] for l in m2['lacunas']), o[:300])
    os.remove(os.path.join(b.proj, 'PLANO-999-2026.md'))
    c, o = b.demanda('grafo', PROJ, '--json')
    m3 = json.loads(o) if c == 0 else {}
    r.registrar('grafo: sem plano ainda sai (só a análise, sem lacuna de plano)', c == 0 and 'onda' not in m3.get('contagem', {})
                and not any('sem onda' in l['msg'] for l in m3['lacunas']), o[:300])
    c, o = b.demanda('grafo', PROJ)
    r.registrar('painel: sem plano o painel ainda sai', c == 0 and os.path.exists(arq), o)
    os.remove(os.path.join(b.proj, 'analise-999-2026.md'))
    c, o = b.demanda('grafo', PROJ, '--json')
    m4 = json.loads(o) if c == 0 else {'nodes': [{'tipo': 'analise'}]}
    r.registrar('grafo: sem análise nem plano sai só com o que o estado tem (a pendência), sem exceção',
                c == 0 and {n['tipo'] for n in m4['nodes']} == {'pendencia'}, o[:300])



def main():
    import unittest
    import autoteste_windows
    import test_autonomia
    import test_arquitetura
    r = Resultado()
    escolhido = sys.argv[sys.argv.index('--cenario') + 1] if '--cenario' in sys.argv else None
    cenarios = (cenario_mutante_oraculo, cenario_padrao, cenario_grafo)
    if escolhido not in (None, 'unidades', 'autonomia') + tuple(fn.__name__ for fn in cenarios):
        raise SystemExit('cenário desconhecido: ' + escolhido)
    if escolhido in (None, 'unidades'):
        checar_unidades(r)
    for fn in cenarios:
        if escolhido in (None, fn.__name__):
            b = Ambiente()
            try:
                fn(r, b)
            finally:
                shutil.rmtree(b.base, ignore_errors=True)
    for mod in (autoteste_windows, test_autonomia, test_arquitetura):
        if escolhido in (None, 'autonomia'):
            resultado = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(mod))
            r.registrar(mod.__name__, resultado.wasSuccessful(), str(resultado))
    return r.resumo()


if __name__ == '__main__':
    raise SystemExit(main())
