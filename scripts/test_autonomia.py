"""Política e ciclo real em um Git descartável. Nenhum hook de conversa."""
import contextlib
import io
import os
import re
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace

import comum as C
import decisoes as D
import demanda
import plano
import politica as G

PLANO = """# Frete
```arquitetura
{"api":{"origem":"brownfield","areas":{".":{"responsabilidade":"Calcular valores","regras":{"R":"Cálculo local sem acesso à rede"}}}}}
```
## Escopo aprovado
- R1: Calcular frete.
- A1.1: Frete grátis acima do limite.
- A1.2: Frete normal abaixo do limite.
## Onda 1 — Frete
**Risco:** baixo
**Aceite**
- [x] A1.1
- [x] A1.2
#### T1.1 — Cálculo
- **Repo:** api
- **Onde:** frete.txt
- **Aceite:** A1.1
#### T1.2 — Limites
- **Repo:** api
- **Onde:** limite.txt
- **Aceite:** A1.2
"""


class Autonomia(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix='demanda-autonomia-')
        self.addCleanup(d.cleanup)
        self.pasta = d.name
        self.arq = Path(d.name, 'PLANO.md')
        self.p = self.plano(PLANO)
        self.e = C.estado_vazio()
        self.e['repos'] = {'api': {}}
        self.e['aprovacoes_plano'] = [{'id': 'AP1', 'escopo': G.escopo(self.p)}]
        self.fp = {'conteudo': 'codigo'}
        self.fps = {'api': self.fp}
        self.execucao = dict(id='E1', repo='api', tipo='teste', suite_inteira=True,
                             fingerprint=self.fp, ok=True)
        self.rv = dict(id='RV1', onda='1', tipo='subagente', integral=True, validada_em='hoje',
                       fingerprints=self.fps, veredito='APROVADA', escopo=G.escopo(self.p),
                       cobertura=G.cobertura(self.p))

    def plano(self, texto):
        self.arq.write_text(texto, encoding='utf8')
        return plano.Plano(str(self.arq))

    def chamar(self, *args, falha=False):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            try:
                code = demanda.main(list(args))
            except SystemExit as ex:
                code = ex.code
                print(ex)
        self.assertEqual(bool(code), falha, saida.getvalue())
        self.assertNotIn('Traceback', saida.getvalue())
        return saida.getvalue()

    def test_compatibilidade_por_copia(self):
        anterior = PLANO[PLANO.index('## Onda'):].replace('] A1.1', '] A1.1 Desconto original')
        copia = Path(self.pasta, 'copia.md')
        copia.write_text(anterior, encoding='utf8')
        self.e['aprovacoes_plano'] = [dict(id='AP1', copia='copia.md', hash=C.hash_plano(anterior))]
        p = self.plano(anterior.replace('Cálculo', 'Entrega em etapas'))
        self.assertIsNone(G.conferir(self.pasta, self.e, p))
        self.assertTrue(G.conferir(self.pasta, self.e, self.plano(anterior.replace('original', 'diferente'))))
        copia.write_text('outro conteúdo', encoding='utf8')
        self.assertTrue(G.conferir(self.pasta, self.e, p))

    def test_organizacao(self):
        p = self.plano(PLANO.replace('Onda 1', 'Onda 8').replace('Cálculo', 'Implementação'))
        self.assertEqual(p.tarefa('T1.1')['onda'], '8')
        self.assertIsNone(G.conferir(self.pasta, self.e, p, '8'))
        for novo in (PLANO.replace('acima', 'abaixo'), PLANO.replace('Calcular', 'Ignorar'),
                     PLANO.replace('- [x] A1.2', ''), PLANO.replace('A1.2:', 'A1.1:'),
                     PLANO.replace('- [x] A1.1', '- [x] A1.1 falso')):
            self.assertTrue(G.conferir(self.pasta, self.e, self.plano(novo)))

    def test_retomada_parcial_e_revogacao(self):
        p = self.plano(PLANO + PLANO[PLANO.index('## Onda'):].replace('Onda 1', 'Onda 2')
                       .replace('T1.', 'T2.').replace('A1.', 'A2.'))
        comum, ondas = C.selo_por_onda(p.texto)
        self.e['aprovacoes_plano'] = [dict(hash_comum=comum, hash_ondas={'1': ondas['1']})]
        for _ in range(2):
            self.assertIsNone(G.conferir(self.pasta, self.e, p, '1'))
            self.assertTrue(G.conferir(self.pasta, self.e, p, '2'))
            self.assertTrue(G.conferir(self.pasta, self.e, p))
        decisao = dict(id='D1', fonte='usuario', texto='Autorizo testes', fala={'em': 'antiga'},
                       para='testar', alvo='api')
        self.e['decisoes'] = [decisao]
        self.assertIsNone(D.exigir(self.e, 'D1', para='testar', alvo='api'))
        self.assertTrue(D.exigir(self.e, 'D1', para='testar', alvo='web'))
        decisao['revogada_por'] = 'D2'
        self.assertTrue(D.exigir(self.e, 'D1', para='testar'))

    def validar(self, oid=None, **kw):
        rel = C.Relatorio()
        res = G.validar_entrega(rel, self.e, self.p, self.fps, ['api'], SimpleNamespace(**kw), oid)
        return rel.erros, res

    def test_reuso_e_cobertura(self):
        self.e['execucoes'] = [self.execucao]
        self.e['revisoes'] = [self.rv]
        self.assertFalse(self.validar('1')[0])
        self.assertFalse(self.validar()[0])
        self.rv['integral'] = False
        self.assertFalse(self.validar('1')[0])
        self.assertIn('revisao', str(self.validar()[0]))
        self.rv['integral'] = True
        self.execucao['classes'] = ['Filtro']
        self.assertIn('suite-api', str(self.validar()[0]))
        self.execucao['classes'] = []
        self.execucao['fingerprint'] = {'conteudo': 'outro'}
        self.assertIn('suite-api', str(self.validar()[0]))
        self.execucao['fingerprint'] = self.fp
        self.rv['tipo'] = 'mecanica'
        self.assertTrue(self.validar()[0])

    def test_ressalva_especifica(self):
        self.assertTrue(self.validar()[0])
        d = dict(id='D1', fonte='usuario', texto='Aceito o risco de indisponibilidade',
                 para='ressalva', versao=G.versao(self.p, self.fps), alvo='demanda:suite-api,revisao')
        self.e['decisoes'] = [d]
        self.assertTrue(self.validar('1', ressalva='D1')[0])
        erros, res = self.validar(ressalva='D1')
        self.assertFalse(erros)
        self.assertEqual(res['pendentes'], ['suite-api', 'revisao'])

    def test_falha_exige_revisor(self):
        self.e['execucoes'] = [self.execucao, dict(self.execucao, id='E2', ok=False,
                                por_classe={'Legado': {'falhas': 1}}, problemas=['exit 1'])]
        self.e['revisoes'] = [self.rv]
        self.assertTrue(self.validar()[0])
        self.rv['excecoes'] = {'E2': 'Comparação com a base confirma o mesmo erro fora dos aceites'}
        self.assertFalse(self.validar()[0])
        self.e['execucoes'][-1]['problemas'].append('mudou durante a execução')
        self.assertTrue(self.validar()[0])

    def test_reprovacao_nao_e_indisponibilidade(self):
        self.e['revisoes'] = [dict(self.rv, veredito='REPROVADA')]
        self.assertIn('reprovada', str(self.validar()[0]))
        rel = C.Relatorio()
        G.conferir_reprovacoes(rel, self.e, self.p, '1')
        self.assertTrue(rel.erros)
        self.e['execucoes'] = [self.execucao, dict(self.execucao, id='E2', suite_inteira=False, ok=False)]
        self.assertIn('E2', str(self.validar()[0]))

    def test_alto_risco_duas_ondas(self):
        repo = self.preparar_git()
        antes, tarefas = PLANO.split('#### T1.2')
        texto = antes.replace('- [x] A1.2\n', '') + (
            '## Onda 2 — Outra regra\n**Risco:** alto\n**Aceite**\n- [x] A1.2\n#### T1.2' + tarefas)
        self.plano(texto)
        self.chamar('aprovar-plano', self.pasta, '--citacao', 'Aprovo')
        self.revisar_area('preparacao', 'AGENTS.md')
        self.chamar('iniciar-onda', self.pasta, '2')
        self.assertIn('suite-api,revisao', self.chamar('fechar-onda', self.pasta, '2', falha=True))
        self.chamar('revisao', 'iniciar', self.pasta, '2', '--integral')
        arq = Path(C.arquivo_revisao(self.pasta, '2'))
        corpo = arq.read_text(encoding='utf8')
        self.assertIn('| A1.1 |', corpo)
        self.assertIn('| A1.2 |', corpo)
        arq.write_text(corpo.replace('| A1.1 |', '| omitido |'), encoding='utf8')
        self.assertIn('A1.1 sem linha', self.chamar('revisao', 'validar', self.pasta, '2', falha=True))
        self.chamar('decisao', 'add', self.pasta, '--fonte', 'usuario', '--texto', 'Ambiente indisponível',
                    '--citacao', 'Autorizo com ressalva', '--para', 'ressalva', '--alvo', 'onda-2:suite-api,revisao')
        (repo / 'mudou.txt').write_text('mudou', encoding='utf8')
        self.chamar('fechar-onda', self.pasta, '2', '--ressalva', 'D1', falha=True)
        (repo / 'mudou.txt').unlink()
        self.chamar('fechar-onda', self.pasta, '2', '--ressalva', 'D1')
        self.assertEqual(C.carregar_estado(self.pasta)['ondas']['2']['ressalva']['decisao'], 'D1')
        self.chamar('decisao', 'add', self.pasta, '--fonte', 'agente', '--texto', 'Escolha de arquitetura')

    def test_revisao_integral_completa(self):
        repo = self.preparar_git()
        self.plano(PLANO.replace('baixo', 'alto'))
        self.chamar('aprovar-plano', self.pasta, '--citacao', 'Sim')
        self.revisar_area('preparacao', 'AGENTS.md')
        self.chamar('iniciar-onda', self.pasta, '1')
        self.chamar('revisao', 'iniciar', self.pasta, '1', '--integral')
        arq = Path(C.arquivo_revisao(self.pasta, '1'))
        corpo = arq.read_text(encoding='utf8').replace('<APROVADA | REPROVADA>', 'APROVADA')
        Path(self.pasta, 'resultado.txt').write_text('frete conferido nos dois limites', encoding='utf8')
        for chave, valor in G.cobertura(self.p).items():
            esperado = valor.split(' ', 1)[1]
            corpo = re.sub(r'^\| ' + re.escape(chave) + r' \|.*$',
                           '| %s | evidencia:resultado.txt | roteiro | plano: `%s` | OK |' % (chave, esperado),
                           corpo, flags=re.M)
        corpo = re.sub(r'(?ms)^<.*?>$', 'Nenhum problema observado na conferência do frete.', corpo)
        corpo = corpo.replace('<arquivo:linha conclusão>', 'AGENTS.md:1 Calculadora local sem chamadas externas.')
        arq.write_text(corpo, encoding='utf8')
        self.chamar('revisao', 'validar', self.pasta, '1')
        e = C.carregar_estado(self.pasta)
        e['execucoes'].append(dict(self.execucao, fingerprint=C.fingerprint(str(repo)), exit=0))
        C.salvar_estado(self.pasta, e)
        self.chamar('fechar-onda', self.pasta, '1', '--simular')

    def revisar_area(self, etapa, arquivo='frete.txt'):
        self.chamar('revisao', 'arquitetura', self.pasta, '--repo', 'api', '--etapa', etapa,
                    '--revisor', 'Teste independente', '--veredito', 'APROVADA',
                    '--prova', 'R=' + arquivo + ':1 A responsabilidade de cálculo permanece local.')

    def preparar_git(self):
        repo = Path(self.pasta, 'repo')
        repo.mkdir()
        def git(*args):
            subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True)
        git('init', '-q', '-b', 'main')
        for k, v in [('user.name', 'Teste'), ('user.email', 'teste@example.invalid'),
                     ('core.hooksPath', os.devnull), ('commit.gpgsign', 'false')]:
            git('config', k, v)
        (repo / 'AGENTS.md').write_text('Cálculo local sem acesso à rede', encoding='utf8')
        git('add', 'AGENTS.md')
        git('commit', '--allow-empty', '-m', 'Inicia exemplo')
        e = C.carregar_estado(self.pasta)
        e['repos']['api'] = {'caminho': str(repo), 'branch': 'main', 'perfil': 'generico'}
        C.salvar_estado(self.pasta, e)
        return repo

    def test_autorizacao_pontual(self):
        self.e['decisoes'] = [dict(id='D1', fonte='usuario', texto='Teste local',
                                   para='testar', alvo='api')]
        self.e['autorizacoes'] = {'testes': 'D1'}
        self.assertIsNone(D.autorizacao(self.e, 'testes'))
        with self.assertRaises(SystemExit):
            D.reservar_execucao(self.e, 'web', 'D1', 'E')
        self.assertEqual(D.reservar_execucao(self.e, 'api', 'D1', 'E'), 'E1')
        with self.assertRaises(SystemExit):
            D.reservar_execucao(self.e, 'api', 'D1', 'E')

    def test_build_nao_substitui_suite(self):
        self.e['repos']['api']['sem_testes_automatizados'] = True
        self.e['execucoes'] = [dict(self.execucao, tipo='build')]
        self.assertIn('suite-api', str(self.validar()[0]))

    def test_ciclo_cli(self):
        repo = self.preparar_git()
        self.chamar('aprovar-plano', self.pasta, '--citacao', 'Aprovo')
        self.plano(PLANO.replace('— Cálculo', '— Refatoração'))
        self.revisar_area('preparacao', 'AGENTS.md')
        self.chamar('iniciar-onda', self.pasta, '1')
        for arquivo in ('frete.txt', 'limite.txt'):
            (repo / arquivo).write_text('valor', encoding='utf8')
        subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
        self.chamar('commit', self.pasta, '--tarefa', 'T1.1,T1.2', '-m', 'Calcula o frete')
        self.revisar_area('uso')
        (repo / 'frete.txt').write_text('ajuste', encoding='utf8')
        subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
        self.chamar('commit', self.pasta, '--tarefa', 'T1.1', '-m', 'Ajusta o cálculo')
        tarefas = C.carregar_estado(self.pasta)['ondas']['1']['tarefas']
        self.assertEqual(len(tarefas['T1.1']['commits']), 2)
        self.assertEqual(tarefas['T1.1']['commits'][0], tarefas['T1.2']['commits'][0])
        self.revisar_area('conformidade')
        self.chamar('fechar-onda', self.pasta, '1')
        self.chamar('parecer', 'iniciar', self.pasta)
        arquivo = next(Path(self.pasta).glob('PARECER-*.md'))
        texto = arquivo.read_text(encoding='utf8').replace('<GO | GO COM CONDIÇÕES | NO-GO>', 'GO')
        texto = texto.replace('<o que este parecer não cobre>', 'Este parecer cobre somente o ambiente local.')
        arquivo.write_text(texto.replace('## 1. Estado dos achados', '## 1. Estado dos achados\n\nNenhum achado.'), encoding='utf8')
        self.assertIn('suite-api', self.chamar('parecer', 'validar', self.pasta, falha=True))
        e = C.carregar_estado(self.pasta)
        e['execucoes'].append(dict(self.execucao, fingerprint=C.fingerprint(str(repo)), exit=0))
        C.salvar_estado(self.pasta, e)
        self.assertIn('integral', self.chamar('parecer', 'validar', self.pasta, '--revisor', 'Revisor de teste', falha=True))
        self.revisar_area('integral')
        self.chamar('parecer', 'validar', self.pasta, '--revisor', 'Revisor de teste')
