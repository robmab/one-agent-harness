"""Guarda de credenciales y del cierre para Claude Code (hook PreToolUse): bloquea antes de que pase.

Uso:
    py -3 guard.py --hook     # lo lanza el hook: lee el JSON de la herramienta por stdin
    py -3 guard.py --test     # autoprueba

Bloquea una URL con usuario:contraseña@ en las órdenes de terminal y en lo que se escribe en ficheros (los
huecos <x>, ***, {x} y $X valen). En sesiones reales lo hicieron las tres herramientas al probar contra una
base de datos, con la regla escrita en un .md: mejor una comprobación que una frase. El resto de herramientas
no tiene hook; ahí lo cubren el router y el sensor.

Y lanzar el revisor, o preguntar por el repaso, antes de que el usuario haya cerrado: mira sus 3 últimos
mensajes (y lo que contestó con la herramienta de preguntas) en el log de la sesión; si no lo encuentra, deja
pasar. Con solo el último mensaje bloqueaba la pregunta del repaso cuando el usuario, ya cerrado, preguntaba
otra cosa antes. En sesiones reales el agente lo lanzaba al acabar cada tarea, con la regla en el router. También lee lo
que manda Copilot CLI (toolName, toolArgs, sessionId), si lo enganchas ahí.
Con HARNESS_UNATTENDED=1 (lo pone factory/intake.py) no mira el cierre: no hay usuario que diga "cerramos",
y el encargo ya dice cuándo cerrar. Las credenciales se siguen bloqueando.
También un comando que imprime la contraseña o la compara con un texto (print(url.password), print(pwd == "…")):
en una sesión real, un script que leía la conexión la dejó así en el log.
Y escribir, con las herramientas de ficheros, en una ruta de FORBIDDEN_PATHS (vacía de serie): lo que no tiene
vuelta atrás, como la doc de un equipo fuera de git. En una sesión real el agente editó una por error.
Y git: add, commit y push (y tocar ramas) salvo que el usuario lo acabe de pedir con esas palabras («haz el
commit», "do the commit"). En una sesión real el agente hizo push tras «haz el pull» y commit tras «código +
commit», que era el mensaje. Sin log, sin permiso. Y, en OpenCode, editar un fichero del proyecto con ⚪ en el
título de la sesión (el plan, esperando el sí): el aviso de check.py solo llegaba después de escribir.
Y lo que no tiene vuelta atrás: git restore, clean, stash drop y checkout -- <fichero>, y borrar carpetas enteras fuera de
temporales, cachés y lo del build, salvo que el usuario lo pida. --test también falla si el router de Claude pasa de ROUTER_MAX.
"""
import json
import os
import re
import sqlite3
import sys

URL_CON_CLAVE = re.compile(r'\b[a-z][a-z0-9+.-]*://[^\s:/@"\'`]+:(?!\*+@|<[^>]*>@|\{[^}]*\}@|\$\w+@)[^\s@"\'`/]+@')
AVISO = ('guard: bloqueado, lleva una URL con usuario y contraseña, o imprime la contraseña. Lee la conexión de la configuración del '
         'proyecto sin imprimirla (como mucho el nombre de la BD). Si de verdad hace falta, pide que lo haga el usuario.')
PASSWORD_PRINTED = re.compile(r'print\([^\n]*(?:\.password\b|\b(?:pwd|passw\w*|clave|contrase\w*)\b)|\b(?:pwd|passw\w*|clave|contrase\w*)\b\s*[!=]=', re.I)
# lo que dice el usuario al cerrar: "cierro", "terminamos" (también "temrinamos"), "acabamos", "commit", "PR", "revísalo"
CIERRE = re.compile(r'cierr|cerra|\btermin(?!al)|temrin|acab|commit|\bpr\b|pull request|revis|reviewer', re.I)
SIN_ADJUNTOS = re.compile(r'<(?:system[-_])?reminder>|<current_datetime>')
AVISO_CIERRE = ('guard: bloqueado, {que} sin que el usuario haya cerrado la sesión. El revisor y la pregunta del '
                'repaso van solo al cierre, cuando él lo diga (o lo pida antes de un commit o PR). Sigue con lo tuyo.')
# TUNE: rutas en las que no se escribe nunca (con / y en minúsculas), p. ej. '/docs/equipo/'; vacía = apagado
FORBIDDEN_PATHS = ()
AVISO_RUTA = ('guard: bloqueado, escribir en {que}: esa carpeta no se toca (FORBIDDEN_PATHS). Si hace falta un '
              'cambio, díselo al usuario.')


def args(entrada):
    """Los argumentos de la herramienta, de Claude (tool_input) o de Copilot CLI (toolArgs, a veces como texto JSON)."""
    t = entrada.get('tool_input') or entrada.get('toolArgs') or {}
    if isinstance(t, str):
        try:
            t = json.loads(t)
        except ValueError:
            t = {'command': t}
    return t if isinstance(t, dict) else {}


def texts(entrada):
    """Lo que la herramienta va a ejecutar o escribir."""
    t = args(entrada)
    sale = [t.get(k) for k in ('command', 'content', 'new_string', 'new_str', 'newString', 'file_text') if isinstance(t.get(k), str)]
    sale += [e.get('new_string', '') for e in t.get('edits') or [] if isinstance(e, dict)]
    return sale


def blocked(entrada):
    orden = args(entrada).get('command')
    return (any(URL_CON_CLAVE.search(t) for t in texts(entrada))
            or isinstance(orden, str) and bool(PASSWORD_PRINTED.search(orden)))


def tool(entrada):
    return entrada.get('tool_name') or entrada.get('toolName') or ''


def is_reviewer(entrada):
    t = args(entrada)
    tipo = t.get('subagent_type') or t.get('agent_type') or t.get('agent') or ''   # agent: el subagent de OpenCode
    return tool(entrada) in ('Agent', 'Task', 'task', 'subagent') and 'reviewer' in tipo


def is_retro_question(entrada):
    return (tool(entrada) in ('AskUserQuestion', 'ask_user', 'question')
            and bool(re.search(r'repaso|\bretro\b', json.dumps(args(entrada), ensure_ascii=False), re.I)))


def opencode_messages(sid):
    """Los mensajes del usuario en una sesión de OpenCode (su base de datos), con lo que contestó a sus preguntas."""
    db = os.path.expanduser('~/.local/share/opencode/opencode.db')
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        filas = con.execute('select id, type, data from session_message where session_id = ? order by seq', (sid,)).fetchall()
        partes = {}
        try:
            # las versiones nuevas guardan las llamadas en session_part, con content vacío
            for mid, data in con.execute("select message_id, data from session_part where session_id = ? and type = 'tool'"
                                         " and json_extract(data, '$.name') = 'question' order by ordinal", (sid,)):
                partes.setdefault(mid, []).append(json.loads(data))
        except sqlite3.OperationalError:
            pass   # las versiones antiguas no tienen session_part
    except sqlite3.Error:
        return []
    finally:
        con.close()
    mensajes = []
    for mid, tipo, data in filas:
        d = json.loads(data)
        if tipo == 'user':
            mensajes.append(d.get('text') or '')
        elif tipo == 'assistant' and mensajes:
            for c in d.get('content') or partes.get(mid, []):
                if isinstance(c, dict) and c.get('type') == 'tool' and c.get('name') == 'question':
                    st = c.get('state') or {}   # el resultado, en output o (las versiones nuevas) en partes de content
                    mensajes[-1] += '\n' + (st.get('output') or ' '.join(
                        p.get('text', '') for p in st.get('content') or [] if isinstance(p, dict)))
    return mensajes


def users_last(entrada, n=3):
    """Sus n últimos mensajes y lo que contestó con la herramienta de preguntas; None si no hay log."""
    if entrada.get('opencode_session'):   # lo manda el plugin guard.ts
        mensajes = opencode_messages(entrada['opencode_session'])
        return '\n'.join(SIN_ADJUNTOS.split(m)[0] for m in mensajes[-n:]) if mensajes else None
    sid = entrada.get('sessionId')
    ruta = entrada.get('transcript_path') or (sid and os.path.expanduser(f'~/.copilot/session-state/{sid}/events.jsonl'))
    if not ruta or not os.path.exists(ruta):
        return None
    mensajes, preguntas = [], set()
    with open(ruta, encoding='utf-8', errors='replace') as f:
        for linea in f:
            try:
                e = json.loads(linea)
            except ValueError:
                continue
            d = e.get('data') or {}
            if e.get('type') == 'user' and not e.get('isSidechain'):   # Claude: texto suyo, o respuestas a preguntas
                c = (e.get('message') or {}).get('content')
                if isinstance(c, str):
                    mensajes.append(c)
                elif isinstance(c, list) and any(p.get('type') == 'text' for p in c if isinstance(p, dict)):
                    mensajes.append(' '.join(p.get('text', '') for p in c if isinstance(p, dict) and p.get('type') == 'text'))
                elif isinstance(e.get('toolUseResult'), dict) and 'answers' in e['toolUseResult'] and mensajes:
                    mensajes[-1] += '\n' + json.dumps(e['toolUseResult']['answers'], ensure_ascii=False)
            elif e.get('type') == 'user.message' and not d.get('source'):   # Copilot CLI; con source, un encargo a un subagente
                mensajes.append(d.get('content') or '')
            elif e.get('type') == 'tool.execution_start' and d.get('toolName') == 'ask_user':
                preguntas.add(d.get('toolCallId'))
            elif e.get('type') == 'tool.execution_complete' and d.get('toolCallId') in preguntas and mensajes:
                mensajes[-1] += '\n' + str((d.get('result') or {}).get('content', ''))
    # sin los adjuntos que la herramienta pega detrás (<reminder>…): ahí cualquier palabra haría de "cierre"
    return '\n'.join(SIN_ADJUNTOS.split(m)[0] for m in mensajes[-n:]) if mensajes else None


def forbidden_path(entrada, rutas=None):
    """El fichero, si se va a escribir en una ruta prohibida."""
    t = args(entrada)
    ruta = t.get('file_path') or t.get('path') or t.get('filePath') or ''
    if not isinstance(ruta, str) or 'command' in t or not texts(entrada):
        return None
    ruta = '/' + ruta.replace('\\', '/').lower()
    return ruta.rsplit('/', 1)[-1] if any(r in ruta for r in (FORBIDDEN_PATHS if rutas is None else rutas)) else None


# git: en una sesión real, `git push` tras «haz el pull», y `git add` + `git commit` tras «código + commit» (era el mensaje)
# solo git en posición de orden (al principio, tras ; && | o dentro de $( ) y bash -c): un grep o un script con «git commit» en el texto no lo ejecuta
GIT = re.compile(r'(?:^|[;&|\n(`{]|\$\(|(?<!\S)-c\s+["\'])\s*(?:\w+=\S*\s+)*git\b(?:\s+(?:-C\s+(?:"[^"]*"|\'[^\']*\'|\S+)|-c\s+\S+|--[\w-]+(?:=\S+)?))*\s+'
                 r'(add|commit|push|rebase|merge|cherry-pick|reset|switch|checkout|branch|tag|restore|clean|stash)\b(?!-)([^;&|\n]*)', re.I)   # merge-base solo lee
# la petición, en español o en inglés: «haz el commit», "do the commit"; «dame el mensaje de commit» no lo es
# el cuerpo de un heredoc es texto, no órdenes
HEREDOC = re.compile(r'<<-?\s*([\'"]?)(\w+)\1[^\n]*\n.*?\n\s*\2[ \t]*(?=\n|$)', re.S)
ASKS_COMMIT = re.compile(r'\b(?:do|make|run|haz|hazme|hazlo|lanza|ejecuta)\b(?:(?!message|mensaje)[^.\n?]){0,25}\bcommit'
                         r'|\bgo ahead and commit|\bcommitea|\bgit (?:add|commit)\b', re.I)
ASKS_PUSH = re.compile(r'\b(?:do|run|haz|hazme|hazlo|lanza|ejecuta)\b(?:(?!message|mensaje)[^.\n?]){0,25}\bpush'
                       r'|\bgo ahead and push|\bpush (?:it|them|this) (?:to|up)\b|\bpush the changes\b|\bpushea|\bgit push\b'
                       r'|\bs[uú]b(?:e|ir)\w*\b(?:(?!mensaje|message)[^.\n?]){0,30}\b(?:repo|remoto|github|gitlab|origin)\b', re.I)
ASKS_BRANCH = re.compile(r'\b(?:reset|rebase|merge|cherry|checkout|switch|branch|rama|tag|revert|undo|revi[eé]rt|desh[aá]z|deshacer)', re.I)
# lo que tira cambios sin commitear no tiene vuelta atrás
ASKS_DISCARD = re.compile(ASKS_BRANCH.pattern + r'|\b(?:discard|delete|remove|clean|drop|restore|stash|rest[aá]ur|desc[aá]rt|b[oó]rr|el[ií]min|l[ií]mpi|qu[ií]t[aeo])'
                          r'|as it was|como estaba|como antes', re.I)
AVISO_DESCARTE = ('guard: bloqueado, {que}: tira cambios sin commitear y no hay vuelta atrás. Si el cambio es tuyo, deshazlo editando '
                  'el fichero; si no, di qué se perdería y espera a que el usuario lo pida («deshazlo», «descártalo», «bórralo»).')
AVISO_GIT = ('guard: bloqueado, {que}: Git es del usuario. Pásale el mensaje de commit y que lo ejecute él; solo se '
             'ejecuta si te lo acaba de pedir con esas palabras («haz el commit», «haz el push»).')
# OpenCode: el plan esperando el sí del usuario (⚪ en el título); el aviso de check.py llegaba después de escribir
OPENCODE_WRITES = ('write', 'edit', 'multiedit', 'patch', 'apply_patch')
AVISO_ESPERA = ('guard: bloqueado, editar {que} con ⚪ en el título: estás esperando el sí del usuario al plan. Si ya te '
                'lo ha dado, cambia el ⚪ por 🔵 (renombra la sesión) y repite; si no, espera. Los scripts de prueba, en la carpeta temporal.')


# lo entrecomillado de una búsqueda no son órdenes: un grep "a|git reset" se bloqueaba por su propio patrón
SEARCH = re.compile(r'''(?:^|(?<=[;&|\n(]))[ \t]*(?:git[ \t]+)?(?:grep|egrep|rg|findstr|Select-String|sls)\b(?:"[^"\n]*"|'[^'\n]*'|[^;&|\n'"])*''', re.I)
QUOTED = re.compile(r""""[^"\n]*"|'[^'\n]*'""")


def blank_searches(orden):
    """La orden sin lo que va entre comillas en sus búsquedas; lo que ejecuta ($( ) o `) se queda."""
    if re.search(r'''\\["']|`["']''', orden):   # con comillas escapadas no se sabe dónde acaba cada una: no se toca nada
        return orden
    return SEARCH.sub(lambda m: QUOTED.sub(lambda q: q[0] if '$(' in q[0] or '`' in q[0] else '""', m[0]), orden)


DISCARDS = ('restore', 'clean', 'stash', 'checkout --')


def git_unasked(entrada, ultimo=None):
    """La orden de git que toca el repo (add, commit, push, ramas) sin que el usuario la pida; sin log, también."""
    orden = args(entrada).get('command')
    if not isinstance(orden, str):
        return None
    tocan = []
    for verbo, resto in GIT.findall(blank_searches(HEREDOC.sub('\n', orden))):
        verbo = verbo.lower()
        if verbo == 'branch' and not re.search(r'\s-[dDmMcCf]\b|--(?:delete|move|copy|force)\b', resto):
            continue   # listar, o --contains: lo pide el router
        if verbo == 'checkout' and re.search(r'(?:^|\s)--(?:\s|$)', resto):
            verbo = 'checkout --'   # deshacer un fichero, no cambiar de rama
        if verbo == 'tag' and re.match(r'\s*(?:$|-l\b|--list\b)', resto):
            continue
        if (verbo == 'stash' and not re.match(r'\s+(?:drop|clear)\b', resto)
                or verbo == 'clean' and re.search(r'\s(?:-[a-z]*n[a-z]*|--dry-run)(?!\S)', resto)
                or verbo == 'restore' and re.search(r'\s(?:--staged|-S)\b', resto) and not re.search(r'\s(?:--worktree|-W)\b', resto)):
            continue   # guardar, simular o sacar del índice: no se pierde nada
        tocan.append(verbo)
    if not tocan:
        return None
    ultimo = (users_last(entrada) if ultimo is None else ultimo) or ''
    for verbo in tocan:
        permiso = (ASKS_COMMIT if verbo in ('add', 'commit') else ASKS_PUSH if verbo == 'push' else
                   ASKS_DISCARD if verbo in DISCARDS else ASKS_BRANCH)
        # pedir el push («súbelo al repo») ya trae el add y el commit
        if not permiso.search(ultimo) and not (verbo in ('add', 'commit') and ASKS_PUSH.search(ultimo)):
            return f'git {verbo}'
    return None


# borrar carpetas enteras: temporales, cachés y lo que genera el build, sí; el resto, si el usuario lo pide
DELETES = re.compile(r'(?:^|[;&|\n(`{]|\$\()\s*(?:sudo\s+)?(?:rm|Remove-Item|ri|rd|rmdir|del)\b([^;&|\n]*)', re.I)
RECURSIVE = re.compile(r'(?<!\S)(?:-[rfvid]*r[rfvid]*(?!\w)|-rec\w*|--recursive|/s)(?!\w)', re.I)
DISPOSABLE = re.compile(r'(?<![a-z])te?mp(?![a-z])|scratchpad|__pycache__|\.pytest_cache|\.cache|node_modules|(?:^|[\\/])(?:dist|build|coverage)[\\/]?$', re.I)
TO_TEMP = re.compile(r'\b(?:cd|pushd|Set-Location|Push-Location)\s+\S*(?:(?<![a-z])te?mp(?![a-z])|scratchpad)', re.I)


def folder_delete(entrada, ultimo=None):
    """Un borrado recursivo fuera de los temporales sin que el usuario lo pida. Una variable ($x) no se sabe qué es: pasa."""
    orden = args(entrada).get('command')
    if not isinstance(orden, str):
        return None
    orden = blank_searches(HEREDOC.sub('\n', orden))
    for resto in DELETES.findall(orden):
        if not RECURSIVE.search(resto):
            continue
        rutas = [p.strip('"\'') for p in re.findall(r'"[^"]*"|\'[^\']*\'|\S+', re.sub(r'\d?>\S*', '', resto)) if not re.match(r'-|/[sq]$', p, re.I)]
        serias = [p for p in rutas if not DISPOSABLE.search(p) and (not p.startswith('$') or re.match(r'\$(?:HOME|env:USERPROFILE)', p, re.I))]
        if serias and not TO_TEMP.search(orden):
            ultimo = users_last(entrada) if ultimo is None else ultimo
            return None if ASKS_DISCARD.search(ultimo or '') else f'borrar entera {serias[0]}'
    return None


def opencode_title(sid):
    db = os.path.expanduser('~/.local/share/opencode/opencode.db')
    if not os.path.exists(db):
        return ''
    con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        fila = con.execute('select title from session_v2 where id = ?', (sid,)).fetchone()
    except sqlite3.Error:
        return ''
    finally:
        con.close()
    return (fila[0] or '') if fila else ''


def waiting_edit(entrada, titulo=None):
    """El fichero, si se va a editar uno del proyecto (no uno temporal) con ⚪ en el título de OpenCode."""
    if not entrada.get('opencode_session') or tool(entrada) not in OPENCODE_WRITES:
        return None
    t = args(entrada)
    ruta = t.get('filePath') or t.get('file_path') or t.get('path') or ''
    if not isinstance(ruta, str) or not ruta:
        return None
    ruta = '/' + ruta.replace('\\', '/').lower()
    if any(r in ruta for r in ('/temp/', '/tmp/')):
        return None
    titulo = opencode_title(entrada['opencode_session']) if titulo is None else titulo
    return ruta.rsplit('/', 1)[-1] if titulo.startswith('⚪') else None


def too_early(entrada, ultimo=None):
    que = 'lanzar el revisor' if is_reviewer(entrada) else 'preguntar por el repaso' if is_retro_question(entrada) else None
    if not que or os.environ.get('HARNESS_UNATTENDED') == '1':   # una sesión de la fábrica: el encargo dice cuándo cerrar
        return None
    # la pregunta del repaso va la última, tras los arreglos del revisor: el «commit» quedaba 5 mensajes atrás en una sesión real
    ultimo = users_last(entrada, 3 if is_reviewer(entrada) else 8) if ultimo is None else ultimo
    return None if ultimo is None or CIERRE.search(ultimo) else que


def hook_mode():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return 0
    pronto, ruta = too_early(entrada), forbidden_path(entrada)
    espera = None if pronto or ruta else waiting_edit(entrada)
    git = None if pronto or ruta or espera else git_unasked(entrada) or folder_delete(entrada)
    aviso = (AVISO if blocked(entrada) else AVISO_CIERRE.format(que=pronto) if pronto else
             AVISO_RUTA.format(que=ruta) if ruta else AVISO_ESPERA.format(que=espera) if espera else
             (AVISO_GIT if git.startswith('git ') and git[4:] not in DISCARDS else AVISO_DESCARTE).format(que=git) if git else None)
    if aviso:
        print(aviso, file=sys.stderr)
        # 2 bloquea en las dos: Claude le pasa al modelo el stderr; Copilot CLI, el permissionDecisionReason
        print(json.dumps({'permissionDecision': 'deny', 'permissionDecisionReason': aviso}, ensure_ascii=False))
        return 2
    return 0


ROUTER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), 'claude', 'CLAUDE.md')
ROUTER_MAX = 9000   # Claude Code corta a 10.000 caracteres lo que mete un hook


def selftest():
    clave = 'se' + 'creto'   # montada al vuelo: este fichero no lleva ninguna credencial escrita
    url = 'postgresql://app:' + clave + '@localhost:5432/bd'
    casos = [
        ({'tool_input': {'command': f'psql "{url}"'}}, True),
        ({'tool_input': {'content': f"DSN = '{url}'\n"}}, True),
        ({'tool_input': {'edits': [{'new_string': f'x = "{url}"'}]}}, True),
        ({'tool_input': {'content': 'url = "postgresql://<usuario>:<clave>@host/bd"'}}, False),
        ({'tool_input': {'content': 'url = "postgresql://app:***@host/bd"'}}, False),
        ({'tool_input': {'command': 'git log --oneline -5'}}, False),
        ({'tool_input': {'command': "usuario, pwd = m.groups()\nprint('ok:', pwd == 'x')"}}, True),
        ({'tool_input': {'command': 'print(make_url(url).password)'}}, True),
        ({'tool_input': {'command': 'print(make_url(url).database)'}}, False),
    ]
    fallos = [f'caso {i}: esperaba {"bloqueo" if espera else "paso"}' for i, (e, espera) in enumerate(casos, 1)
              if blocked(e) != espera]
    # el cierre: (herramienta, lo último del usuario, ¿bloquea?)
    revisor = {'tool_name': 'Agent', 'tool_input': {'subagent_type': 'reviewer', 'prompt': 'Alcance: …'}}
    repaso = {'tool_name': 'AskUserQuestion', 'tool_input': {'questions': [{'question': '¿Quieres el repaso del harness?'}]}}
    cierre = [
        (revisor, 'y el icono lo quitamos', True),
        (revisor, 'temrinamos sesion', False),
        (revisor, 'lanza esto en la terminal', True),   # "terminal" no es cerrar
        (repaso, 'ponle más ancho al cliente', True),
        (repaso, 'vale, cerramos', False),
        (revisor, None, False),   # sin log, deja pasar
        ({'tool_name': 'subagent', 'tool_input': {'agent': 'reviewer'}}, 'y el icono lo quitamos', True),   # OpenCode
        ({'tool_name': 'Agent', 'tool_input': {'subagent_type': 'general-purpose'}}, 'hola', False),
    ]
    fallos += [f'cierre {i}: esperaba {"bloqueo" if espera else "paso"}' for i, (e, ultimo, espera) in enumerate(cierre, 1)
               if bool(too_early(e, ultimo)) != espera]
    os.environ['HARNESS_UNATTENDED'] = '1'   # una sesión de la fábrica: el revisor pasa sin un "cerramos"
    fallos += [] if too_early(revisor, 'y el icono lo quitamos') is None else ['desatendida: esperaba paso']
    del os.environ['HARNESS_UNATTENDED']
    # rutas prohibidas, con una puesta solo para la prueba: (herramienta, ¿bloquea?)
    rutas = [
        ({'tool_name': 'Edit', 'tool_input': {'file_path': r'C:\x\docs\equipo\a.md', 'new_string': 'y'}}, True),
        ({'tool_name': 'Read', 'tool_input': {'file_path': r'C:\x\docs\equipo\a.md'}}, False),
        ({'tool_name': 'Edit', 'tool_input': {'file_path': r'C:\x\docs\otra\a.md', 'new_string': 'y'}}, False),
    ]
    fallos += [f'ruta {i}: esperaba {"bloqueo" if espera else "paso"}' for i, (e, espera) in enumerate(rutas, 1)
               if bool(forbidden_path(e, ('/docs/equipo/',))) != espera]
    # el ⚪ en OpenCode: (entrada, título, ¿bloquea?)
    oc = lambda ruta, nombre='edit': {'tool_name': nombre, 'opencode_session': 's', 'tool_input': {'filePath': ruta}}
    espera = [
        (oc(r'C:\repo\src\a.py'), '⚪ 1234 · Buscador', True),
        (oc(r'C:\repo\src\a.py'), '1234 · Buscador', False),
        (oc(r'D:\Temp\prueba.py', 'write'), '⚪ 1234 · Buscador', False),
        (oc(r'C:\repo\src\a.py', 'read'), '⚪ 1234 · Buscador', False),
        ({'tool_name': 'Edit', 'tool_input': {'file_path': r'C:\repo\a.py'}}, '⚪ x', False),   # Claude: sin título que leer
    ]
    fallos += [f'espera {i}: esperaba {"bloqueo" if bloquea else "paso"}' for i, (e, titulo, bloquea) in enumerate(espera, 1)
               if bool(waiting_edit(e, titulo)) != bloquea]
    # git: (orden, lo último del usuario, ¿bloquea?); '' es sin log
    git = [
        ('git push origin main', 'haz el pull', True),
        ('git pull', 'haz el pull', False),
        ('git add . ; git commit -m "x"', 'como hemos descubierto más casos, código + commit', True),
        ('git -C sub commit -m x', 'hazme commit en los dos repos', False),
        ('git commit -m x', 'do the commit in both repos', False),
        ('git reset HEAD~1', 'no hagas tú el commit, reviértelo', False),
        ('git commit -m x', 'dame el mensaje de commit', True),
        ('git push', 'pásame el mensaje, ya hago yo el push', True),
        ('git status --short; git diff --stat', '¿y esto?', False),
        ('git branch --contains abc123', '¿dónde está?', False),
        ('git merge-base --is-ancestor abc HEAD', '', False),   # solo lee
        ('git merge origin/b', '', True),
        ('git checkout -- src/a.py', 'deja ese fichero como estaba', False),
        ('git checkout main', 'mira esto', True),
        ('git commit -m x', '', True),
        ('git log --oneline -5', '', False),
        ('grep -n "git commit -m x" guard.py', '', False),   # el texto de un grep no se ejecuta
        ("py -3 -c \"print('git push origin main')\"", '', False),
        ("py -3 - <<'EOF'\ncasos = [\n    ('git commit -m x', True),\n]\nEOF\necho fin", '', False),
        ('grep -n "git push \\*\\|git reset --hard\\|rm -rf" opencode.jsonc', '', False),
        ('Select-String -Pattern "push|git reset" a.md', '', False),
        ("cd x && rg 'a;git commit' .", '', False),
        ('grep x f | git push', '', True),
        ('grep "x" f && git push', '', True),
        ('grep "$(git push)" f', '', True),
        ('powershell -Command "cd x; git push"', '', True),
        ('grep don\\\'t f; git push; echo \\\'', '', True),
        ('Select-String "a\\" f; git push; echo "x"', '', True),
        ('cd repo && git commit -m x', '', True),
        ('GIT_CONFIG_COUNT=1 git push', '', True),
        ('(cd repo; git push)', '', True),
        ('bash -c "git push"', '', True),
        ('git add -A; git commit -m x; git push', 'si quieres pusheame los cambios', False),
        ('git commit -m x', 'puedes subirlo al repo', False),
        ('git checkout -- a.py', 'sigue con lo otro', True),
        ('git restore .', 'sigue con lo otro', True),
        ('git restore a.py', 'descártalo', False),
        ('git restore --staged a.py', '', False),
        ('git clean -fd', '', True),
        ('git clean -nd', '', False),
        ('git clean -fd', 'límpialo', False),
        ('git stash drop', '', True),
        ('git stash list', '', False),
    ]
    fallos += [f'git {i}: esperaba {"bloqueo" if bloquea else "paso"}' for i, (orden, ultimo, bloquea) in enumerate(git, 1)
               if bool(git_unasked({'tool_input': {'command': orden}}, ultimo)) != bloquea]
    borrados = [
        ('rm -rf src', '', True),
        ('rm -rf src', 'bórrala', False),
        ('rm -rf dist', '', False),
        ('Remove-Item -Recurse -Force src', '', True),
        ('Remove-Item -Force src\\a.pyc', '', False),
        ('rm -rf src/templates', '', True),   # «temp» no es «templates»
        ('Remove-Item -Recurse $env:TEMP\\x', '', False),
        ('rm -r "$S/x"', '', False),
        ('cd /tmp/x && rm -rf out', '', False),
        ('rm a.txt', '', False),
        ('grep "x; rm -rf src" f', '', False),
    ]
    fallos += [f'borrado {i}: esperaba {"bloqueo" if bloquea else "paso"}' for i, (orden, ultimo, bloquea) in enumerate(borrados, 1)
               if bool(folder_delete({'tool_input': {'command': orden}}, ultimo)) != bloquea]
    with open(ROUTER, encoding='utf-8') as f:
        largo = len(f.read())
    fallos += [] if largo <= ROUTER_MAX else [f'claude/CLAUDE.md tiene {largo} caracteres (tope {ROUTER_MAX}): con 10.000, Claude solo recibe un avance. Pasa detalle a una skill o a closing.md']
    total = len(casos) + len(cierre) + len(rutas) + len(espera) + len(git) + len(borrados) + 2
    print('\n'.join(fallos) if fallos else f'autoprueba OK: {total} casos')
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(selftest() if '--test' in sys.argv else hook_mode())
