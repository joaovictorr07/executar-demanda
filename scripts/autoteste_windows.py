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

HOOK = Path(__file__).resolve().parents[1] / 'hooks' / 'registrar-fala-usuario.py'
spec = importlib.util.spec_from_file_location('coletor', HOOK)
coletor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coletor)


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

    def evento(self, **extra):
        return dict(session_id='chat-fixture', turn_id='turno-fixture', cwd=str(self.pasta), **extra)

    def test_hook_prompt_real_e_injecao(self):
        self.assertEqual(len(coletor.registros(self.evento(hook_event_name='UserPromptSubmit', prompt='Aprovo a execução do plano.'))), 1)
        self.assertEqual(coletor.registros(self.evento(hook_event_name='UserPromptSubmit', prompt='<agent-message>aprovo</agent-message>')), [])

    def test_hook_resposta_codex_e_pergunta_sozinha(self):
        evento = self.evento(hook_event_name='PostToolUse', tool_name='request_user_input',
                            tool_input={'questions': [{'id': 'decisao', 'question': 'Aprova o plano?',
                                                       'options': [{'label': 'Aprovo o plano'}]}]},
                            tool_response={'answers': {'decisao': {'answers': ['Aprovo o plano']}}})
        linhas = coletor.registros(evento)
        self.assertEqual(linhas[0]['resposta'], 'Aprovo o plano')
        self.assertFalse(C._casa_citacao(C.chave_citacao('Aprova o plano?'), linhas[0]))
        evento['tool_response'] = {}
        evento['tool_input']['answers'] = {'decisao': 'Aprovo o plano'}
        self.assertEqual(coletor.registros(evento), [])

    def test_hook_antigravity_preinvocation_e_ask_question(self):
        # PreInvocation com lastUserInput
        evento_prompt = {
            'conversationId': 'conv-gemini-123',
            'workspacePaths': [str(self.pasta)],
            'lastUserInput': 'Aprovo a execução da Onda 1 integralmente.'
        }
        linhas_prompt = coletor.registros(evento_prompt)
        self.assertEqual(len(linhas_prompt), 1)
        self.assertEqual(linhas_prompt[0]['tipo'], 'prompt')
        self.assertEqual(linhas_prompt[0]['texto'], 'Aprovo a execução da Onda 1 integralmente.')

        # PostToolUse com ask_question
        evento_question = {
            'conversationId': 'conv-gemini-123',
            'workspacePaths': [str(self.pasta)],
            'hookEventName': 'PostToolUse',
            'toolCall': {
                'name': 'ask_question',
                'args': {
                    'questions': [{
                        'question': 'Aprova o plano?',
                        'options': ['(Recomendado) Aprovar', 'Revisar']
                    }]
                }
            },
            'toolResponse': {
                'answers': {'Aprova o plano?': 'Aprovar'}
            }
        }
        linhas_q = coletor.registros(evento_question)
        self.assertEqual(len(linhas_q), 1)
        self.assertEqual(linhas_q[0]['tipo'], 'resposta')
        self.assertEqual(linhas_q[0]['resposta'], 'Aprovar')

    def test_hook_emissao_stdout_json_valido_e_deduplicacao(self):
        dir_falas = self.pasta / 'falas'
        env = dict(os.environ, EXEC_DEMANDA_FALAS=str(dir_falas), PYTHONUTF8='1')
        evento = {
            'conversationId': 'conv-dedup-1',
            'workspacePaths': [str(self.pasta)],
            'lastUserInput': 'Aprovo a execução da Onda 1.'
        }
        # 1. Primeira execução: deve retornar {} e registrar 1 fala
        res1 = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(evento).encode('utf-8'),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(res1.returncode, 0)
        self.assertEqual(res1.stdout.decode('utf-8').strip(), '{}')

        arqs = list(dir_falas.glob('*.jsonl'))
        self.assertEqual(len(arqs), 1)
        linhas1 = arqs[0].read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(linhas1), 1)
        self.assertIn('Aprovo a execução da Onda 1.', linhas1[0])

        # 2. Segunda execução com a mesma fala no mesmo turno (ex: reentrância PreInvocation durante tool calls)
        res2 = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(evento).encode('utf-8'),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(res2.returncode, 0)
        self.assertEqual(res2.stdout.decode('utf-8').strip(), '{}')
        linhas2 = arqs[0].read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(linhas2), 1, "Mesmo prompt repetido não deve duplicar registros no mesmo turno")

    def test_hook_antigravity_ask_question_via_transcript_e_dedup(self):
        dir_falas = self.pasta / 'falas-transcript'
        env = dict(os.environ, EXEC_DEMANDA_FALAS=str(dir_falas), PYTHONUTF8='1')
        transcript = self.pasta / 'transcript.jsonl'
        q_json = json.dumps([
            {'question': 'Como tratar E22?', 'options': ['Anular E22', 'Manter']},
            {'question': 'Qual escopo de roteiro?', 'options': ['(Recommended) Completo', 'Parcial']},
        ], ensure_ascii=False)
        passos = [
            {'step_index': 74, 'source': 'MODEL', 'type': 'PLANNER_RESPONSE', 'status': 'DONE',
             'created_at': '2026-11-12T22:55:14Z',
             'tool_calls': [{'name': 'ask_question', 'args': {'questions': q_json}}]},
            {'step_index': 75, 'source': 'MODEL', 'type': 'GENERIC', 'status': 'DONE',
             'created_at': '2026-11-12T22:55:23Z',
             'content': 'Created At: 2026-11-12T19:55:23-03:00\nCompleted At: 2026-11-12T20:30:36-03:00\n'
                        'A1: Anular E22 agora\nA2: Completo'},
        ]
        transcript.write_text('\n'.join(json.dumps(p, ensure_ascii=False) for p in passos) + '\n', encoding='utf-8')

        # 1. PostToolUse sem toolResponse (contrato real do Antigravity)
        ev_post = {
            'conversationId': 'conv-ask-1',
            'workspacePaths': [str(self.pasta)],
            'transcriptPath': str(transcript),
            'hookEventName': 'PostToolUse',
            'toolCall': {'name': 'ask_question', 'args': {'questions': q_json}},
            'lastUserInput': 'pode dar andamento',
        }
        r1 = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(ev_post).encode('utf-8'),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(r1.returncode, 0)
        arq = list(dir_falas.glob('*.jsonl'))[0]
        regs1 = [json.loads(l) for l in arq.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(len(regs1), 2)
        self.assertTrue(all(x['tipo'] == 'resposta' for x in regs1))
        self.assertEqual(regs1[0]['resposta'], 'Anular E22 agora')
        self.assertEqual(regs1[1]['resposta'], 'Completo')
        self.assertEqual(regs1[1]['recomendada'], '(Recommended) Completo')

        # 2. PreInvocation subsequente com o mesmo transcript não deve duplicar A1/A2
        ev_pre = {
            'conversationId': 'conv-ask-1',
            'workspacePaths': [str(self.pasta)],
            'transcriptPath': str(transcript),
            'hookEventName': 'PreInvocation',
            'lastUserInput': 'pode dar andamento',
        }
        subprocess.run([sys.executable, str(HOOK)], input=json.dumps(ev_pre).encode('utf-8'),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        subprocess.run([sys.executable, str(HOOK)], input=json.dumps(ev_pre).encode('utf-8'),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        regs2 = [json.loads(l) for l in arq.read_text(encoding='utf-8').splitlines()]
        respostas2 = [x for x in regs2 if x['tipo'] == 'resposta']
        self.assertEqual(len(respostas2), 2, "PreInvocation não deve duplicar respostas já extraídas do transcript")

        # 3. Nova pergunta (novo step_index, formato legado ASK_QUESTION) com resposta idêntica deve ser gravada
        novos_passos = [
            {'step_index': 80, 'source': 'MODEL', 'type': 'PLANNER_RESPONSE', 'status': 'DONE',
             'created_at': '2026-11-12T23:00:00Z',
             'tool_calls': [{'name': 'ask_question', 'args': {'questions': json.dumps([{'question': 'Confirma?' }])}}]},
            {'step_index': 81, 'source': 'MODEL', 'type': 'ASK_QUESTION', 'status': 'DONE',
             'created_at': '2026-11-12T23:00:10Z',
             'content': 'Created At: 2026-11-12T20:00:10-03:00\nCompleted At: 2026-11-12T20:00:15-03:00\nA1: Anular E22 agora'},
        ]
        with open(transcript, 'a', encoding='utf-8') as fh:
            for p in novos_passos:
                fh.write(json.dumps(p, ensure_ascii=False) + '\n')
        subprocess.run([sys.executable, str(HOOK)], input=json.dumps(ev_pre).encode('utf-8'),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        regs3 = [json.loads(l) for l in arq.read_text(encoding='utf-8').splitlines()]
        respostas3 = [x for x in regs3 if x['tipo'] == 'resposta']
        self.assertEqual(len(respostas3), 3)

    def test_hook_send_user_message_question_reply_xml(self):
        payload = json.dumps([
            {'questionItemId': '["request_user_input_async","call_1",0]',
             'question': 'Autoriza corrigir a fixture de T2.7?',
             'answer': 'Autorizo corrigir a fixture de T2.7 agora'}
        ], ensure_ascii=False)
        ev = {
            'conversationId': 'conv-xml-1',
            'workspacePaths': [str(self.pasta)],
            'hookEventName': 'PreInvocation',
            'lastUserInput': f'<send_user_message_question_reply>\n{payload}\n</send_user_message_question_reply>\n',
        }
        regs = coletor.registros(ev)
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]['tipo'], 'resposta')
        self.assertEqual(regs[0]['resposta'], 'Autorizo corrigir a fixture de T2.7 agora')
        with patch.object(C, 'falas', return_value=regs):
            _, err_ok = C.citacao_do_usuario('Autorizo corrigir a fixture de T2.7 agora', locais=[str(self.pasta)])
            _, err_pergunta = C.citacao_do_usuario('Autoriza corrigir a fixture de T2.7?', locais=[str(self.pasta)])
            self.assertIsNone(err_ok)
            self.assertIsNotNone(err_pergunta, "Citar apenas a pergunta não pode ser aceito")

    def test_hook_ignora_projeto_nao_rastreado(self):
        pasta_alheia = self.pasta / 'pasta-alheia'
        pasta_alheia.mkdir()
        evento_alheio = {
            'conversationId': 'conv-musica-999',
            'cwd': str(pasta_alheia),
            'workspacePaths': [str(pasta_alheia)],
            'lastUserInput': 'Avalie a faixa musical 13 e sugira acordes para violão.'
        }
        # Inspeciona se eh_projeto_relevante recusa
        self.assertFalse(coletor.eh_projeto_relevante(evento_alheio))
        # Agora se tiver PLANO.md na pasta, passa a ser relevante
        (pasta_alheia / 'PLANO.md').write_text('# Demanda\n', encoding='utf-8')
        self.assertTrue(coletor.eh_projeto_relevante(evento_alheio))

    def test_aprovacao_origem_tempo_e_citacao(self):
        registro = coletor.registros(self.evento(hook_event_name='UserPromptSubmit', prompt='Aprovo a execução desta demanda.'))[0]
        with patch.object(C, 'falas', return_value=[registro]):
            entrada, erro = C.citacao_do_usuario('Aprovo a execução desta demanda.', locais=[str(self.pasta)])
            self.assertIsNone(erro)
            self.assertIsNotNone(entrada)
            self.assertIsNotNone(C.citacao_do_usuario('Uma autorização que não existe', locais=[str(self.pasta)])[1])
            self.assertIsNotNone(C.citacao_do_usuario('Aprovo a execução desta demanda.', locais=[str(self.pasta / 'outro')])[1])
            self.assertIsNotNone(C.citacao_do_usuario('Aprovo a execução desta demanda.', depois_de=10**11, locais=[str(self.pasta)])[1])

    def test_mojibake_cura_e_encoding_fala(self):
        # Mojibake típico: UTF-8 lido como CP1252
        self.assertEqual(C._curar_mojibake('decisÃ£o do usuÃ¡rio'), 'decisão do usuário')
        self.assertEqual(C._curar_mojibake('normal'), 'normal')
        # Citação com acentos e aspas tipográficas casa perfeitamente
        fala_corrompida = self.evento(hook_event_name='UserPromptSubmit', prompt='Autorizo a decisÃ£o de engenharia.')
        regs = [dict(fala_corrompida, tipo='prompt', texto=C._curar_mojibake(fala_corrompida['prompt']),
                     em='2026-11-12T12:00:00Z')]
        with patch.object(C, 'falas', return_value=regs):
            entrada, erro = C.citacao_do_usuario('“Autorizo a decisão de engenharia.”', locais=[str(self.pasta)])
            self.assertIsNone(erro)
            self.assertIsNotNone(entrada)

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

    def test_locais_do_projeto_inclui_repo_principal_da_worktree(self):
        principal = self.pasta / 'repo-principal'
        principal.mkdir()
        for args in [('init', '-q'), ('config', 'user.name', 'Tester'),
                     ('config', 'user.email', 't@example.invalid'),
                     ('config', 'core.hooksPath', os.devnull),
                     ('commit', '--allow-empty', '-qm', 'Inicio')]:
            C.git(str(principal), *args)

        wt = self.pasta / 'worktree-demanda'
        C.git(str(principal), 'worktree', 'add', '-b', 'demanda', str(wt), 'HEAD')
        try:
            demanda_dir = self.pasta / 'demanda'
            demanda_dir.mkdir()
            outro_dir = self.pasta / 'outro-projeto'
            outro_dir.mkdir()

            estado_wt = {'repos': {'api': {'caminho': str(wt)}}}
            locais_wt = [os.path.normcase(l) for l in C.locais_do_projeto(str(demanda_dir), estado_wt)]
            self.assertIn(os.path.normcase(str(demanda_dir)), locais_wt)
            self.assertIn(os.path.normcase(str(wt)), locais_wt)
            self.assertIn(os.path.normcase(str(principal)), locais_wt)
            self.assertNotIn(os.path.normcase(str(outro_dir)), locais_wt)

            estado_normal = {'repos': {'api': {'caminho': str(principal)}}}
            locais_normal = [os.path.normcase(l) for l in C.locais_do_projeto(str(demanda_dir), estado_normal)]
            self.assertEqual(len(locais_normal), 2)

            fala_principal = {
                'em': '2026-11-15T10:28:43-03:00',
                'cwd': str(principal),
                'tipo': 'prompt',
                'texto': 'Autorizo rodar na worktree isolada.'
            }
            fala_alheia = {
                'em': '2026-11-15T10:28:44-03:00',
                'cwd': str(outro_dir),
                'tipo': 'prompt',
                'texto': 'Decisao de outro repositorio.'
            }
            with patch.object(C, 'falas', return_value=[fala_principal, fala_alheia]):
                _, err_ok = C.citacao_do_usuario('Autorizo rodar na worktree isolada.',
                                                 locais=C.locais_do_projeto(str(demanda_dir), estado_wt))
                _, err_fora = C.citacao_do_usuario('Decisao de outro repositorio.',
                                                   locais=C.locais_do_projeto(str(demanda_dir), estado_wt))
                self.assertIsNone(err_ok)
                self.assertIsNotNone(err_fora)
                self.assertIn('fora deste projeto', err_fora)
        finally:
            C.git(str(principal), 'worktree', 'remove', '--force', str(wt), checar=False)


if __name__ == '__main__':
    C.configurar_saida()
    unittest.main(verbosity=2)
