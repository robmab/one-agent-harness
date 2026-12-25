"""Credential and close guard for Claude Code (PreToolUse hook): it blocks before it happens.

Usage:
    py -3 guard.py --hook     # run by the hook: reads the tool's JSON from stdin
    py -3 guard.py --test     # self-test

It blocks a URL with user:password@ in terminal commands and in what gets written to files (the gaps
<x>, ***, {x} and $X are fine). In real sessions all three tools did it while testing against a database,
with the rule written in a .md: a check beats a sentence. The other tools have no hook; there the router
and the sensor cover it.

And launching the reviewer, or asking about the retro, before the user has closed: it looks at their last 3
messages (and what they answered with the question tool) in the session's log; if it can't find it, it lets
it through. With only the last message it blocked the retro question when the user, already closed, asked
something else first. In real sessions the agent launched it at the end of every task, with the rule in
the router. It also reads Copilot CLI's payload (toolName, toolArgs, sessionId), if you hook it there.
With HARNESS_UNATTENDED=1 (factory/intake.py sets it) the close check is off: there's no user to say
"closing", and the task already says when to close. Credentials are still blocked.
Also a command that prints the password or compares it with a text (print(url.password), print(pwd == "…")):
in a real session a script reading the connection left it in the log that way.
And writing, with the file tools, under a path in FORBIDDEN_PATHS (empty by default): what has no way back,
like a team's docs outside git. In a real session the agent edited one by mistake.
And git: add, commit and push (and touching branches) unless the user has just asked in those words ("do the
commit", "haz el commit"). In a real session the agent pushed after "do the pull" and committed after "code +
commit", which meant the message. With no log, no permission. And, in OpenCode, editing a project file with ⚪
in the session's title (the plan, waiting for the yes): check.py's warning only arrived after the write.
And what can't be undone: git restore, clean, stash drop and checkout -- <file>, and deleting whole folders outside
temp, caches and build output, unless the user asks. --test also fails if Claude's router goes over ROUTER_MAX.
"""
import json
import os
import re
import sqlite3
import sys

URL_WITH_PASSWORD = re.compile(r'\b[a-z][a-z0-9+.-]*://[^\s:/@"\'`]+:(?!\*+@|<[^>]*>@|\{[^}]*\}@|\$\w+@)[^\s@"\'`/]+@')
NOTICE = ('guard: blocked, it carries a URL with a user and a password, or prints the password. Read the connection from the project\'s '
          'config without printing it (at most the database name). If it really has to be done, ask the user to do it.')
PASSWORD_PRINTED = re.compile(r'print\([^\n]*(?:\.password\b|\b(?:pwd|passw\w*)\b)|\b(?:pwd|passw\w*)\b\s*[!=]=', re.I)
# what the user says when closing: "I'm closing", "let's wrap up", "we're done", "commit", "PR", "review it"
CLOSING = re.compile(r'clos|wrap|finish|done|commit|\bpr\b|pull request|review', re.I)
NO_ATTACHMENTS = re.compile(r'<(?:system[-_])?reminder>|<current_datetime>')
NOTICE_CLOSE = ('guard: blocked, {what} before the user has closed the session. The reviewer and the retro question '
                'go only in the close, when the user says so (or asks before a commit or PR). Carry on with your work.')
# TUNE: paths that are never written to (with / and lowercase), e.g. '/docs/team/'; empty = off
FORBIDDEN_PATHS = ()
NOTICE_PATH = ('guard: blocked, writing to {what}: that folder is off limits (FORBIDDEN_PATHS). If it needs a '
               'change, tell the user.')


def args(event):
    """The tool's arguments, from Claude (tool_input) or Copilot CLI (toolArgs, sometimes as JSON text)."""
    t = event.get('tool_input') or event.get('toolArgs') or {}
    if isinstance(t, str):
        try:
            t = json.loads(t)
        except ValueError:
            t = {'command': t}
    return t if isinstance(t, dict) else {}


def texts(event):
    """What the tool is about to run or write."""
    t = args(event)
    out = [t.get(k) for k in ('command', 'content', 'new_string', 'new_str', 'newString', 'file_text') if isinstance(t.get(k), str)]
    out += [e.get('new_string', '') for e in t.get('edits') or [] if isinstance(e, dict)]
    return out


def blocked(event):
    command = args(event).get('command')
    return (any(URL_WITH_PASSWORD.search(t) for t in texts(event))
            or isinstance(command, str) and bool(PASSWORD_PRINTED.search(command)))


def tool(event):
    return event.get('tool_name') or event.get('toolName') or ''


def is_reviewer(event):
    t = args(event)
    kind = t.get('subagent_type') or t.get('agent_type') or t.get('agent') or ''   # agent: OpenCode's subagent
    return tool(event) in ('Agent', 'Task', 'task', 'subagent') and 'reviewer' in kind


def is_retro_question(event):
    return (tool(event) in ('AskUserQuestion', 'ask_user', 'question')
            and bool(re.search(r'\bretro\b', json.dumps(args(event), ensure_ascii=False), re.I)))


def opencode_messages(sid):
    """The user's messages in an OpenCode session (its database), with what they answered to its questions."""
    db = os.path.expanduser('~/.local/share/opencode/opencode.db')
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        rows = con.execute('select id, type, data from session_message where session_id = ? order by seq', (sid,)).fetchall()
        parts = {}
        try:
            # newer versions keep the calls in session_part, with content empty
            for mid, data in con.execute("select message_id, data from session_part where session_id = ? and type = 'tool'"
                                         " and json_extract(data, '$.name') = 'question' order by ordinal", (sid,)):
                parts.setdefault(mid, []).append(json.loads(data))
        except sqlite3.OperationalError:
            pass   # older versions have no session_part
    except sqlite3.Error:
        return []
    finally:
        con.close()
    messages = []
    for mid, kind, data in rows:
        d = json.loads(data)
        if kind == 'user':
            messages.append(d.get('text') or '')
        elif kind == 'assistant' and messages:
            for c in d.get('content') or parts.get(mid, []):
                if isinstance(c, dict) and c.get('type') == 'tool' and c.get('name') == 'question':
                    st = c.get('state') or {}   # the result, in output or (newer versions) in content parts
                    messages[-1] += '\n' + (st.get('output') or ' '.join(
                        p.get('text', '') for p in st.get('content') or [] if isinstance(p, dict)))
    return messages


def users_last(event, n=3):
    """Their last n messages and what they answered with the question tool; None if there's no log."""
    if event.get('opencode_session'):   # sent by the guard.ts plugin
        messages = opencode_messages(event['opencode_session'])
        return '\n'.join(NO_ATTACHMENTS.split(m)[0] for m in messages[-n:]) if messages else None
    sid = event.get('sessionId')
    path = event.get('transcript_path') or (sid and os.path.expanduser(f'~/.copilot/session-state/{sid}/events.jsonl'))
    if not path or not os.path.exists(path):
        return None
    messages, questions = [], set()
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            d = e.get('data') or {}
            if e.get('type') == 'user' and not e.get('isSidechain'):   # Claude: their text, or answers to questions
                c = (e.get('message') or {}).get('content')
                if isinstance(c, str):
                    messages.append(c)
                elif isinstance(c, list) and any(p.get('type') == 'text' for p in c if isinstance(p, dict)):
                    messages.append(' '.join(p.get('text', '') for p in c if isinstance(p, dict) and p.get('type') == 'text'))
                elif isinstance(e.get('toolUseResult'), dict) and 'answers' in e['toolUseResult'] and messages:
                    messages[-1] += '\n' + json.dumps(e['toolUseResult']['answers'], ensure_ascii=False)
            elif e.get('type') == 'user.message' and not d.get('source'):   # Copilot CLI; with source, a subagent's brief
                messages.append(d.get('content') or '')
            elif e.get('type') == 'tool.execution_start' and d.get('toolName') == 'ask_user':
                questions.add(d.get('toolCallId'))
            elif e.get('type') == 'tool.execution_complete' and d.get('toolCallId') in questions and messages:
                messages[-1] += '\n' + str((d.get('result') or {}).get('content', ''))
    # without the attachments the tool pastes after them (<reminder>…): any word there would count as closing
    return '\n'.join(NO_ATTACHMENTS.split(m)[0] for m in messages[-n:]) if messages else None


def forbidden_path(event, paths=None):
    """The file, if it's about to be written under a forbidden path."""
    t = args(event)
    path = t.get('file_path') or t.get('path') or t.get('filePath') or ''
    if not isinstance(path, str) or 'command' in t or not texts(event):
        return None
    path = '/' + path.replace('\\', '/').lower()
    return path.rsplit('/', 1)[-1] if any(p in path for p in (FORBIDDEN_PATHS if paths is None else paths)) else None


# git: in a real session, `git push` after "do the pull", and `git add` + `git commit` after "code + commit" (it meant the message)
# only git where a command starts (at the start, after ; && | or inside $( ) and bash -c): a grep or a script with "git commit" in its text doesn't run it
GIT = re.compile(r'(?:^|[;&|\n(`{]|\$\(|(?<!\S)-c\s+["\'])\s*(?:\w+=\S*\s+)*git\b(?:\s+(?:-C\s+(?:"[^"]*"|\'[^\']*\'|\S+)|-c\s+\S+|--[\w-]+(?:=\S+)?))*\s+'
                 r'(add|commit|push|rebase|merge|cherry-pick|reset|switch|checkout|branch|tag|restore|clean|stash)\b(?!-)([^;&|\n]*)', re.I)   # merge-base only reads
# the request, in English or Spanish: "do the commit", "haz el commit"; "give me the commit message" is not one
# a heredoc's body is text, not commands
HEREDOC = re.compile(r'<<-?\s*([\'"]?)(\w+)\1[^\n]*\n.*?\n\s*\2[ \t]*(?=\n|$)', re.S)
ASKS_COMMIT = re.compile(r'\b(?:do|make|run|haz|hazme|hazlo|lanza|ejecuta)\b(?:(?!message|mensaje)[^.\n?]){0,25}\bcommit'
                         r'|\bgo ahead and commit|\bcommitea|\bgit (?:add|commit)\b', re.I)
ASKS_PUSH = re.compile(r'\b(?:do|run|haz|hazme|hazlo|lanza|ejecuta)\b(?:(?!message|mensaje)[^.\n?]){0,25}\bpush'
                       r'|\bgo ahead and push|\bpush (?:it|them|this) (?:to|up)\b|\bpush the changes\b|\bpushea|\bgit push\b'
                       r'|\bs[uú]b(?:e|ir)\w*\b(?:(?!mensaje|message)[^.\n?]){0,30}\b(?:repo|remoto|github|gitlab|origin)\b', re.I)
ASKS_BRANCH = re.compile(r'\b(?:reset|rebase|merge|cherry|checkout|switch|branch|rama|tag|revert|undo|revi[eé]rt|desh[aá]z|deshacer)', re.I)
# what throws away uncommitted work can't be undone
ASKS_DISCARD = re.compile(ASKS_BRANCH.pattern + r'|\b(?:discard|delete|remove|clean|drop|restore|stash|rest[aá]ur|desc[aá]rt|b[oó]rr|el[ií]min|l[ií]mpi|qu[ií]t[aeo])'
                          r'|as it was|como estaba|como antes', re.I)
NOTICE_DISCARD = ('guard: blocked, {what}: it throws away uncommitted work and there is no way back. If the change is yours, undo it by '
                  'editing the file; if not, tell the user what would be lost and wait for them to ask ("undo it", "discard it", "delete it").')
NOTICE_GIT = ('guard: blocked, {what}: git belongs to the user. Give them the commit message and let them run it; it only '
              'runs if they have just asked for it in those words ("do the commit", "do the push").')
# OpenCode: the plan waiting for the user's yes (⚪ in the title); check.py's warning arrived after the write
OPENCODE_WRITES = ('write', 'edit', 'multiedit', 'patch', 'apply_patch')
NOTICE_WAITING = ('guard: blocked, editing {what} with ⚪ in the title: you are waiting for the user\'s yes to the plan. If '
                  'they gave it, change the ⚪ to 🔵 (rename the session) and retry; if not, wait. Test scripts go in the temp folder.')


# the quoted arguments of a search aren't commands: `grep "a|git reset"` was blocked by its own pattern
SEARCH = re.compile(r'''(?:^|(?<=[;&|\n(]))[ \t]*(?:git[ \t]+)?(?:grep|egrep|rg|findstr|Select-String|sls)\b(?:"[^"\n]*"|'[^'\n]*'|[^;&|\n'"])*''', re.I)
QUOTED = re.compile(r""""[^"\n]*"|'[^'\n]*'""")


def blank_searches(command):
    """The command without the quoted arguments of its searches; what runs ($( ) or `) stays."""
    if re.search(r'''\\["']|`["']''', command):   # with escaped quotes there's no telling where each one ends: leave it all
        return command
    return SEARCH.sub(lambda m: QUOTED.sub(lambda q: q[0] if '$(' in q[0] or '`' in q[0] else '""', m[0]), command)


DISCARDS = ('restore', 'clean', 'stash', 'checkout --')


def git_unasked(event, last=None):
    """The git command that touches the repo (add, commit, push, branches) without the user asking; with no log, too."""
    command = args(event).get('command')
    if not isinstance(command, str):
        return None
    touching = []
    for verb, rest in GIT.findall(blank_searches(HEREDOC.sub('\n', command))):
        verb = verb.lower()
        if verb == 'branch' and not re.search(r'\s-[dDmMcCf]\b|--(?:delete|move|copy|force)\b', rest):
            continue   # listing, or --contains: the router asks for it
        if verb == 'checkout' and re.search(r'(?:^|\s)--(?:\s|$)', rest):
            verb = 'checkout --'   # undoing a file, not switching branches
        if verb == 'tag' and re.match(r'\s*(?:$|-l\b|--list\b)', rest):
            continue
        if (verb == 'stash' and not re.match(r'\s+(?:drop|clear)\b', rest)
                or verb == 'clean' and re.search(r'\s(?:-[a-z]*n[a-z]*|--dry-run)(?!\S)', rest)
                or verb == 'restore' and re.search(r'\s(?:--staged|-S)\b', rest) and not re.search(r'\s(?:--worktree|-W)\b', rest)):
            continue   # storing, a dry run or unstaging: nothing is lost
        touching.append(verb)
    if not touching:
        return None
    last = (users_last(event) if last is None else last) or ''
    for verb in touching:
        allowed = (ASKS_COMMIT if verb in ('add', 'commit') else ASKS_PUSH if verb == 'push' else
                   ASKS_DISCARD if verb in DISCARDS else ASKS_BRANCH)
        # asking for the push ("push it to the repo") already brings the add and the commit
        if not allowed.search(last) and not (verb in ('add', 'commit') and ASKS_PUSH.search(last)):
            return f'git {verb}'
    return None


# deleting whole folders: temp, caches and build output are fine; the rest, if the user asks
DELETES = re.compile(r'(?:^|[;&|\n(`{]|\$\()\s*(?:sudo\s+)?(?:rm|Remove-Item|ri|rd|rmdir|del)\b([^;&|\n]*)', re.I)
RECURSIVE = re.compile(r'(?<!\S)(?:-[rfvid]*r[rfvid]*(?!\w)|-rec\w*|--recursive|/s)(?!\w)', re.I)
DISPOSABLE = re.compile(r'(?<![a-z])te?mp(?![a-z])|scratchpad|__pycache__|\.pytest_cache|\.cache|node_modules|(?:^|[\\/])(?:dist|build|coverage)[\\/]?$', re.I)
TO_TEMP = re.compile(r'\b(?:cd|pushd|Set-Location|Push-Location)\s+\S*(?:(?<![a-z])te?mp(?![a-z])|scratchpad)', re.I)


def folder_delete(event, last=None):
    """A recursive delete outside temp folders without the user asking. A variable ($x) could be anything: it passes."""
    command = args(event).get('command')
    if not isinstance(command, str):
        return None
    command = blank_searches(HEREDOC.sub('\n', command))
    for rest in DELETES.findall(command):
        if not RECURSIVE.search(rest):
            continue
        targets = [p.strip('"\'') for p in re.findall(r'"[^"]*"|\'[^\']*\'|\S+', re.sub(r'\d?>\S*', '', rest)) if not re.match(r'-|/[sq]$', p, re.I)]
        serious = [p for p in targets if not DISPOSABLE.search(p) and (not p.startswith('$') or re.match(r'\$(?:HOME|env:USERPROFILE)', p, re.I))]
        if serious and not TO_TEMP.search(command):
            last = users_last(event) if last is None else last
            return None if ASKS_DISCARD.search(last or '') else f'deleting the whole {serious[0]}'
    return None


def opencode_title(sid):
    db = os.path.expanduser('~/.local/share/opencode/opencode.db')
    if not os.path.exists(db):
        return ''
    con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        row = con.execute('select title from session_v2 where id = ?', (sid,)).fetchone()
    except sqlite3.Error:
        return ''
    finally:
        con.close()
    return (row[0] or '') if row else ''


def waiting_edit(event, title=None):
    """The file, if a project file (not a temp one) is about to be edited with ⚪ in OpenCode's title."""
    if not event.get('opencode_session') or tool(event) not in OPENCODE_WRITES:
        return None
    t = args(event)
    path = t.get('filePath') or t.get('file_path') or t.get('path') or ''
    if not isinstance(path, str) or not path:
        return None
    path = '/' + path.replace('\\', '/').lower()
    if any(p in path for p in ('/temp/', '/tmp/')):
        return None
    title = opencode_title(event['opencode_session']) if title is None else title
    return path.rsplit('/', 1)[-1] if title.startswith('⚪') else None


def too_early(event, last=None):
    what = 'launching the reviewer' if is_reviewer(event) else 'asking about the retro' if is_retro_question(event) else None
    if not what or os.environ.get('HARNESS_UNATTENDED') == '1':   # a factory session: the task says when to close
        return None
    # the retro question comes last, after the reviewer's fixes: the "commit" was 5 messages back in a real session
    last = users_last(event, 3 if is_reviewer(event) else 8) if last is None else last
    return None if last is None or CLOSING.search(last) else what


def hook_mode():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    early, path = too_early(event), forbidden_path(event)
    waiting = None if early or path else waiting_edit(event)
    git = None if early or path or waiting else git_unasked(event) or folder_delete(event)
    notice = (NOTICE if blocked(event) else NOTICE_CLOSE.format(what=early) if early else
              NOTICE_PATH.format(what=path) if path else NOTICE_WAITING.format(what=waiting) if waiting else
              (NOTICE_GIT if git.startswith('git ') and git[4:] not in DISCARDS else NOTICE_DISCARD).format(what=git) if git else None)
    if notice:
        print(notice, file=sys.stderr)
        # 2 blocks in both: Claude passes stderr to the model; Copilot CLI, the permissionDecisionReason
        print(json.dumps({'permissionDecision': 'deny', 'permissionDecisionReason': notice}))
        return 2
    return 0


ROUTER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), 'claude', 'CLAUDE.md')
ROUTER_MAX = 9000   # Claude Code cuts what a hook injects at 10,000 characters


def selftest():
    secret = 'se' + 'cret'   # built on the fly: this file carries no credential
    url = 'postgresql://app:' + secret + '@localhost:5432/db'
    cases = [
        ({'tool_input': {'command': f'psql "{url}"'}}, True),
        ({'tool_input': {'content': f"DSN = '{url}'\n"}}, True),
        ({'tool_input': {'edits': [{'new_string': f'x = "{url}"'}]}}, True),
        ({'tool_input': {'content': 'url = "postgresql://<user>:<password>@host/db"'}}, False),
        ({'tool_input': {'content': 'url = "postgresql://app:***@host/db"'}}, False),
        ({'tool_input': {'command': 'git log --oneline -5'}}, False),
        ({'tool_input': {'command': "user, pwd = m.groups()\nprint('ok:', pwd == 'x')"}}, True),
        ({'tool_input': {'command': 'print(make_url(url).password)'}}, True),
        ({'tool_input': {'command': 'print(make_url(url).database)'}}, False),
    ]
    failures = [f'case {i}: expected {"block" if expect else "pass"}' for i, (e, expect) in enumerate(cases, 1)
                if blocked(e) != expect]
    # the close: (tool, the user's last words, does it block?)
    reviewer = {'tool_name': 'Agent', 'tool_input': {'subagent_type': 'reviewer', 'prompt': 'Scope: …'}}
    retro = {'tool_name': 'AskUserQuestion', 'tool_input': {'questions': [{'question': 'Do you want a retro?'}]}}
    close = [
        (reviewer, 'and drop the icon', True),
        (reviewer, "ok, let's wrap up", False),
        (reviewer, 'run this in the terminal', True),   # "terminal" is not closing
        (retro, 'make the column wider', True),
        (retro, "I'm closing the session", False),
        (reviewer, None, False),   # no log: lets it through
        ({'tool_name': 'subagent', 'tool_input': {'agent': 'reviewer'}}, 'and drop the icon', True),   # OpenCode
        ({'tool_name': 'Agent', 'tool_input': {'subagent_type': 'general-purpose'}}, 'hi', False),
    ]
    failures += [f'close {i}: expected {"block" if expect else "pass"}' for i, (e, last, expect) in enumerate(close, 1)
                 if bool(too_early(e, last)) != expect]
    os.environ['HARNESS_UNATTENDED'] = '1'   # a factory session: the reviewer passes with no "closing"
    failures += [] if too_early(reviewer, 'and drop the icon') is None else ['unattended: expected pass']
    del os.environ['HARNESS_UNATTENDED']
    # forbidden paths, with one set just for the test: (tool, does it block?)
    paths = [
        ({'tool_name': 'Edit', 'tool_input': {'file_path': r'C:\x\docs\team\a.md', 'new_string': 'y'}}, True),
        ({'tool_name': 'Read', 'tool_input': {'file_path': r'C:\x\docs\team\a.md'}}, False),
        ({'tool_name': 'Edit', 'tool_input': {'file_path': r'C:\x\docs\other\a.md', 'new_string': 'y'}}, False),
    ]
    failures += [f'path {i}: expected {"block" if expect else "pass"}' for i, (e, expect) in enumerate(paths, 1)
                 if bool(forbidden_path(e, ('/docs/team/',))) != expect]
    # ⚪ in OpenCode: (event, title, does it block?)
    oc = lambda path, name='edit': {'tool_name': name, 'opencode_session': 's', 'tool_input': {'filePath': path}}
    waiting = [
        (oc(r'C:\repo\src\a.py'), '⚪ 1234 · Search', True),
        (oc(r'C:\repo\src\a.py'), '1234 · Search', False),
        (oc(r'D:\Temp\test.py', 'write'), '⚪ 1234 · Search', False),
        (oc(r'C:\repo\src\a.py', 'read'), '⚪ 1234 · Search', False),
        ({'tool_name': 'Edit', 'tool_input': {'file_path': r'C:\repo\a.py'}}, '⚪ x', False),   # Claude: no title to read
    ]
    failures += [f'waiting {i}: expected {"block" if expect else "pass"}' for i, (e, title, expect) in enumerate(waiting, 1)
                 if bool(waiting_edit(e, title)) != expect]
    # git: (command, the user's last words, does it block?); '' is no log
    git = [
        ('git push origin main', 'do the pull', True),
        ('git pull', 'do the pull', False),
        ('git add . ; git commit -m "x"', 'as we found more cases, code + commit', True),
        ('git -C sub commit -m x', 'do the commit in both repos', False),
        ('git commit -m x', 'hazme commit en los dos repos', False),
        ('git reset HEAD~1', "don't commit it yourself, revert it", False),
        ('git commit -m x', 'give me the commit message', True),
        ('git push', "give me the message, I'll push it myself", True),
        ('git status --short; git diff --stat', 'and this?', False),
        ('git branch --contains abc123', 'where is it?', False),
        ('git merge-base --is-ancestor abc HEAD', '', False),   # only reads
        ('git merge origin/b', '', True),
        ('git checkout -- src/a.py', 'leave that file as it was', False),
        ('git checkout main', 'look at this', True),
        ('git commit -m x', '', True),
        ('git log --oneline -5', '', False),
        ('grep -n "git commit -m x" guard.py', '', False),   # a grep's text doesn't run
        ("py -3 -c \"print('git push origin main')\"", '', False),
        ("py -3 - <<'EOF'\ncases = [\n    ('git commit -m x', True),\n]\nEOF\necho end", '', False),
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
        ('git add -A; git commit -m x; git push', 'push the changes, please', False),
        ('git commit -m x', 'súbelo al repo', False),
        ('git checkout -- a.py', 'carry on', True),
        ('git restore .', 'carry on', True),
        ('git restore a.py', 'discard that change', False),
        ('git restore --staged a.py', '', False),
        ('git clean -fd', '', True),
        ('git clean -nd', '', False),
        ('git clean -fd', 'clean up the leftovers', False),
        ('git stash drop', '', True),
        ('git stash list', '', False),
    ]
    failures += [f'git {i}: expected {"block" if expect else "pass"}' for i, (c, last, expect) in enumerate(git, 1)
                 if bool(git_unasked({'tool_input': {'command': c}}, last)) != expect]
    deletes = [
        ('rm -rf src', '', True),
        ('rm -rf src', 'delete that folder', False),
        ('rm -rf dist', '', False),
        ('Remove-Item -Recurse -Force src', '', True),
        ('Remove-Item -Force src\\a.pyc', '', False),
        ('rm -rf src/templates', '', True),   # "temp" isn't "templates"
        ('Remove-Item -Recurse $env:TEMP\\x', '', False),
        ('rm -r "$S/x"', '', False),
        ('cd /tmp/x && rm -rf out', '', False),
        ('rm a.txt', '', False),
        ('grep "x; rm -rf src" f', '', False),
    ]
    failures += [f'delete {i}: expected {"block" if expect else "pass"}' for i, (c, last, expect) in enumerate(deletes, 1)
                 if bool(folder_delete({'tool_input': {'command': c}}, last)) != expect]
    with open(ROUTER, encoding='utf-8') as f:
        size = len(f.read())
    failures += [] if size <= ROUTER_MAX else [f'claude/CLAUDE.md is {size} characters ({ROUTER_MAX} max): at 10,000 Claude only gets a preview. Move detail to a skill or closing.md']
    total = len(cases) + len(close) + len(paths) + len(waiting) + len(git) + len(deletes) + 2
    print('\n'.join(failures) if failures else f'selftest OK: {total} cases')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(selftest() if '--test' in sys.argv else hook_mode())
