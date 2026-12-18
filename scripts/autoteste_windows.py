"""Regressões da adaptação Codex/Windows; somente fixtures temporárias."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import comum as C
import decisoes as D
import testes as T
import commit as CM
import parecer as PC
import revisao as RV
import onda as OND

class AdaptacaoWindows(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='demanda ação com espaços ')
        self.addCleanup(self.temp.cleanup)
        self.pasta = Path(self.temp.name)

    def test_pasta_livre_e_artefatos(self):
        self.assertEqual(C.resolver(str(self.pasta)), str(self.pasta))
        self.assertEqual(Path(C.arquivo_plano(str(self.pasta))).name, 'PLANO.md')
        self.assertEqual(Path(C.arquivo_analise(str(self.pasta))).name, 'analise.md')
        self.assertEqual(Path(C.arquivo_painel_html(str(self.pasta))).name, 'PAINEL.html')
        self.assertEqual(C.rotulo(str(self.pasta)), self.pasta.name)

    def test_artefatos_nao_sao_fonte(self):
        for nome in ('PLANO.md', 'ESTADO-ATUAL.md', 'PAINEL.html'):
            (self.pasta / nome).write_text('valor esperado', encoding='utf-8')
            with self.assertRaisesRegex(SystemExit, 'artefato da execução'):
                D._congelar_doc(str(self.pasta), nome, {'texto': 'Confirmo ' + nome}, None)

    def test_skill_sem_git_congela_conteudo(self):
        (self.pasta / 'SKILL.md').write_text('versão 1', encoding='utf-8')
        with patch.object(C, 'SKILL_DIR', str(self.pasta)):
            inicio = C.versao_skill()
            self.assertIsNone(inicio['commit'])
            self.assertIsNone(C.skill_mudou({'skill': inicio}))
            (self.pasta / 'SKILL.md').write_text('versão 2', encoding='utf-8')
            self.assertIn('conteúdo', C.skill_mudou({'skill': inicio}))

    def test_maven_caminho_com_espacos(self):
        self.assertEqual(T._sem_m2('mvn test -Dmaven.repo.local="C:/cache Maven/repo"'), 'mvn test')
        self.assertEqual(T._sem_m2("mvn test -Dmaven.repo.local='C:/cache Maven/repo'"), 'mvn test')

    def test_fingerprint_commit_e_nome_acentuado(self):
        repo = self.pasta
        # Identidade e configuração somente neste repositório descartável.
        for args in [('init', '-q'), ('config', 'user.name', 'Autoteste'),
                     ('config', 'user.email', 'teste@example.invalid'),
                     ('config', 'core.hooksPath', os.devnull), ('config', 'core.autocrlf', 'false'),
                     ('commit', '--allow-empty', '-qm', 'Inicia cenário de teste')]:
            C.git(str(repo), *args)
        (repo / 'ação.txt').write_text('conteúdo\n', encoding='utf-8')
        antes = C.fingerprint(str(repo))
        C.git(str(repo), 'add', 'ação.txt')
        self.assertEqual(C.git(str(repo), 'diff', '--cached', '--name-only'), 'ação.txt')
        C.git(str(repo), 'commit', '-qm', 'Adiciona arquivo de teste')
        self.assertTrue(C.mesmo_fp(antes, C.fingerprint(str(repo))))
        (repo / 'ação.txt').write_text('alteração\n', encoding='utf-8')
        antes = C.fingerprint(str(repo))
        C.git(str(repo), 'add', 'ação.txt')
        C.git(str(repo), 'commit', '-qm', 'Atualiza arquivo de teste')
        self.assertTrue(C.mesmo_fp(antes, C.fingerprint(str(repo))))
        # Git cria arquivos readonly; a pasta é mantida para não apagar através de outro shell.
        # Torná-los graváveis permite cleanup nativo do TemporaryDirectory.
        for p in repo.rglob('*'):
            if p.is_file():
                p.chmod(0o600)

    def test_fora_do_onde_com_autorizacao_engenharia(self):
        # Decisão de engenharia autorizada pelo usuário cobre arquivos em pastas distintas (ex: src/ vs e2e/)
        estado = {
            'autorizacoes': {'engenharia': 'D1'},
            'decisoes': [
                {'id': 'D1', 'fonte': 'usuario', 'texto': 'Autorizo decisões de engenharia',
                 'autoriza': 'engenharia', 'revogada_por': None},
                {'id': 'D2', 'fonte': 'engenharia', 'texto': 'Estabilização de teste e correção no componente',
                 'para': 'fora-do-onde', 'autorizada_por': 'D1', 'revogada_por': None, 'usada_em': None}
            ]
        }
        onde = ['e2e/devices-and-shell.spec.ts']
        fora = ['src/components/admin-shell.component.ts']
        ds, erro = CM.fora_do_onde(estado, ['D2'], fora, onde)
        self.assertIsNone(erro)
        self.assertEqual(ds, ['D2'])

    def test_revisao_esperado_ancora_plano_e_tolerancia_frase(self):
        fontes = {
            'analise': None,
            'plano': C.chave('O endpoint retorna status 200 contendo a lista completa de clientes cadastrados no banco.'),
            'er': None,
            'plano_base': None,
            'decisoes': {'D1': C.chave('limite maximo de 50 registros por pagina')},
            'respostas': {}
        }
        # Âncora no plano reconhecida
        celula_plano = 'plano: `retorna status 200 com a lista de clientes cadastrados`'
        erro = RV.conferir_esperado(celula_plano, fontes)
        self.assertIsNone(erro)

        # Citação de valor curto (exato) aprovada se presente
        celula_d1 = 'D1: `50`'
        erro_d1 = RV.conferir_esperado(celula_d1, fontes)
        self.assertIsNone(erro_d1)

        # Citação de valor curto inexistente deve falhar (preservando rigor)
        celula_inexistente = 'D1: `999`'
        erro_inex = RV.conferir_esperado(celula_inexistente, fontes)
        self.assertIn('não está no documento citado', erro_inex)

    def test_parecer_ordenacao_cronologica(self):
        nomes = [
            os.path.join(str(self.pasta), 'PARECER-LIBERACAO-2026-11-12.md'),
            os.path.join(str(self.pasta), 'PARECER-LIBERACAO-2026-11-12-2.md'),
            os.path.join(str(self.pasta), 'PARECER-LIBERACAO-2026-11-12-10.md'),
            os.path.join(str(self.pasta), 'PARECER-LIBERACAO-2026-11-12-3.md'),
        ]
        for n in nomes:
            Path(n).write_text('# Parecer\n', encoding='utf-8')
        ordenados = PC._pareceres(str(self.pasta))
        nomes_ord = [os.path.basename(p) for p in ordenados]
        self.assertEqual(nomes_ord, [
            'PARECER-LIBERACAO-2026-11-12.md',
            'PARECER-LIBERACAO-2026-11-12-2.md',
            'PARECER-LIBERACAO-2026-11-12-3.md',
            'PARECER-LIBERACAO-2026-11-12-10.md',
        ])
        # O último deve ser o -10.md
        self.assertEqual(os.path.basename(ordenados[-1]), 'PARECER-LIBERACAO-2026-11-12-10.md')

    def test_exclusao_pastas_volateis_teste(self):
        repo = self.pasta / 'repo-teste'
        repo.mkdir()
        for args in [('init', '-q'), ('config', 'user.name', 'Tester'),
                     ('config', 'user.email', 't@example.invalid'),
                     ('config', 'core.hooksPath', os.devnull), ('config', 'core.autocrlf', 'false'),
                     ('commit', '--allow-empty', '-qm', 'Inicio')]:
            C.git(str(repo), *args)
        fp_antes = C.fingerprint(str(repo))

        # Cria pasta test-results e playwright-report voláteis
        (repo / 'test-results').mkdir()
        (repo / 'test-results' / 'results.xml').write_text('<xml/>', encoding='utf-8')
        (repo / 'playwright-report').mkdir()
        (repo / 'playwright-report' / 'index.html').write_text('<html></html>', encoding='utf-8')

        # Fingerprint deve ser rigorosamente idêntico
        fp_depois = C.fingerprint(str(repo))
        self.assertTrue(C.mesmo_fp(fp_antes, fp_depois))
        self.assertEqual(C.nao_rastreados(str(repo)), [])

        # Bloco de alterações do parecer não deve acusar arquivos não commitados
        estado = {'repos': {'api': {'caminho': str(repo)}}}
        class MockPlano:
            ondas = [{'id': '1'}]
        with patch.object(PC, '_base_por_repo', return_value={'api': fp_antes['head']}):
            bloco = PC.bloco_alteracoes(estado, MockPlano())
            self.assertNotIn('Não commitado', bloco)

    def test_nao_verificado_com_pendencia_e_recusa_prosa(self):
        rel = C.Relatorio('teste consolidacao')
        estado = {
            'execucoes': [],
            'revisoes': [],
            'sessoes_mutacao': [],
            'pendencias': [{'id': 'P1', 'texto': 'Hardware de impressora não disponível', 'onda': '1'}],
            'decisoes': []
        }
        # Prosa solta sem ID é recusada com orientação clara
        texto_prosa = "## 6. Verificado\n\nE1 conferido\n\n## 7. Não verificado\n\nHardware de impressora fisica nao testado por falta de equipamento\n"
        with patch.object(OND, '_ids_existentes', return_value={'E1', 'P1'}):
            OND._conferir_ids_da_consolidacao(rel, texto_prosa, estado, ['A1.1'])
            self.assertTrue(len(rel.erros) > 0)
            self.assertIn('pendencia add', rel.erros[-1])
            self.assertIn('P<n>', rel.erros[-1])

        # Citando formalmente a pendência P1 passa com sucesso
        rel_ok = C.Relatorio('teste consolidacao ok')
        texto_ok = "## 6. Verificado\n\nE1 conferido\n\n## 7. Não verificado\n\nP1: Teste com impressora física pendente\n"
        with patch.object(OND, '_ids_existentes', return_value={'E1', 'P1'}):
            OND._conferir_ids_da_consolidacao(rel_ok, texto_ok, estado, ['A1.1'])
            self.assertEqual(len(rel_ok.erros), 0)


if __name__ == "__main__":
    unittest.main()
