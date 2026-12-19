"""Regressão da governança em diretórios Git descartáveis."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

import arquitetura as A
import comum as C
import demanda
import padrao


def contrato(origem='greenfield'):
    return dict(origem=origem, areas={'.': dict(responsabilidade='Gerar recibos',
                                                regras={'limite': 'Chamar somente a interface pública'})})


class Arquitetura(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = tmp.name
        self.cfg = {}
        self.arq = Path(self.p, 'PLANO.md')

    def cli(self, *args, erro=False):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                rc = demanda.main(list(args))
            except SystemExit as exc:
                rc = exc.code
                print(exc)
        self.assertEqual(bool(rc), erro, (args, buf.getvalue()))
        return buf.getvalue()

    def git(self, nome, *args):
        return C.git(str(Path(self.p, nome)), *args)

    def repo(self, nome='api', origem='greenfield'):
        pasta = Path(self.p, nome)
        pasta.mkdir()
        self.git(nome, 'init', '-q', '-b', 'main')
        for k, v in [('user.name', 'Teste'), ('user.email', 'teste@example.invalid'),
                     ('core.hooksPath', os.devnull), ('commit.gpgsign', 'false'), ('core.autocrlf', 'false')]:
            self.git(nome, 'config', k, v)
        self.cli('configurar', self.p, '--repo', nome, '--caminho', str(pasta),
                 '--perfil', 'generico', '--branch', 'main')
        self.cfg[nome] = contrato(origem)
        return pasta

    def plano(self, destinos, n=1):
        linhas = ['# Recibos', '```arquitetura', json.dumps(self.cfg), '```',
                  '## Escopo aprovado', '- R1: Emitir recibos.', '- A1.1: Emitir comprovante.',
                  '## Onda %d — Recibos' % n, '**Risco:** baixo', '**Aceite**', '- [x] A1.1']
        for i, (nome, arq) in enumerate(destinos, 1):
            linhas.extend(['#### T%d.%d — Ajuste' % (n, i), '- **Repo:** ' + nome,
                           '- **Onde:** ' + arq, '- **Aceite:** A1.1'])
        self.arq.write_text('\n'.join(linhas) + '\n', encoding='utf8')

    def aprovar(self):
        self.cli('aprovar-plano', self.p, '--citacao', 'Aprovo o plano')

    def revisar(self, etapa='preparacao', nome='api', arq='AGENTS.md', *extra, erro=False):
        return self.cli('revisao', 'arquitetura', self.p, '--repo', nome, '--etapa', etapa,
                        '--revisor', 'Revisora externa', '--veredito', 'APROVADA',
                        '--prova', 'limite=' + arq + ':1 Apenas a interface pública aparece no recibo.',
                        *extra, erro=erro)

    def commit(self, nome, tid, erro=False):
        self.git(nome, 'add', '-A')
        return self.cli('commit', self.p, '--tarefa', tid, '-m', 'Prepara recibos', erro=erro)

    def test_quatro_repos(self):
        nomes = ('api', 'web', 'app', 'contratos')
        for nome in nomes:
            self.repo(nome)
            self.cfg[nome]['preparar'] = ['AGENTS.md']
        self.plano([(x, 'AGENTS.md') for x in nomes])
        self.aprovar()
        self.cli('iniciar-onda', self.p, '1')
        for i, nome in enumerate(nomes, 1):
            pasta = Path(self.p, nome)
            (pasta / 'AGENTS.md').write_text('Somente interface pública.', encoding='utf8')
            if i == 1:
                (pasta / 'extra').write_text('funcionalidade')
                self.assertIn('preparação', self.commit(nome, 'T1.1', erro=True))
                (pasta / 'extra').unlink()
            self.commit(nome, 'T1.%s' % i)
            if i < 4:
                self.revisar('preparacao', nome)
        self.assertIn('contratos', self.cli('fechar-onda', self.p, '1', '--simular', erro=True))
        self.revisar('preparacao', 'contratos')
        self.cli('fechar-onda', self.p, '1')
        for nome in nomes:
            self.revisar('integral', nome)
        self.cli('parecer', 'iniciar', self.p)
        self.assertIn('AGENTS.md', self.git('api', 'ls-files'))

    def test_legado_e_hierarquia(self):
        base = self.repo(origem='brownfield')
        (base / 'ADR.md').write_text('Somente interface pública.', encoding='utf8')
        self.cfg['api']['areas']['.']['fontes'] = ['ADR.md']
        self.plano([('api', 'src/recibo')], 11)
        self.aprovar()
        self.cli('iniciar-onda', self.p, '11', erro=True)
        self.revisar('preparacao', 'api', 'ADR.md')
        self.cli('iniciar-onda', self.p, '11')
        (base / 'src').mkdir()
        (base / 'src/AGENTS.md').write_text('Limite específico', encoding='utf8')
        self.assertIn('área específica', self.commit('api', 'T11.1', erro=True))
        e = C.carregar_estado(self.p)
        e['aprovacoes_plano'][-1].pop('arquitetura')
        e['ondas']['10'] = dict(estado='fechada', tarefas={})
        C.salvar_estado(self.p, e)
        self.assertIn('arquitetura', self.cli('estado', 'reconciliar', self.p))
        self.cli('fechar-onda', self.p, '11', '--simular', erro=True)
        self.assertEqual(C.carregar_estado(self.p)['ondas']['10'], e['ondas']['10'])

    def test_protecao(self):
        base = self.repo()
        arq = base / 'AGENTS.md'
        self.plano([('api', 'recibo')])
        self.cli('validar-plano', self.p, erro=True)
        arq.write_text('Somente interface pública.', encoding='utf8')
        self.aprovar()
        self.revisar()
        arq.write_text('Agora permite tudo.', encoding='utf8')
        self.cli('iniciar-onda', self.p, '1', erro=True)
        alvo = self.revisar(erro=True).split('--alvo ')[-1].strip()
        self.assertIn('api/.:', alvo)
        for valor in ('outro', alvo):
            self.cli('decisao', 'add', self.p, '--fonte', 'usuario', '--texto', 'Alteração de regra',
                     '--citacao', 'Aprovo esta alteração', '--para', 'arquitetura', '--alvo', valor)
        self.revisar('preparacao', 'api', 'AGENTS.md', '--decisao', 'D1', erro=True)
        self.revisar('preparacao', 'api', 'AGENTS.md', '--decisao', 'D2')
        self.cfg['api']['origem'] = 'brownfield'
        self.plano([('api', 'recibo')])
        self.cli('iniciar-onda', self.p, '1', erro=True)

    def test_validador(self):
        base = self.repo(origem='brownfield')
        (base / 'AGENTS.md').write_text('Chamar apenas interface pública.', encoding='utf8')
        (base / 'conferir.py').write_text("import sys\nif '--erro' in sys.argv:\n    sys.exit('Violacao detectada')\nprint('1 contrato examinado')", encoding='utf8')
        self.git('api', 'add', '-A')
        self.git('api', 'commit', '-m', 'Registra contrato')
        self.cfg['api']['areas']['.']['verificadores'] = {
            'limites': dict(comando='python conferir.py', versao='1', regras=['limite'],
                            entradas=['conferir.py'], sucesso='1 contrato examinado',
                            controle='python conferir.py --erro', violacao='Violacao detectada')}
        self.plano([('api', 'recibo')])
        self.aprovar()
        self.revisar()
        self.cli('iniciar-onda', self.p, '1')
        (base / 'recibo').write_text('interface pública', encoding='utf8')
        self.commit('api', 'T1.1')
        self.revisar('uso', 'api', 'recibo', erro=True)
        self.cli('decisao', 'add', self.p, '--fonte', 'usuario', '--texto', 'Autoriza testes locais',
                 '--citacao', 'Autorizo testes', '--autoriza', 'testes')
        cmd = ('testar', self.p, '--repo', 'api', '--arquitetura', 'limites')
        self.cli(*cmd, '--suite-inteira', erro=True)
        self.cli(*cmd)
        self.revisar('uso', 'api', 'recibo')
        self.cli('fechar-onda', self.p, '1', '--simular')
        (base / 'conferir.py').write_text("print('sempre OK')", encoding='utf8')
        self.cli(*cmd, erro=True)
        self.cli('fechar-onda', self.p, '1', '--simular', erro=True)

    def test_limites(self):
        self.assertTrue(padrao.afrouxa(padrao.PRESETS['maven'], padrao.PRESETS['angular']))
        for caminho in ['../outro', '/fora', 'C:/fora', 'src/../fora', '.git/config']:
            with self.assertRaises(A.Lacuna):
                A.local(Path(self.p), caminho)
        with self.assertRaises(A.Lacuna):
            A.unico([('regra', 1), ('regra', 2)])


    def test_cadeia_local_e_consumidores(self):
        api, web = self.repo(), self.repo('web', 'brownfield')
        (api / 'AGENTS.md').write_text('Somente interfaces públicas.')
        (api / 'src').mkdir()
        (api / 'src/AGENTS.md').write_text('Não importar adaptadores.')
        (web / 'ADR.md').write_text('Contrato de preço v1')
        cfg = self.cfg['api']
        cfg['areas']['src'] = contrato()['areas']['.']
        cfg['areas']['src']['fontes'] = ['web:ADR.md']
        e = C.carregar_estado(self.p)
        geral = A.retrato(e, 'api', cfg, '.')
        local = A.retrato(e, 'api', cfg, 'src')
        self.assertEqual(list(local['fontes']), ['AGENTS.md', 'src/AGENTS.md', 'web:ADR.md'])
        self.assertEqual(A.delimitar(api, cfg, ['origem', 'src/destino']), {'.', 'src'})
        (web / 'ADR.md').write_text('Contrato de preço v2')
        self.assertNotEqual(local, A.retrato(e, 'api', cfg, 'src'))
        self.assertEqual(geral, A.retrato(e, 'api', cfg, '.'))
        (api / 'src/AGENTS.md').unlink()
        self.assertNotIn('src/AGENTS.md', A.retrato(e, 'api', cfg, 'src')['fontes'])
        (api / 'AGENTS.md').write_text('')
        with self.assertRaises(A.Lacuna):
            A.retrato(e, 'api', cfg, '.')

    def test_prova_especifica(self):
        repo = self.repo()
        (repo / 'AGENTS.md').write_text('Somente interfaces públicas.')
        (repo / 'recibo').write_text('API pública')
        cfg = self.cfg['api']
        e = C.carregar_estado(self.p)
        foto = A.retrato(e, 'api', cfg, '.')
        for itens in ([], ['limite=OK'], ['limite=recibo:2 A localização informada não existe'],
                      ['outra=recibo:1 Esta regra sequer existe no projeto'],
                      ['limite=AGENTS.md:1 O texto não demonstra implementação'],
                      ['limite=../recibo:1 Prova de outra raiz de repositório']):
            with self.subTest(itens=itens), self.assertRaises(A.Lacuna):
                A.validar_provas(e, foto, cfg, 'uso', itens)

    def test_prioridade_das_evidencias(self):
        import politica
        foto = dict(repo='api', area='.', contrato={'verificadores': {'limites': {}}})
        fp = {'conteudo': 'atual'}
        suite = dict(tipo='teste', repo='api', ok=True, suite_inteira=True, fingerprint=fp)
        prova = dict(tipo='arquitetura', repo='api', area='.', verificador='limites',
                     ok=True, selo=A.selo(foto), fingerprint=fp)
        self.assertIsNone(politica.ultima_suite({'execucoes': [prova]}, 'api', fp))
        for alteracao in [dict(ok=False), dict(area='outra'), dict(repo='web'), dict(selo='vencido'),
                          dict(anulada={'decisao': 'D1'}), dict(fingerprint={'conteudo': 'anterior'})]:
            with self.subTest(alteracao=alteracao), self.assertRaises(A.Lacuna):
                A.verificar_provas({'execucoes': [suite, dict(prova, **alteracao)]}, foto, fp)
        A.verificar_provas({'execucoes': [prova]}, foto, fp)

    def test_reuso_e_revogacao(self):
        foto = dict(repo='api', area='.')
        prep = dict(etapa='preparacao', foto=foto, area='.', veredito='APROVADA',
                    decisao='D1', alvo='api/.:antes:depois')
        uso = dict(etapa='uso', area='.', veredito='APROVADA', implementacao=True,
                   selo=A.selo(foto), commits=['commit1'])
        d = dict(id='D1', fonte='usuario', para='arquitetura', alvo=prep['alvo'])
        e = {'repos': {'api': {'revisoes_arquitetura': [prep, uso]}}, 'decisoes': [d]}
        self.assertTrue(A.uso_valido(e, foto))
        self.assertTrue(A.uso_valido(e, foto, 'commit1'))
        self.assertFalse(A.uso_valido(e, foto, 'commit2'))
        uso['implementacao'] = False
        self.assertFalse(A.uso_valido(e, foto))
        uso.update(implementacao=True, veredito='REPROVADA')
        self.assertFalse(A.uso_valido(e, foto))
        d['revogada_por'] = 'D2'
        with self.assertRaises(A.Lacuna):
            A.preparada(e, foto)

    def test_correcao_e_novo_evento(self):
        base = self.repo()
        (base / 'AGENTS.md').write_text('Interface pública apenas', encoding='utf8')
        self.git('api', 'add', '-A')
        self.git('api', 'commit', '-m', 'Documenta fronteiras')
        self.cfg['api']['areas']['.']['eventos'] = ['interface']
        self.plano([('api', 'recibo, interface')])
        self.aprovar()
        self.revisar()
        self.cli('iniciar-onda', self.p, '1')
        (base / 'recibo').write_text('acesso direto')
        self.commit('api', 'T1.1')
        (base / 'interface').write_text('contrato')
        self.assertIn('antes de replicar', self.commit('api', 'T1.1', erro=True))
        self.cli('revisao', 'arquitetura', self.p, '--repo', 'api', '--etapa', 'uso',
                 '--revisor', 'Revisor independente', '--veredito', 'REPROVADA',
                 '--prova', 'limite=recibo:1 Acesso direto sem passar pela interface.')
        (base / 'recibo').write_text('interface')
        self.assertIn('--correcao RV2', self.commit('api', 'T1.1', erro=True))
        self.cli('commit', self.p, '--tarefa', 'T1.1', '-m', 'Corrige acesso', '--correcao', 'RV2')
        self.revisar('conformidade', 'api', 'recibo', erro=True)
        self.revisar('uso', 'api', 'recibo')
        self.cli('fechar-onda', self.p, '1', '--simular')
        (base / 'interface').write_text('novo contrato')
        self.commit('api', 'T1.1')
        self.revisar('conformidade', 'api', 'interface', erro=True)
        self.cli('fechar-onda', self.p, '1', '--simular', erro=True)
        self.revisar('uso', 'api', 'interface')
        self.cli('fechar-onda', self.p, '1', '--simular')

    def test_contrato_invalido(self):
        for alteracao in [dict(origem=''), dict(areas={}), dict(areas={'.': {}}),
                          dict(areas={'.': dict(responsabilidade='Preço', regras={})}),
                          dict(preparar='*'), dict(desligar=True)]:
            with self.subTest(alteracao=alteracao), self.assertRaises(A.Lacuna):
                A.especificacao({'api': dict(contrato(), **alteracao)}, 'api')


    def test_falhas_dos_validadores(self):
        """Simula saída de ferramentas sem rede e sem instalar analisadores."""
        from unittest.mock import patch
        base = Path(self.p).resolve()
        (base / 'AGENTS.md').write_text('Interface pública', encoding='utf8')
        self.cfg['api'] = contrato()
        v = dict(comando='avaliar', versao='1', regras=['limite'], entradas=[],
                 sucesso='COBERTURA_CONFIRMADA', controle='negativo', violacao='BLOQUEADO')
        self.cfg['api']['areas']['.']['verificadores'] = {'limites': v}
        e = C.estado_vazio()
        e['repos']['api'] = {'caminho': str(base)}
        e['aprovacoes_plano'] = [{'arquitetura': self.cfg}]
        e['decisoes'] = [dict(id='D1', fonte='usuario', autoriza='testes')]
        e['autorizacoes'] = {'testes': 'D1'}
        fp = {'conteudo': 'original'}
        for titulo, negativo, resultado, fim in [
                ('controle inócuo', (0, 'OK'), None, fp),
                ('controle sem diagnóstico', (1, 'inconclusivo'), None, fp),
                ('timeout', (1, 'BLOQUEADO'), (124, ''), fp),
                ('ausente', (1, 'BLOQUEADO'), (127, ''), fp),
                ('violação', (1, 'BLOQUEADO'), (1, 'BLOQUEADO'), fp),
                ('zero arquivos', (1, 'BLOQUEADO'), (0, '0 arquivos'), fp),
                ('código instável', (1, 'BLOQUEADO'), (0, 'COBERTURA_CONFIRMADA'), {'conteudo': 'novo'}),
                ('relatório vazio', (1, 'BLOQUEADO'), (0, 'COBERTURA_CONFIRMADA'), fp)]:
            with self.subTest(titulo=titulo), patch.object(A, '_raiz', return_value=base) as mock_raiz:
                mock_raiz.cache_clear.return_value = None
                if titulo == 'relatório vazio':
                    v['relatorio'] = 'saída.txt'
                    (base / 'saída.txt').touch()
                self.plano([('api', 'recibo')])
                foto = A.retrato(e, 'api', self.cfg['api'], '.')
                e['repos']['api']['revisoes_arquitetura'] = [dict(area='.', foto=foto, etapa='preparacao',
                                                                  veredito='APROVADA')]
                C.salvar_estado(self.p, e)
                with patch.object(C, 'rodar', side_effect=[negativo, resultado]), \
                        patch.object(C, 'fingerprint', side_effect=[fp, fp, fim]):
                    self.cli('testar', self.p, '--repo', 'api', '--arquitetura', 'limites', erro=True)
                e = C.carregar_estado(self.p)
                self.assertFalse(e['execucoes'][-1]['ok'])

    def test_reconciliar_onda_anterior_a_governanca(self):
        base = self.repo()
        def gravar(arquivo, texto):
            (base / arquivo).write_text(texto, encoding='utf8')
            self.git('api', 'add', '-A')
            self.git('api', 'commit', '-m', 'Atualiza ' + arquivo)
            return self.git('api', 'rev-parse', 'HEAD')

        gravar('AGENTS.md', 'Apenas chamadas públicas.')
        inicial = C.fingerprint(str(base))
        primeiro = gravar('recibo', 'interface pública')
        segundo = gravar('AGENTS.md', 'Apenas chamadas públicas. Inspecionar fronteiras.')
        corte = gravar('AGENTS.md', 'Apenas chamadas públicas. Revisar fronteiras e carga.')
        self.cfg['api']['areas']['.']['eventos'] = ['recibo']
        self.plano([('api', 'recibo, AGENTS.md')], 11)
        self.aprovar()
        e = C.carregar_estado(self.p)
        e['aprovacoes_plano'].insert(0, dict(id='AP0', hash_ondas={'11': 'legado'}))
        e['ondas']['11'] = dict(estado='em_execucao', consolidada=True, tarefas={},
                                baseline={'api': dict(head=inicial['head'], fingerprint=inicial)})
        C.salvar_estado(self.p, e)
        self.revisar()
        posterior = gravar('recibo', 'interface pública atual')
        self.cli('vincular', self.p, '--tarefa', 'T11.1', '--hash', primeiro, erro=True)
        simular = ('vincular', self.p, '--tarefa', 'T11.1', '--historico')
        def obter():
            manifesto, selo = self.cli(*simular).rsplit('Lote: ', 1)
            return json.loads(manifesto), selo.strip()
        lote, selo = obter()
        self.assertEqual(list(lote['commits']), [primeiro, segundo, corte])
        self.assertNotIn(posterior, lote['commits'])
        self.assertEqual(C.carregar_estado(self.p)['ondas']['11']['tarefas'], {})
        args = ['revisao', 'arquitetura', self.p, '--repo', 'api', '--tarefa', 'T11.1',
                '--etapa', 'historico', '--lote', selo, '--revisor', 'Revisora externa',
                '--prova', 'limite=recibo:1 O recibo chama a interface pública.', '--veredito']
        difs = [x for i, k in enumerate(lote['versoes']) for x in
                ('--diferenca', k + '=A versão %d exigia chamada pública, preservada no recibo.' % i)]
        self.cli(*args, 'APROVADA', *difs[:-2], erro=True)
        self.cli(*args, 'REPROVADA', *difs)
        self.assertEqual(C.carregar_estado(self.p)['ondas']['11']['tarefas'], {})
        self.cli(*args, 'APROVADA', *difs)
        e = C.carregar_estado(self.p)
        eo = e['ondas']['11']
        self.assertEqual(A.commits_da_onda(e, '11', 'api'), [primeiro, segundo, corte])
        import historico
        historico.conferir_vinculos(e, eo, 'api')
        e['repos']['api']['revisoes_arquitetura'][-1]['diferencas'].clear()
        with self.assertRaises(A.Lacuna):
            historico.conferir_vinculos(e, eo, 'api')
        self.cli(*simular, erro=True)
        self.assertIn('sem vínculo', self.cli('fechar-onda', self.p, '11', '--simular', erro=True))

    def test_onda_nativa_nao_aceita_reconciliacao(self):
        base = self.repo()
        (base / 'AGENTS.md').write_text('Usar interface pública.')
        self.git('api', 'add', '-A')
        self.git('api', 'commit', '-m', 'Prepara instruções')
        self.plano([('api', 'recibo')])
        self.aprovar()
        self.revisar()
        self.cli('iniciar-onda', self.p, '1')
        self.assertIn('onda legada', self.cli('vincular', self.p, '--tarefa', 'T1.1', '--historico', erro=True))
