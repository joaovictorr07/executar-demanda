#!/usr/bin/env python3
"""Registra eventos de usuário de Antigravity (Gemini), Codex e Claude Code.

Grava uma linha JSON por fala em ~/.gemini/falas-usuario/AAAA-MM.jsonl (ou ~/.codex/... ou ~/.claude/...):
    {"em": ..., "session_id": ..., "tipo": "prompt", "texto": "<o que ele digitou>"}
    {"em": ..., "session_id": ..., "tipo": "resposta", "pergunta": ..., "resposta": ...,
     "opcoes": [...], "recomendada": ..., "texto": "<pergunta>: <resposta>"}

A skill executar-demanda (`decisao add --fonte usuario`, `aprovar-plano`) só aceita citação
que esteja comprovada aqui.
"""
import datetime
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import comum as C
C.configurar_saida()

def _determinar_dir_falas():
    env = os.environ.get('EXEC_DEMANDA_FALAS')
    if env:
        return os.path.normpath(os.path.expanduser(env))
    gemini_home = os.path.expanduser('~/.gemini')
    if os.path.isdir(gemini_home):
        return os.path.normpath(os.path.join(gemini_home, 'falas-usuario'))
    codex_home = os.environ.get('CODEX_HOME', os.path.expanduser('~/.codex'))
    if os.path.isdir(codex_home):
        return os.path.normpath(os.path.join(codex_home, 'executar-demanda', 'falas-usuario'))
    return os.path.normpath(os.path.expanduser('~/.claude/falas-usuario'))

DIR = _determinar_dir_falas()

NAO_E_FALA = ('<task-notification', '<agent-message', '<local-command-stdout',
              '<local-command-stderr', '<system-reminder', '<environment_context>',
              '<external_codex_apps_open_page>')
RECOMENDADA = ('(Recomendado)', '(Recomendada)', '(Recommended)')
GATILHOS_DEMANDA = ('executar-demanda', 'demanda.py', 'plano.md', 'analise.md', 'estado-atual.md',
                    'iniciar-onda', 'fechar-onda', 'revisao-onda', 'ajustes-usabilidade')

_RE_REPLY_XML = re.compile(
    r'^\s*<send_user_message_question_reply>\s*(.*?)\s*</send_user_message_question_reply>\s*$',
    re.DOTALL,
)
_RE_RESPOSTA_LINHA = re.compile(r'^A(\d+):\s*(.*)$')
_RE_COMPLETED_AT = re.compile(r'^Completed At:\s*(.+)$', re.MULTILINE)


def _parse_questions(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    if not isinstance(raw, list):
        return []
    return [q for q in raw if isinstance(q, dict)]


def _opcoes_e_recomendada(q):
    opcoes = [o['label'] if isinstance(o, dict) else str(o) for o in (q.get('options') or [])]
    recomendada = next((o for o in opcoes if any(m in o for m in RECOMENDADA)), None)
    return opcoes, recomendada


def _parse_question_reply_xml(texto, base):
    m = _RE_REPLY_XML.match(texto or '')
    if not m:
        return None
    try:
        itens = json.loads(m.group(1))
    except ValueError:
        return None
    if not isinstance(itens, list):
        return None
    linhas = []
    for item in itens:
        if not isinstance(item, dict):
            continue
        pergunta = str(item.get('question') or '').strip()
        resposta = str(item.get('answer') or '').strip()
        if not resposta:
            continue
        linhas.append(dict(base, tipo='resposta', pergunta=pergunta, resposta=resposta, notas='',
                           opcoes=[], recomendada=None,
                           texto=(pergunta + ': ' + resposta) if pergunta else resposta))
    return linhas or None


def eh_fala(texto):
    return isinstance(texto, str) and bool(texto.strip()) and not texto.lstrip().startswith(NAO_E_FALA)


def eh_projeto_relevante(dados):
    """Verifica se o evento pertence a um projeto/sessão com demanda ativa."""
    if os.environ.get('EXEC_DEMANDA_FALAS') or os.environ.get('EXEC_DEMANDA_RAIZ') or os.environ.get('EXEC_DEMANDA_AUTOTESTE'):
        return True

    # 1. Candidatos de diretórios (cwd e workspacePaths)
    candidatos = []
    cwd = dados.get('cwd')
    if cwd:
        candidatos.append(cwd)
    for wp in (dados.get('workspacePaths') or []):
        if wp and wp not in candidatos:
            candidatos.append(wp)

    for c in candidatos:
        cur = os.path.abspath(c)
        for _ in range(4):
            if any(os.path.isfile(os.path.join(cur, f)) for f in ('.execucao.json', 'PLANO.md', 'analise.md')):
                return True
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent

    # 2. Se o texto da fala ou ferramenta cita explicitamente a skill ou termos chave de demanda
    texto = dados.get('lastUserInput') or dados.get('prompt') or ''
    if not texto and dados.get('toolCall'):
        args = (dados.get('toolCall') or {}).get('args') or {}
        questions = _parse_questions(args.get('questions'))
        texto = ' '.join(q.get('question', '') for q in questions)
    texto_lower = texto.lower()
    if any(g in texto_lower for g in GATILHOS_DEMANDA):
        return True

    return False


def _sessao_ja_ativa(arq, session_id):
    """Verifica se a sessão já possui registros no arquivo do mês atual."""
    if not session_id or not os.path.isfile(arq):
        return False
    try:
        with open(arq, 'rb') as f:
            f.seek(0, os.SEEK_END)
            tamanho = f.tell()
            bloco = min(tamanho, 65536)
            f.seek(tamanho - bloco)
            conteudo = f.read().decode('utf-8', errors='ignore')
            sid_str = str(session_id)
            return (f'"session_id": "{sid_str}"' in conteudo or f'"session_id":"{sid_str}"' in conteudo)
    except Exception:
        pass
    return False


def _ja_registrado(arq, session_id, tipo, texto, turn_id=None):
    """Evita flooding por reentrância de PreInvocation e duplicação de respostas lidas do transcript."""
    if not os.path.isfile(arq):
        return False
    try:
        with open(arq, 'rb') as f:
            f.seek(0, os.SEEK_END)
            tamanho = f.tell()
            bloco = min(tamanho, 65536)
            f.seek(tamanho - bloco)
            linhas = f.read().decode('utf-8', errors='ignore').splitlines()
            if tamanho > bloco and linhas:
                linhas = linhas[1:]
            sid_str = str(session_id)
            for l in reversed(linhas):
                if not l.strip():
                    continue
                try:
                    reg = json.loads(l)
                except Exception:
                    continue
                if reg.get('session_id') != sid_str or reg.get('tipo') != tipo:
                    continue
                if tipo == 'prompt':
                    return reg.get('texto') == texto
                # Para tipo == 'resposta': se há turn_id (ex: step-<n> do transcript),
                # confere todas as entradas recentes desse passo; sem turn_id, confere a mais recente.
                if turn_id is not None:
                    if reg.get('turn_id') == turn_id and reg.get('texto') == texto:
                        return True
                else:
                    return reg.get('texto') == texto
    except Exception:
        pass
    return False


def _parse_respostas_content(content):
    """Extrai {indice_1based: texto_resposta} de um passo GENERIC/ASK_QUESTION do Antigravity."""
    respostas = {}
    atual = None
    for linha in (content or '').splitlines():
        m = _RE_RESPOSTA_LINHA.match(linha)
        if m:
            atual = int(m.group(1))
            respostas[atual] = [m.group(2).strip()]
        elif atual is not None:
            respostas[atual].append(linha.strip())
    return {k: '\n'.join(partes).strip() for k, partes in respostas.items() if '\n'.join(partes).strip()}


def _timestamp_passo(content, passo, fallback):
    m = _RE_COMPLETED_AT.search(content or '')
    if m:
        bruto = m.group(1).strip()
        try:
            datetime.datetime.fromisoformat(bruto)
            return bruto
        except ValueError:
            pass
    criado = passo.get('created_at')
    if isinstance(criado, str) and criado.strip():
        return criado.strip()
    return fallback


def _extrair_respostas_transcript(dados, base):
    """Lê respostas de ask_question concluídas no transcript.jsonl do Antigravity."""
    caminho = dados.get('transcriptPath')
    if not caminho or not os.path.isfile(caminho):
        return []
    try:
        with open(caminho, 'rb') as f:
            f.seek(0, os.SEEK_END)
            tamanho = f.tell()
            bloco = min(tamanho, 262144)
            f.seek(tamanho - bloco)
            linhas_raw = f.read().decode('utf-8', errors='replace').splitlines()
            if tamanho > bloco and linhas_raw:
                linhas_raw = linhas_raw[1:]
    except Exception:
        return []

    passos = []
    for ln in linhas_raw:
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
            if isinstance(obj, dict):
                passos.append(obj)
        except ValueError:
            continue

    linhas = []
    for i, passo in enumerate(passos):
        if passo.get('type') != 'PLANNER_RESPONSE':
            continue
        chamadas = passo.get('tool_calls') or []
        tc_ask = next((c for c in chamadas if isinstance(c, dict) and str(c.get('name', '')).split('.')[-1] == 'ask_question'), None)
        if not tc_ask:
            continue
        questions = _parse_questions((tc_ask.get('args') or {}).get('questions'))
        for j in range(i + 1, min(len(passos), i + 4)):
            resp = passos[j]
            if resp.get('type') == 'PLANNER_RESPONSE':
                break
            if resp.get('status') != 'DONE' or resp.get('type') not in ('GENERIC', 'ASK_QUESTION'):
                continue
            content = resp.get('content') or ''
            mapa = _parse_respostas_content(content)
            if not mapa:
                continue
            em = _timestamp_passo(content, resp, base['em'])
            step_idx = resp.get('step_index')
            turn_id = f'step-{step_idx}' if step_idx is not None else f'step-{j}'
            for k in sorted(mapa):
                resposta = mapa[k]
                q = questions[k - 1] if 0 <= k - 1 < len(questions) else {}
                pergunta = q.get('question', '')
                opcoes, recomendada = _opcoes_e_recomendada(q)
                linhas.append(dict(
                    base,
                    em=em,
                    turn_id=turn_id,
                    tipo='resposta',
                    pergunta=pergunta,
                    resposta=resposta,
                    notas='',
                    opcoes=opcoes,
                    recomendada=recomendada,
                    texto=(pergunta + ': ' + resposta) if pergunta else resposta,
                ))
            break
    return linhas


def registros(dados):
    if not isinstance(dados, dict):
        return []

    # Extrai metadados compatíveis com Antigravity (camelCase), Codex e Claude Code
    session_id = dados.get('session_id') or dados.get('conversationId')
    turn_id = dados.get('turn_id') or dados.get('stepIdx')
    cwd = dados.get('cwd')
    if not cwd and dados.get('workspacePaths'):
        cwd = dados['workspacePaths'][0]
    if not cwd:
        cwd = os.getcwd()

    if not session_id or not cwd:
        return []

    base = {
        'em': datetime.datetime.now().astimezone().isoformat(timespec='microseconds'),
        'session_id': str(session_id),
        'turn_id': str(turn_id) if turn_id is not None else None,
        'cwd': os.path.abspath(cwd)
    }

    evento = dados.get('hook_event_name') or dados.get('hookEventName')
    linhas = []

    # 1. Prompt do usuário (Claude Code / Codex via UserPromptSubmit)
    if evento == 'UserPromptSubmit' and eh_fala(dados.get('prompt')):
        convertidas = _parse_question_reply_xml(dados['prompt'], base)
        linhas.extend(convertidas if convertidas else [dict(base, tipo='prompt', texto=dados['prompt'])])
        return linhas

    # 2. Prompt do usuário no Antigravity / Gemini (PreInvocation via lastUserInput)
    if (evento == 'PreInvocation' or (evento is None and 'lastUserInput' in dados and not dados.get('toolCall'))) and eh_fala(dados.get('lastUserInput')):
        convertidas = _parse_question_reply_xml(dados['lastUserInput'], base)
        linhas.extend(convertidas if convertidas else [dict(base, tipo='prompt', texto=dados['lastUserInput'])])

    # 3. Resposta de pergunta interativa (PostToolUse)
    # Suporta:
    # - Antigravity: ask_question (via transcriptPath ou toolResponse quando disponível)
    # - Codex: request_user_input
    # - Claude Code: AskUserQuestion
    tool_name = dados.get('tool_name') or (dados.get('toolCall') or {}).get('name') or ''
    tool_suffix = tool_name.split('.')[-1]

    respostas_tool = []
    if (evento in ('PostToolUse', None) or dados.get('toolCall')) and tool_suffix in ('request_user_input', 'AskUserQuestion', 'ask_question'):
        entrada = dados.get('tool_input') or (dados.get('toolCall') or {}).get('args') or {}
        saida = dados.get('tool_response') or dados.get('toolResponse') or {}
        if isinstance(saida, str):
            try:
                saida = json.loads(saida)
            except ValueError:
                saida = {'content': saida}

        if not isinstance(saida, dict):
            saida = {}

        respostas = saida.get('answers')
        questions = _parse_questions(entrada.get('questions'))

        # Caso Codex / formato estruturado: {answers: {question_id: {answers: ['...']} | '...'}}
        if isinstance(respostas, dict):
            for q in questions:
                qid = q.get('id') or q.get('question')
                resposta = respostas.get(qid)
                texto = ''
                if isinstance(resposta, dict):
                    valores = resposta.get('answers') or []
                    if isinstance(valores, list):
                        texto = '; '.join(str(v) for v in valores if str(v).strip())
                elif isinstance(resposta, str):
                    texto = resposta.strip()

                if not texto:
                    continue
                pergunta = q.get('question', '')
                opcoes, recomendada = _opcoes_e_recomendada(q)
                respostas_tool.append(dict(base, tipo='resposta', pergunta=pergunta, resposta=texto, notas='',
                                           opcoes=opcoes, recomendada=recomendada, texto=pergunta + ': ' + texto))

        # Caso Claude Code / formato direto com content
        elif isinstance(saida.get('content'), str) and saida.get('content').strip():
            texto = saida['content'].strip()
            for q in questions:
                pergunta = q.get('question', '')
                opcoes, recomendada = _opcoes_e_recomendada(q)
                respostas_tool.append(dict(base, tipo='resposta', pergunta=pergunta, resposta=texto, notas='',
                                           opcoes=opcoes, recomendada=recomendada, texto=pergunta + ': ' + texto))

    linhas.extend(respostas_tool)

    # 4. Antigravity: PostToolUse não inclui toolResponse no stdin, então extraímos do transcriptPath
    # tanto em PostToolUse quanto em PreInvocation/PostInvocation.
    if not respostas_tool and dados.get('transcriptPath') and evento in ('PreInvocation', 'PostToolUse', 'PostInvocation', None):
        linhas.extend(_extrair_respostas_transcript(dados, base))

    return linhas


def main():
    C.configurar_saida()

    def responder_hook():
        # Contrato de hook do Antigravity/Gemini: sempre retornar um objeto JSON no stdout
        print('{}')

    try:
        dados = json.load(sys.stdin)
    except Exception:
        try:
            # Fallback seguro para buffer em UTF-8 direto
            dados = json.loads(sys.stdin.buffer.read().decode('utf-8', errors='replace'))
        except Exception:
            responder_hook()
            return

    if not isinstance(dados, dict):
        responder_hook()
        return

    session_id = dados.get('session_id') or dados.get('conversationId')
    os.makedirs(DIR, exist_ok=True)
    arq = os.path.join(DIR, datetime.date.today().strftime('%Y-%m') + '.jsonl')

    # Filtragem de escopo: ignorar projetos e sessões não pertinentes à demanda
    if not (os.environ.get('EXEC_DEMANDA_FALAS') or os.environ.get('EXEC_DEMANDA_RAIZ') or os.environ.get('EXEC_DEMANDA_AUTOTESTE')):
        if not _sessao_ja_ativa(arq, session_id) and not eh_projeto_relevante(dados):
            responder_hook()
            return

    linhas = registros(dados)
    if not linhas:
        responder_hook()
        return

    with C.trava(arq):
        novas = []
        vistos_lote = set()
        for linha in linhas:
            chave_lote = (linha.get('session_id'), linha.get('tipo'), linha.get('turn_id'), linha.get('texto'))
            if chave_lote in vistos_lote:
                continue
            if not _ja_registrado(arq, linha.get('session_id'), linha.get('tipo'), linha.get('texto'), linha.get('turn_id')):
                vistos_lote.add(chave_lote)
                novas.append(linha)
        if novas:
            with open(arq, 'a', encoding='utf-8') as fh:
                for linha in novas:
                    fh.write(json.dumps(linha, ensure_ascii=False) + '\n')

    responder_hook()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('executar-demanda: falha no registro: ' + str(exc), file=sys.stderr)
        try:
            print('{}')
        except Exception:
            pass
