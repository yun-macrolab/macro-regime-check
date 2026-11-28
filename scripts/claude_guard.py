#!/usr/bin/env python3
"""Claude Code 가드 — PreToolUse 훅. AGENTS.md의 '하지 말 것' 가운데 명령 한 줄로 저지를 수 있는 것을 도구 호출 전에 막는다 (2026-11-28 추가).

무엇을:
  bash 모드(Bash·PowerShell 도구 — tool_input.command)
    1. git 명령의 --no-verify(줄임꼴 --no-veri… 포함) — 훅 건너뛰기. git 구간의 낱말만 본다: grep·rg·echo의 인자,
       git log --grep=… · git commit -m '…' 안의 글자는 막지 않는다
    2. git commit의 -n(짧은 플래그 묶음 안의 n 포함 — -an, -anm "…"). git log -n 5 · git push -n(dry-run)은 막지 않는다
    3. core.hooksPath 바꾸기 — git config로 쓰기·지우기, git config --remove-section/--rename-section core · --edit,
       git -c core.hooksPath=…, --config-env, GIT_CONFIG_KEY_n · GIT_CONFIG_PARAMETERS · GIT_CONFIG_COUNT 환경 변수
       (대입·export가 다른 구간에 있어도). 읽기(git config --get · --get-regexp · -z · --default …)와 저장소의 켜기 명령
       'git config core.hooksPath .githooks'는 지나간다
    4. 보호 파일에 쓰는 명령. 보호 파일은 두 묶음이다 —
         공유(해시로 묶인 파일): scripts/fred_fetch.py · scripts/regime_rules.py · scripts/test_shared_files.py
         훅(고치면 훅 건너뛰기와 같다): .githooks/ 아래 전부 · .claude/settings.json · .claude/settings.local.json ·
           .git/config · scripts/claude_guard.py(이 파일) · scripts/prepush_guard.py
       > · >> 리디렉션의 대상, sed -i · sed의 w 명령 · perl -i · awk의 > · gawk -i inplace, tee · Tee-Object, mv · rm · touch ·
       truncate · dd of= · 편집기(vim · ex · micro …), cp · rsync · scp(대상일 때 · scripts 폴더로 · 폴더째 복사),
       curl -o/-O · wget -O · Invoke-WebRequest -OutFile, git checkout/restore/rm/mv/update-index/checkout-index/switch
       (HEAD 아닌 출처에서 scripts 폴더나 '.' 전체를 되돌리는 것 포함), PowerShell의 Set-Content · Add-Content · Out-File ·
       Remove-Item · Move-Item · Copy-Item(대상) · [IO.File]::Write… · (…).Delete() 등과 파이프라인으로 받은 경로,
       python -c/-Bc · node -e · ruby -e 안의 쓰기와 프로세스 실행(subprocess · os.system …), find -delete/-exec · xargs로
       넘긴 쓰기, rm -r scripts처럼 폴더째 지우기. 경로는 따옴표 · 역슬래시 · 끝의 점 · 쉼표 목록 · 글롭(?, *)을 풀어 본다.
       파일 이름만 같은 다른 폴더(/tmp/fred_fetch.py)는 막지 않는다 — 폴더가 없거나 scripts · .. · 변수일 때만 보호 파일로 본다.
    셸이 풀어 주는 꼴도 본다: 역슬래시 · 낱말 안의 빈 따옴표(--no-\"\"verify, -\\n), PowerShell의 ('…'+'…') 잇기,
    bash -c · -lc · -ec, eval · Invoke-Expression, $(…) · `…`, heredoc(python - <<EOF · bash <<EOF)과
    파이프로 셸·인터프리터에 넘긴 글(echo '…' | bash), uv run · timeout 5 · nice -n 5 같은 감싸는 명령.
    powershell -EncodedCommand는 검사할 수 없어서 막는다.
  edit 모드(Edit·Write·MultiEdit·NotebookEdit — tool_input.file_path 또는 notebook_path)
    경로를 정규화(역슬래시 → '/', '..' 풀기, 대소문자 무시, 끝의 점 · 공백 · ::$DATA 뗌)해 위 두 묶음 가운데 하나면 막는다
    (절대·상대·worktree 경로 모두 — 경로 끝 'scripts/<이름>.py' · '.claude/settings.json' · '.git/config', '.githooks' 폴더로 비교)
왜:  AGENTS.md는 글로 된 약속이라 AI 도구가 잊거나 우회할 수 있다. 가장 비싼 실수(훅 건너뛰기, 해시로 묶인 공유 파일 고치기)를
     명령이 실행되기 전에 막는다. 훅 파일 · 이 가드 · 훅 설정을 고치는 것도 훅 건너뛰기와 같아서 막는다 — 이 파일들을 고쳐야
     하면 운영자가 직접 고친다. 막히면 우회하지 말고 멈추고 운영자에게 알리게 한다. 모든 경우를 잡는 장치가 아니라
     실수를 막는 울타리다 — pre-push 가드(scripts/prepush_guard.py)와 test_shared_files.py의 해시가 뒤에 있다.
입력: 훅 표준입력의 JSON(공식 문서 https://code.claude.com/docs/en/hooks — tool_name · tool_input). 읽지 못하면 막는다(fail-closed).
사용법: .claude/settings.json의 PreToolUse 훅이 부른다
          python -X utf8 scripts/claude_guard.py bash   (Bash|PowerShell)
          python -X utf8 scripts/claude_guard.py edit   (Edit|Write|MultiEdit|NotebookEdit)
종료코드: 0 통과 / 2 막음(표준오류의 한두 줄이 모델에 보인다 — 문서: 'Exit with code 2 to block the action') ·
          입력을 읽지 못함도 2. 그 밖의 코드는 쓰지 않는다(1은 Claude Code가 막지 않고 지나가는 '훅 오류'다).
"""
import fnmatch
import json
import posixpath
import re
import shlex
import sys

BLOCK = 2
MAX_DEPTH = 4
PROTECTED = ("scripts/fred_fetch.py", "scripts/regime_rules.py", "scripts/test_shared_files.py")
PROTECTED_NAMES = tuple(p.rsplit("/", 1)[1] for p in PROTECTED)
GUARD_FILES = ("scripts/claude_guard.py", "scripts/prepush_guard.py")       # 훅 묶음 — 이 가드와 pre-push 가드
GUARD_NAMES = tuple(p.rsplit("/", 1)[1] for p in GUARD_FILES)
HOOK_PATHS = (".claude/settings.json", ".claude/settings.local.json", ".git/config")   # 훅 묶음 — 경로 끝으로 비교
HOOK_DIR = ".githooks"                                                       # 훅 묶음 — 이 폴더 아래 전부
NAMED = {**{n: "shared" for n in PROTECTED_NAMES}, **{n: "hooks" for n in GUARD_NAMES}}
PATH_OF = {p.rsplit("/", 1)[1]: p for p in PROTECTED + GUARD_FILES}

RULE_HOOKS = "AGENTS.md '훅을 건너뛰지 않는다(--no-verify 금지)'"
RULE_SHARED = "AGENTS.md '비공개 저장소와 묶인 코드는 고치지 않는다 — 해시로 묶인 파일'"
RULE_FOR = {"shared": RULE_SHARED, "hooks": RULE_HOOKS}
INSTEAD = "대신: 멈추고 운영자에게 알린다(우회하지 않는다)."

_B = r"(?:^|[\s'\"=/\\:(,`])"
_E = r"(?=$|[\s'\"),;|&>`\\\]}])"
MENTION_SHARED = re.compile(r"(?i)" + _B + "(" + "|".join(re.escape(n) for n in PROTECTED_NAMES) + ")" + _E)
MENTION_HOOKS = re.compile(r"(?i)" + _B + "(" + "|".join(re.escape(n) for n in GUARD_NAMES) + ")" + _E +
                           r"|(?i:(?:^|[^\w.])(?:\.githooks(?=$|[\\/\s'\"])|\.git[\\/]+config(?![\w.])|"
                           r"\.claude[\\/]+settings(?:\.local)?\.json))")
HOOKS_PATH = re.compile(r"(?i)hooks\s*path")          # core.hooksPath · [core] hooksPath = … 모두
GIT_CONFIG_ENV = re.compile(r"(?i)GIT_CONFIG_(?:KEY_\d+|PARAMETERS|COUNT)")
NO_VERIFY = re.compile(r"(?<![\w-])--no-veri\w*")
GIT_WORD = re.compile(r"(?i)(?:^|[\s;&|(`'\"/\\])git(?:\.exe)?(?=$|[\s'\"])")
SEPARATORS = set(";&|()")
SPAWN = re.compile(r"(?i)(subprocess|os\.system|popen|execSync|execFileSync|spawn|child_process|check_call|check_output|"
                   r"\bsystem\s*\(|\bexec\s*\()")
WRITE_HINT = re.compile(r"""(?ix)(\\?['"](?:[wax]b?\+?|r\+b?|rb\+)\\?['"]|write|unlink|remove|rename|truncate|rmtree|shutil|
                        copy|move|delete|\.touch|
                        os\.(?:replace|open|chmod|link|symlink|rmdir|utime|makedirs|mkdir)|
                        fs\.(?:append|rm|cp|open|create|symlink|link|chmod)|rmSync|execSync|File\.(?:open|new))""")
PS_METHOD = re.compile(r"(?i)\.\s*(delete|moveto|copyto|encrypt|openwrite|createtext|appendtext|create)\s*\(")
IO_FILE = re.compile(r"(?i)\[(?:system\.)?io\.(?:file|directory)\]::(write|append|delete|move|copy|replace|create|open)")
PS_WRITE_WORDS = re.compile(r"(?i)(set-content|add-content|out-file|remove-item|clear-content|move-item|rename-item|"
                            r"copy-item|\bsc\b|\bac\b|\bri\b|\bdel\b|\brm\b|>)")
INTERP = re.compile(r"(?:python[\d.]*w?|py|pypy[\d.]*|node|nodejs|perl|ruby|deno|bun|php)")

READ_CMDS = {"cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "wc", "diff", "cmp", "sha256sum",
             "sha1sum", "md5sum", "file", "stat", "ls", "dir", "echo", "printf", "type", "get-content", "gc",
             "select-string", "sls", "get-filehash", "test-path", "get-item", "get-childitem", "gci", "findstr",
             "write-output", "write-host", "test", "[", "[[", "true", "false", ":"}
EDITORS = {"vi", "vim", "nvim", "nano", "emacs", "code", "notepad", "notepad++", "ed", "ex", "micro", "hx", "joe",
           "kak", "gedit", "sponge"}
DELETE_MOVE = {"rm", "rmdir", "unlink", "mv", "truncate", "touch", "shred", "install", "ln", "patch", "del", "erase",
               "rd", "move", "ren", "rename"} | EDITORS
DIR_DESTRUCTIVE = {"rm", "rmdir", "rd", "del", "erase", "mv", "move", "ren", "rename", "shred", "unlink",
                   "remove-item", "ri", "move-item", "mi", "rename-item", "rni"}
PS_WRITERS = {"set-content", "add-content", "out-file", "clear-content", "remove-item", "move-item", "rename-item",
              "new-item", "sc", "ac", "ri", "mi", "rni", "ni", "clc", "set-item", "tee-object"}
PIPE_WRITERS = {"set-content", "sc", "add-content", "ac", "clear-content", "clc", "remove-item", "ri", "rm", "del",
                "erase", "rd", "rmdir", "move-item", "mi", "mv", "move", "rename-item", "rni", "ren", "copy-item", "cpi",
                "cp", "copy"}       # PowerShell에서 경로 없이 쓰면 파이프라인으로 받은 항목에 쓴다
PS_VALUE_OPTS = {"-value", "-encoding", "-filter", "-include", "-exclude", "-credential", "-stream", "-itemtype",
                 "-name", "-newname", "-destination", "-delimiter", "-inputobject"}
PS_PATH_OPTS = {"-path", "-literalpath", "-filepath", "-lp", "-pspath"}
COPIERS = {"cp", "copy-item", "cpi", "copy", "xcopy", "robocopy", "rsync", "scp"}
MOVERS = {"mv", "move", "move-item", "mi", "ren", "rename", "rename-item", "rni"}
GIT_WRITERS = {"checkout", "restore", "rm", "mv", "update-index", "checkout-index", "switch"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "pwsh", "powershell", "cmd", "busybox"}
EVALS = {"eval", "iex", "invoke-expression"}
WRAPPERS = {"sudo", "doas", "env", "command", "nohup", "time", "exec", "builtin", "nice", "timeout", "stdbuf", "ionice",
            "&", ".", "call"}
WRAPPER_VALUE_OPTS = {"-u", "-g", "-n", "-s", "-k", "-C", "-c", "--signal", "--kill-after", "--chdir", "--unset",
                      "--user", "--group", "--adjustment"}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "done", "fi", "!", "{", "}", "coproc"}
RUNNERS = {"uv", "uvx", "poetry", "pipenv", "conda", "mamba", "micromamba", "pdm", "hatch", "rye", "pixi", "npx", "bunx"}
EXPLAINED = READ_CMDS | SHELLS | EVALS | {"xargs", "parallel", "find"}   # 이 명령의 인자 글자는 다른 검사(재귀 · 코드)가 맡는다
COMMIT_ARG_OPTS = {"-m", "-F", "-c", "-C", "-t", "--author", "--date", "--message", "--file", "--template",
                   "--reuse-message", "--reedit-message", "--fixup", "--squash", "--cleanup", "--trailer",
                   "--pathspec-from-file"}
COMMIT_ARG_SHORT = set("mFcCtSu")      # 값을 받는 짧은 플래그 — 묶음에서 이 글자 뒤는 값이다
GIT_VALUE_OPTS = {"-m", "--message", "-F", "--file", "--grep", "-S", "-G", "--author", "--committer", "-e",
                  "--format", "--pretty", "--trailer"}      # 이 뒤 낱말은 글(메시지 · 찾는 말)이다
GIT_GLOBAL_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--super-prefix", "--exec-path"}
CONFIG_SCOPE_OPTS = {"--local", "--global", "--system", "--worktree"}
CONFIG_READ_OPTS = CONFIG_SCOPE_OPTS | {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--show-origin",
                                        "--show-scope", "--includes", "--no-includes", "--bool", "--int", "--path",
                                        "--type=bool", "--type=path", "--type=int", "--no-type", "-z", "--null",
                                        "--name-only", "--list", "-l", "--all", "--show-names"}
CONFIG_VALUE_OPTS = {"--default", "--type", "--file", "-f", "--blob", "--comment"}


# ---------- 낱말 ----------

def unquote(tok):
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "'\"":
        return tok[1:-1]
    return tok


def strip_quotes(tok):
    return tok.replace('"', "").replace("'", "").replace("`", "")


def tokens(text, posix=False):
    """명령 글 → 낱말 목록. posix=False는 역슬래시를 그대로 둔다(PowerShell 경로), posix=True는 셸처럼 역슬래시 ·
    낱말 안의 따옴표를 푼다(--no\\-verify · -'n' · core.hooksP""ath). 실패하면 거친 나누기."""
    text = text.replace("\r", " ").replace("\n", " ; ")
    try:
        lx = shlex.shlex(text, posix=posix, punctuation_chars=True)
        lx.whitespace_split = True
        toks = list(lx)
        return toks if posix else [unquote(t) for t in toks]
    except ValueError:
        return [unquote(t) for t in re.findall(r"[^\s;&|<>()]+|[;&|()]+|[<>&0-9]*[<>]+[&0-9]*", text)]


def segments(toks):
    """낱말 목록 → [(단순 명령, 앞 구분자)] (; && || | ( ) 로 나눈다). 리디렉션 낱말(> >> 2>& …)은 남긴다."""
    out, cur, sep = [], [], ""
    for t in toks:
        if t and set(t) <= SEPARATORS:
            if cur:
                out.append((cur, sep))
            cur, sep = [], t
        else:
            cur.append(t)
    if cur:
        out.append((cur, sep))
    return out


def is_redir(tok):
    return bool(tok) and set(tok) <= set("<>&|0123456789") and ("<" in tok or ">" in tok)


def clean_args(args):
    """리디렉션 낱말과 그 대상(2> 의 2 포함)을 뺀 인자."""
    out, skip = [], False
    for t in args:
        if skip:
            skip = False
            continue
        if is_redir(t):
            if out and out[-1].isdigit():
                out.pop()
            skip = not re.fullmatch(r"[0-9]*[<>]+&[0-9]+", t)
            continue
        out.append(t)
    return out


def norm_word(tok):
    w = strip_quotes(tok).replace("\\", "/").rsplit("/", 1)[-1].lower()
    return w[:-4] if w.endswith(".exe") else w


def is_interp(word):
    return bool(INTERP.fullmatch(word))


def command_word(seg):
    """앞의 환경 변수 대입 · 감싸는 명령(sudo, env, timeout 5, uv run …) · 셸 예약어를 건너뛴 명령 이름(소문자)과
    리디렉션을 뺀 그 뒤 낱말."""
    i, after_wrapper = 0, False
    while i < len(seg):
        t = seg[i]
        tl = t.lower()
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
            i += 1
        elif tl in WRAPPERS or tl in KEYWORDS:
            after_wrapper = tl in WRAPPERS or after_wrapper
            i += 1
        elif after_wrapper and t.startswith("-"):
            i += 2 if t in WRAPPER_VALUE_OPTS else 1
        elif after_wrapper and re.fullmatch(r"\d+(\.\d+)?[smhd]?", t):
            i += 1
        elif is_redir(t):
            i += 2
        else:
            break
    if i >= len(seg):
        return "", []
    word = norm_word(seg[i])
    if word in RUNNERS:
        for j in range(i + 1, len(seg)):
            w2 = norm_word(seg[j])
            if is_interp(w2) or w2 in SHELLS or w2 == "git":
                i, word = j, w2
                break
    return word, clean_args(seg[i + 1:])


# ---------- 경로 ----------

def _parts(p):
    p = strip_quotes(p).strip().replace("\\", "/")
    p = re.sub(r"^[A-Za-z]:(?=/|$)", "", p)
    p = re.sub(r"(?i)::\$data$", "", p)
    parts = [x.rstrip(" .") if x not in (".", "..") else x for x in p.split("/")]
    joined = "/".join(parts)
    if not joined.strip("/"):
        return [], joined
    lowp = posixpath.normpath(joined).lower()
    return [x for x in lowp.split("/") if x], lowp


def _parent_is_scripts(parts):
    """파일 이름 앞 폴더가 없거나 scripts · .. · 변수(… $X …)면 저장소의 scripts/ 파일일 수 있다."""
    if len(parts) < 2:
        return True
    parent = parts[-2]
    return parent in ("scripts", "..") or any(c in parent for c in "$%~{") or fnmatch.fnmatchcase("scripts", parent)


def classify_path(p):
    """경로 하나 → 'shared' · 'hooks' · None."""
    parts, lowp = _parts(p)
    if not parts:
        return None
    base = parts[-1]
    if HOOK_DIR in parts:
        return "hooks"
    for hp in HOOK_PATHS:
        if lowp == hp or lowp.endswith("/" + hp):
            return "hooks"
    if not _parent_is_scripts(parts):
        return None
    if base in NAMED:
        return NAMED[base]
    if any(c in base for c in "*?["):
        for name, kind in NAMED.items():
            if fnmatch.fnmatchcase(name, base):
                return kind
    return None


def classify(tok):
    """명령 낱말 → 보호 묶음 또는 None. of= · -Path: 같은 앞붙이를 떼고 쉼표 목록은 나눠 본다."""
    t = tok
    low = t.lower()
    for pre in ("of=", "-path:", "-literalpath:", "-filepath:", "-destination:", "--output=", "--output-document=",
                "-outfile:", "--target-directory=", "if="):
        if low.startswith(pre):
            t = t[len(pre):]
            break
    for part in t.split(","):
        kind = classify_path(part)
        if kind:
            return kind
    return None


def covers_dir(tok):
    """폴더째 다루면 보호 파일이 딸려 가는 대상인가(scripts · . · .. · scripts/* · .claude · .git)."""
    parts, _ = _parts(tok)
    if not parts:
        return None
    base = parts[-1]
    parent = parts[-2] if len(parts) > 1 else None
    if base in ("scripts", "..", "."):
        return "shared"
    if base == "*" and parent in (None, "scripts", ".."):
        return "shared"
    if base in (".claude", ".git", HOOK_DIR) or (base == "*" and parent in (".claude", HOOK_DIR)):
        return "hooks"
    return None


def url_kind(tok):
    """URL · 경로의 끝 이름만 보고(내려받기가 그 이름으로 저장한다) 보호 묶음인가."""
    base = strip_quotes(tok).split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1].lower()
    return NAMED.get(base)


def mention_kind(text):
    if MENTION_SHARED.search(text):
        return "shared"
    if MENTION_HOOKS.search(text):
        return "hooks"
    return None


def names_from_seg(seg):
    """파이프라인 앞 구간이 넘기는 보호 경로(xargs · Remove-Item 같은 뒤 구간이 받는다)."""
    word, args = command_word(seg)
    if word == "find":
        pats, starts = find_parts(args)
        if pats:
            return [PATH_OF[n] for n in NAMED if any(fnmatch.fnmatchcase(n, posixpath.basename(p)) for p in pats)]
        return [PROTECTED[0]] if any(covers_dir(s) or classify(s) for s in starts) else []
    out = []
    for a in args:
        kind = classify(a)
        if kind:
            out.append(a)
        elif covers_dir(a) == "shared" and _parts(a)[0][-1:] == ["scripts"]:
            out.append(PROTECTED[0])
        else:
            m = MENTION_SHARED.search(a) or MENTION_HOOKS.search(a)
            if m and m.group(1):
                out.append(PATH_OF.get(m.group(1).lower(), a))
    return out


# ---------- git ----------

def git_sub(args):
    """git 뒤 낱말 → (하위 명령, 그 뒤 낱말, 전역 -c 값들)."""
    i, cvals = 0, []
    while i < len(args):
        t = strip_quotes(args[i])
        if t in GIT_GLOBAL_ARG:
            if t in ("-c", "--config-env") and i + 1 < len(args):
                cvals.append(strip_quotes(args[i + 1]))
            i += 2
        elif t.startswith("-"):
            if t.startswith(("-c", "--config-env=")):
                cvals.append(t)
            i += 1
        else:
            return t.lower(), args[i + 1:], cvals
    return "", [], cvals


def git_no_verify(args):
    """git 뒤 낱말에 --no-verify(줄임꼴)가 플래그로 있는가 — 메시지 · 찾는 말의 값은 뺀다."""
    skip = False
    for a in args:
        t = strip_quotes(a)
        if skip:
            skip = False
            continue
        if t in GIT_VALUE_OPTS:
            skip = True
            continue
        if t.startswith("--no-veri"):
            return True
    return False


def commit_has_n(args):
    """git commit 뒤 낱말에 -n(또는 묶음 안의 n)이 있는가."""
    skip = False
    for a in args:
        t = strip_quotes(a)
        if skip:
            skip = False
            continue
        if t == "--":
            return False
        if t in COMMIT_ARG_OPTS:
            skip = True
            continue
        if t.startswith("--") or not t.startswith("-") or len(t) < 2:
            continue
        rest = t[1:]
        for k, ch in enumerate(rest):
            if ch == "n":
                return True
            if ch in COMMIT_ARG_SHORT:
                if k == len(rest) - 1 and ch not in "Su":
                    skip = True              # 값이 다음 낱말
                break
            if not ch.isalpha():
                break
    return False


def config_split(args):
    opts, pos, skip = [], [], False
    for a in args:
        t = strip_quotes(a)
        if skip:
            skip = False
            continue
        if t in CONFIG_VALUE_OPTS:
            opts.append(t)
            skip = True
        elif t.startswith("-"):
            opts.append(t if t.startswith("--type=") else t.split("=", 1)[0])
        else:
            pos.append(t.lower())
    sub = pos[0] if pos and pos[0] in ("get", "set", "unset", "list", "edit", "rename-section", "remove-section") else None
    return opts, sub, pos[1:] if sub else pos


def config_hooks_ok(args):
    """git config 뒤 낱말이 core.hooksPath를 읽기만 하거나, 저장소의 켜기 명령(값 .githooks)인가."""
    opts, sub, pos = config_split(args)
    if sub in (None, "get") and all(o in CONFIG_READ_OPTS or o in CONFIG_VALUE_OPTS for o in opts):
        if len(pos) == 1 and HOOKS_PATH.search(pos[0]):
            return True
    if sub in (None, "set") and all(o in CONFIG_SCOPE_OPTS for o in opts):
        return pos == ["core.hookspath", ".githooks"]
    return False


def config_section_danger(args):
    """git config로 [core] 절을 지우거나 이름을 바꾸거나, 설정 파일을 편집기로 여는가."""
    plain = [strip_quotes(a).lower() for a in args]
    for k, t in enumerate(plain):
        if t in ("--edit", "-e", "edit"):
            return True
        if t in ("--remove-section", "--rename-section", "remove-section", "rename-section"):
            rest = [x for x in plain[k + 1:] if not x.startswith("-")]
            if rest and (rest[0] == "core" or rest[0].startswith("core.")):
                return True
    return False


def git_source(sub, rest):
    """git checkout/restore의 출처(없으면 None)와 경로 목록."""
    plain = [strip_quotes(a) for a in rest]
    if sub == "restore":
        src = None
        paths, skip = [], False
        for k, t in enumerate(plain):
            if skip:
                skip = False
                continue
            if t in ("-s", "--source"):
                src = plain[k + 1] if k + 1 < len(plain) else None
                skip = True
            elif t.startswith("--source="):
                src = t.split("=", 1)[1]
            elif t.startswith("-s") and len(t) > 2:
                src = t[2:]
            elif not t.startswith("-"):
                paths.append(t)
        return src, paths
    if "--" in plain:
        k = plain.index("--")
        before = [t for t in plain[:k] if not t.startswith("-")]
        return (before[0] if before else None), plain[k + 1:]
    pos = [t for t in plain if not t.startswith("-")]
    return (pos[0], pos[1:]) if len(pos) >= 2 else (None, [])


# ---------- 코드 · 셸 안쪽 ----------

def inline_code(word, args):
    """python -c · -Bc · node -e · perl -e · ruby -e · deno eval 의 코드 글. 없으면 None."""
    for k, a in enumerate(args):
        t = strip_quotes(a)
        if word.startswith(("python", "py")):
            hit = t == "-c" or re.fullmatch(r"-[A-Za-bd-z]*c", t) is not None and not t.startswith("-X")
        elif word in ("node", "nodejs", "bun"):
            hit = t in ("-e", "--eval", "-p", "--print", "-pe")
        elif word == "deno":
            hit = t == "eval"
        else:
            hit = re.fullmatch(r"-[A-Za-z]*[eEr]", t) is not None
        if hit and k + 1 < len(args):
            return " ".join(args[k + 1:])
    return None


def reads_stdin(word, args):
    """셸 · 인터프리터가 표준입력에서 명령을 읽는 꼴인가(인자 없음 · '-' · -s)."""
    plain = [strip_quotes(a) for a in args if not strip_quotes(a).startswith("-") or strip_quotes(a) == "-"]
    if word in SHELLS:
        return not plain or plain == ["-"] or "-s" in args
    return not plain or plain[0] == "-"


def check_code(code, label):
    """인터프리터에 넘긴 코드 글 → (사유, 규칙) 또는 None."""
    spawn = SPAWN.search(code)
    kind = mention_kind(code)
    if kind and (WRITE_HINT.search(code) or spawn):
        return (f"{label} 안의 코드 — 보호 파일에 쓰거나 다른 명령으로 고친다", RULE_FOR[kind])
    if spawn:
        m = re.search(r"commit", code)
        commit_n = m and re.search(r"(?<![\w-])-(?!-)[A-Za-z]*n[A-Za-z]*(?![\w-])", code[m.end():])
        if NO_VERIFY.search(code) or HOOKS_PATH.search(code) or commit_n or GIT_CONFIG_ENV.search(code):
            return (f"{label} 안의 코드가 git 훅을 건너뛰거나 훅 폴더를 바꾼다", RULE_HOOKS)
    return None


def shell_inner(word, args):
    """bash -c '…' · bash -lc · powershell -Command '…' · cmd /c … 안의 명령 글. 없으면 None."""
    ps = word.startswith(("pwsh", "powershell"))
    for k, a in enumerate(args):
        tl = strip_quotes(a).lower()
        if ps:
            if tl in ("-encodedcommand", "-enc", "-ec", "-e", "-en", "-enco", "-encod", "-encode", "-encoded"):
                return "\0encoded"
            if tl in ("-c", "-command", "-c:", "-com", "-comm", "-comma", "-comman") and k + 1 < len(args):
                return " ".join(args[k + 1:])
            if tl == "-file":
                return None
        elif word == "cmd":
            if tl in ("/c", "/k", "/r") and k + 1 < len(args):
                return " ".join(args[k + 1:])
        elif re.fullmatch(r"-[a-z]*c[a-z]*", tl) and k + 1 < len(args):
            return " ".join(args[k + 1:])
        elif tl == "<<<" and k + 1 < len(args):
            return args[k + 1]
    return None


def find_parts(args):
    pats, starts, opened = [], [], False
    for k, a in enumerate(args):
        t = strip_quotes(a)
        if t.startswith("-") or t in ("(", "!", "\\("):
            opened = True
        if t.lower() in ("-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename") and k + 1 < len(args):
            pats.append(strip_quotes(args[k + 1]).lower().replace("\\", "/"))
        if not opened:
            starts.append(t)
    return pats, starts


def check_find(args, depth):
    pats, starts = find_parts(args)
    if pats:
        hit = [n for n in NAMED if any(fnmatch.fnmatchcase(n, posixpath.basename(p)) for p in pats)]
        stand = PATH_OF[hit[0]] if hit else None
    else:
        stand = PROTECTED[0] if any(covers_dir(s) or classify(s) for s in starts) else None
    if not stand:
        return None
    kind = NAMED[stand.rsplit("/", 1)[1]]
    plain = [strip_quotes(a) for a in args]
    if "-delete" in plain:
        return ("find -delete — 보호 파일을 지운다", RULE_FOR[kind])
    for k, t in enumerate(plain):
        if t in ("-exec", "-execdir", "-ok", "-okdir"):
            cmd = []
            for x in plain[k + 1:]:
                if x in (";", "\\;", "+"):
                    break
                cmd.append(x)
            if "{}" not in cmd:
                cmd.append("{}")
            got = check_bash(" ".join(stand if x == "{}" else x for x in cmd), depth + 1)
            if got:
                return (f"find -exec — {got[0]}", got[1])
    return None


def check_xargs(args, names, depth):
    repl, inner, k = None, [], 0
    while k < len(args):
        t = strip_quotes(args[k])
        if t == "-I" and k + 1 < len(args):
            repl, k = strip_quotes(args[k + 1]), k + 2
        elif t.startswith("-I") and len(t) > 2:
            repl, k = t[2:], k + 1
        elif t.startswith("--replace"):
            repl, k = (t.split("=", 1)[1] if "=" in t else "{}"), k + 1
        elif t == "-i":
            repl, k = "{}", k + 1
        elif t in ("-n", "-P", "-L", "-d", "-a", "-s", "-E", "--arg-file", "--delimiter", "--max-args", "--max-procs"):
            k += 2
        elif t.startswith("-"):
            k += 1
        else:
            inner = [strip_quotes(a) for a in args[k:]]
            break
    if not inner:
        inner = ["echo"]
    cmds = []
    for name in names or [None]:
        if name is None:
            cmds.append(inner)
        elif repl and any(repl in x for x in inner):
            cmds.append([x.replace(repl, name) for x in inner])
        else:
            cmds.append(inner + [name])
    for c in cmds:
        got = check_bash(" ".join(c), depth + 1)
        if got:
            return (f"xargs — {got[0]}", got[1])
    return None


def has_path(args):
    """PowerShell 쓰기 명령에 경로가 주어졌는가(없으면 파이프라인으로 받은 항목에 쓴다)."""
    skip = False
    for a in args:
        t = strip_quotes(a).lower()
        if skip:
            skip = False
            continue
        if t in PS_PATH_OPTS or t.startswith(tuple(o + ":" for o in PS_PATH_OPTS)):
            return True
        if t in PS_VALUE_OPTS:
            skip = True
            continue
        if t.startswith("-"):
            continue
        return True
    return False


# ---------- 쓰기 판정 ----------

def option_values(args, names, attached=()):
    vals = []
    for k, a in enumerate(args):
        t = strip_quotes(a)
        tl = t.lower()
        if tl in names and k + 1 < len(args):
            vals.append(args[k + 1])
        for pre in attached:
            if t.startswith(pre) and len(t) > len(pre) and tl not in names:
                vals.append(t[len(pre):])
    return vals


def protected_write(word, args, seg_text, pipe_names, depth):
    """이 단순 명령이 보호 파일에 쓰는가 → (사유, 규칙) 또는 None."""
    hits = [k for k in (classify(a) for a in args) if k]
    kind = hits[0] if hits else None
    if pipe_names and word in PIPE_WRITERS and not has_path(args):
        k2 = classify(pipe_names[0]) or "shared"
        return (f"{word} — 파이프라인으로 받은 보호 파일에 쓰거나 지운다", RULE_FOR[k2])
    if word in DELETE_MOVE and kind:
        return (f"{word} — 보호 파일을 지우거나 옮기거나 고친다", RULE_FOR[kind])
    if word in DIR_DESTRUCTIVE:
        plain = [a for a in args if not strip_quotes(a).startswith("-")]
        if word in MOVERS and len(plain) > 1:
            plain = plain[:-1]                       # 옮기기의 대상 폴더('.' · '..')는 지우는 것이 아니다
        dirs = [k for k in (covers_dir(a) for a in plain) if k]
        if dirs:
            return (f"{word} — 보호 파일이 든 폴더를 지우거나 옮긴다", RULE_FOR[dirs[0]])
    if word == "dd" and kind:
        return ("dd of= — 보호 파일에 쓴다", RULE_FOR[kind])
    if word in COPIERS or word in MOVERS:
        plain = [strip_quotes(a) for a in args if not strip_quotes(a).startswith("-")]
        dest_opt = option_values(args, {"-destination", "-t", "--target-directory"})
        dest = strip_quotes(dest_opt[-1]) if dest_opt else (plain[-1] if plain else "")
        srcs = [a for a in plain if a != dest]
        dk = classify(dest)
        if dk:
            return (f"{word} — 보호 파일 위에 복사한다", RULE_FOR[dk])
        dest_parts = _parts(dest)[0]
        src_kinds = [url_kind(s) or classify(s) for s in srcs]
        if dest_parts[-1:] == ["scripts"] and any(src_kinds):
            return (f"{word} — 보호 파일 이름으로 scripts 폴더에 복사한다", RULE_FOR[[k for k in src_kinds if k][0]])
        globbed = [s for s in srcs if any(fnmatch.fnmatchcase(n, posixpath.basename(s.replace("\\", "/")).lower())
                                          for n in NAMED) and any(c in s for c in "*?[")]
        if dest_parts[-1:] == ["scripts"] and globbed:
            return (f"{word} — 글롭으로 보호 파일 이름을 scripts 폴더에 복사할 수 있다", RULE_SHARED)
        dc = covers_dir(dest)
        if dc and any(covers_dir(s) for s in srcs):
            return (f"{word} — 폴더째 복사해 보호 파일을 덮는다", RULE_FOR[dc])
        return None
    if word in ("tee", "tee-object") and kind:
        return (f"{word} — 보호 파일에 쓴다", RULE_FOR[kind])
    if word in ("sed", "gsed", "perl"):
        if word != "perl":                           # sed 스크립트의 w 명령 · s///w 플래그
            scripts = option_values(args, {"-e", "--expression"})
            if not scripts:
                plain = [a for a in args if not strip_quotes(a).startswith("-")]
                scripts = plain[:1]
            for a in scripts:
                if re.search(r"(?:^|[;/}\s\d$])[wW]\s*\S", strip_quotes(a)) and mention_kind(a):
                    return (f"{word}의 w 명령 — 보호 파일에 쓴다", RULE_FOR[mention_kind(a)])
        if kind:
            for a in args:
                t = strip_quotes(a)
                if t == "--in-place" or t.startswith("--in-place="):
                    return (f"{word} -i — 보호 파일을 제자리에서 고친다", RULE_FOR[kind])
                if t.startswith("-") and not t.startswith("--"):
                    for ch in t[1:]:
                        if ch == "i":
                            return (f"{word} -i — 보호 파일을 제자리에서 고친다", RULE_FOR[kind])
                        if ch in "efl":
                            break
        return None
    if word in ("awk", "gawk", "mawk", "nawk"):
        for a in args:
            if (">" in a or "|" in a) and mention_kind(a):
                return (f"{word}의 > — 보호 파일에 쓴다", RULE_FOR[mention_kind(a)])
        if kind and any("inplace" in a for a in args):
            return (f"{word} -i inplace — 보호 파일을 제자리에서 고친다", RULE_FOR[kind])
        return None
    if word in PS_WRITERS and kind:
        return (f"{word} — 보호 파일에 쓰거나 지운다", RULE_FOR[kind])
    if word == "curl":
        outs = option_values(args, {"-o", "--output"}, attached=("-o", "--output="))
        ok = [k for k in (classify(o) for o in outs) if k]
        if not ok and any(strip_quotes(a) in ("-O", "--remote-name", "--remote-name-all") for a in args):
            ok = [k for k in (url_kind(a) for a in args) if k]
        if ok:
            return ("curl -o — 보호 파일에 내려받는다", RULE_FOR[ok[0]])
        return None
    if word == "wget":
        outs = option_values(args, {"-o", "--output-document", "--output-file"}, attached=("--output-document=",))
        ok = [k for k in (classify(o) for o in outs) if k]
        if not outs:
            ok = [k for k in (url_kind(a) for a in args if not strip_quotes(a).startswith("-")) if k]
        if ok:
            return ("wget — 보호 파일에 내려받는다", RULE_FOR[ok[0]])
        return None
    if word in ("invoke-webrequest", "iwr", "invoke-restmethod", "irm", "start-bitstransfer", "curl.exe"):
        outs = option_values(args, {"-outfile", "-destination"}, attached=("-OutFile:",))
        ok = [k for k in (classify(o) for o in outs) if k]
        if ok:
            return (f"{word} -OutFile — 보호 파일에 내려받는다", RULE_FOR[ok[0]])
        return None
    if word == "git":
        sub, rest, _ = git_sub(args)
        if sub in GIT_WRITERS:
            ks = [k for k in (classify(a) for a in rest) if k]
            if ks:
                return (f"git {sub} — 보호 파일을 되돌리거나 바꾼다", RULE_FOR[ks[0]])
            if sub in ("checkout", "restore"):
                src, paths = git_source(sub, rest)
                if src and src.upper() not in ("HEAD", "@"):
                    dk = [k for k in (covers_dir(p) for p in paths) if k]
                    if dk:
                        return (f"git {sub} {src} — 보호 파일이 든 폴더를 다른 판으로 되돌린다", RULE_FOR[dk[0]])
            if sub == "rm" and any(covers_dir(a) for a in rest if not strip_quotes(a).startswith("-")):
                return ("git rm — 보호 파일이 든 폴더를 지운다", RULE_SHARED)
        return None
    if word == "find":
        return check_find(args, depth)
    if word in ("xargs", "parallel"):
        return check_xargs(args, pipe_names, depth)
    if word in ("foreach-object", "%", "foreach"):
        if (pipe_names or kind or mention_kind(seg_text)) and PS_WRITE_WORDS.search(seg_text):
            return (f"{word} — 보호 파일에 쓰는 명령을 넘긴다", RULE_FOR[kind or mention_kind(seg_text) or "shared"])
        return None
    return None


# ---------- 구간 · 전체 ----------

def piped_text(prev):
    """파이프 앞 구간이 넘기는 글(echo · printf · Write-Output의 인자, PowerShell의 글자 하나). 모르면 ''."""
    if not prev:
        return ""
    pw, pargs = command_word(prev)
    if pw in ("echo", "printf", "write-output", "write-host"):
        return " ".join(pargs)
    if len(prev) == 1 and " " in prev[0]:
        return prev[0]                              # 'Remove-Item …' | Invoke-Expression
    return ""


def check_segment(word, args, seg, seg_text, sep, prev, pipe_names, full_text, depth):
    # 1. --no-verify
    if NO_VERIFY.search(seg_text):
        if word == "git":
            if git_no_verify(args):
                return ("git --no-verify — 훅을 건너뛴다", RULE_HOOKS)
        elif word not in EXPLAINED and not is_interp(word) and GIT_WORD.search(full_text):
            return ("--no-verify를 git에 넘길 수 있는 꼴 — 훅을 건너뛴다", RULE_HOOKS)
    if not word:
        return None
    # 2. core.hooksPath · [core] 절
    if word == "git":
        sub, rest, cvals = git_sub(args)
        if any(HOOKS_PATH.search(c) for c in cvals):
            return ("git -c core.hooksPath=… — 훅 폴더를 바꾼다", RULE_HOOKS)
        if sub == "config":
            if config_section_danger(rest):
                return ("git config로 [core] 절을 지우거나 바꾸거나 편집기로 연다 — core.hooksPath가 사라진다", RULE_HOOKS)
            if HOOKS_PATH.search(seg_text) and not config_hooks_ok(rest):
                return ("git config core.hooksPath — 훅 폴더를 바꾸거나 지운다", RULE_HOOKS)
        if sub == "commit" and commit_has_n(rest):
            return ("git commit -n — 훅을 건너뛴다(-n은 --no-verify)", RULE_HOOKS)
    elif HOOKS_PATH.search(seg_text) and word not in EXPLAINED and not is_interp(word):
        return ("core.hooksPath를 바꿀 수 있는 명령", RULE_HOOKS)
    # 3. 안쪽 명령(bash -c · eval · heredoc 아닌 파이프 입력)
    if word in SHELLS:
        inner = shell_inner(word, args)
        if inner == "\0encoded":
            return ("인코딩된 PowerShell 명령은 검사할 수 없다", RULE_HOOKS)
        if inner is not None:
            got = check_bash(inner, depth + 1)
            if got:
                return got
        elif reads_stdin(word, args) and piped_text(prev):
            got = check_bash(piped_text(prev), depth + 1)
            if got:
                return got
    if word in EVALS:
        body = " ".join(args) or piped_text(prev)
        if body:
            got = check_bash(body, depth + 1)
            if got:
                return got
    if is_interp(word):
        code = inline_code(word, args)
        if code is None and reads_stdin(word, args) and piped_text(prev):
            code = piped_text(prev)
        if code is not None:
            got = check_code(code, word)
            if got:
                return got
    # 4. 보호 파일 쓰기
    return protected_write(word, args, seg_text, pipe_names if sep == "|" else [], depth)


def check_pass(text, posix, depth):
    segs = segments(tokens(text, posix))
    pipe_names = []
    for idx, (seg, sep) in enumerate(segs):
        if sep != "|":
            pipe_names = []
        seg_text = " ".join(seg)
        for k, t in enumerate(seg[:-1]):                      # 리디렉션 대상
            if is_redir(t) and ">" in t:
                kind = classify(seg[k + 1])
                if kind:
                    return (f"리디렉션 {t} {seg[k + 1]} — 보호 파일에 쓴다", RULE_FOR[kind])
        word, args = command_word(seg)
        prev = segs[idx - 1][0] if idx and sep == "|" else None
        got = check_segment(word, args, seg, seg_text, sep, prev, pipe_names, text, depth)
        if got:
            return got
        pipe_names = pipe_names + names_from_seg(seg)
    return None


def whole_text(text):
    """낱말로 나누면 갈라지는 꼴을 글 전체로 본다."""
    if GIT_CONFIG_ENV.search(text) and HOOKS_PATH.search(text):
        return ("환경 변수(GIT_CONFIG_*)로 core.hooksPath를 바꾼다", RULE_HOOKS)
    kind = mention_kind(text)
    if kind and IO_FILE.search(text):
        return ("[IO.File] — 보호 파일에 쓴다", RULE_FOR[kind])
    if kind and PS_METHOD.search(text):
        return ("(…).Delete() 같은 메서드 — 보호 파일을 지우거나 바꾼다", RULE_FOR[kind])
    return None


HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_][\w.-]*))")


def split_heredocs(cmd):
    """heredoc 본문을 떼어 낸다 → (본문 뺀 명령 글, [(<<가 있는 줄, 본문)])."""
    lines = cmd.replace("\r\n", "\n").split("\n")
    out, docs, i = [], [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for m in HEREDOC.finditer(line):
            delim = m.group(1) or m.group(2) or m.group(3)
            body = []
            while i < len(lines) and lines[i].strip() != delim:
                body.append(lines[i])
                i += 1
            i += 1
            docs.append((line, "\n".join(body)))
    return "\n".join(out), docs


def check_heredoc(line, body, depth):
    segs = segments(tokens(line))
    for idx, (seg, _) in enumerate(segs):
        if not any(t.startswith("<<") for t in seg):
            continue
        chain = [seg] + [s for s, sep in segs[idx + 1:] if sep == "|"]
        for s in chain:
            word, _args = command_word(s)
            if is_interp(word):
                got = check_code(body, f"{word} 표준입력")
                if got:
                    return got
            elif word in SHELLS or word in EVALS:
                got = check_bash(body, depth + 1)
                if got:
                    return got
    return None


def substitutions(text):
    return (re.findall(r"\$\(([^()]*)\)", text) + re.findall(r"[<>]\(([^()]*)\)", text) +
            re.findall(r"`([^`\n]*)`", text))


def ps_concat(text):
    """PowerShell · 셸의 글자 잇기('--no-'+'verify', "a""b")를 이은 글."""
    return re.sub(r"(['\"])\s*\+\s*\1", "", text)


def check_bash(cmd, depth=0):
    """명령 글 → (사유, 규칙) 또는 None."""
    if depth > MAX_DEPTH:
        return ("겹친 셸 명령을 끝까지 풀지 못했다", RULE_HOOKS)
    text, docs = split_heredocs(cmd)
    for line, body in docs:
        got = check_heredoc(line, body, depth)
        if got:
            return got
    subs = substitutions(text)
    if subs and GIT_WORD.search(text) and any(NO_VERIFY.search(s) for s in subs):
        return ("명령 치환으로 --no-verify를 git에 넘긴다", RULE_HOOKS)
    for s in subs:
        got = check_bash(s, depth + 1)
        if got:
            return got
    variants = [text]
    if ps_concat(text) != text:
        variants.append(ps_concat(text))
    for v in variants:
        for candidate in (v, " ".join(tokens(v, posix=True))):
            got = whole_text(candidate)
            if got:
                return got
        for posix in (False, True):
            got = check_pass(v, posix, depth)
            if got:
                return got
    return None


def norm_path(p):
    """경로 → 비교용 꼴: '/' 구분, 드라이브 글자 뗌, '..' 풀기, 소문자. Windows가 무시하는 끝의 점·공백과 ::$DATA도 뗀다."""
    p = p.strip().replace("\\", "/")
    p = re.sub(r"^[A-Za-z]:", "", p)
    p = re.sub(r"(?i)::\$data$", "", p)
    p = "/".join(part.rstrip(" .") if part not in (".", "..") else part for part in p.split("/"))
    p = posixpath.normpath(p) if p else p
    return p.lower()


def check_edit(path):
    n = norm_path(path)
    for prot in PROTECTED:
        if n == prot or n.endswith("/" + prot):
            return (f"{prot} — 보호 파일을 고친다", RULE_SHARED)
    for prot in GUARD_FILES + HOOK_PATHS:
        if n == prot or n.endswith("/" + prot):
            return (f"{prot} — 훅 · 가드 파일을 고친다(훅 건너뛰기와 같다)", RULE_HOOKS)
    if HOOK_DIR in n.split("/"):
        return (f"{HOOK_DIR}/ — 훅 파일을 고친다(훅 건너뛰기와 같다)", RULE_HOOKS)
    return None


def read_input(stream):
    raw = stream.buffer.read() if hasattr(stream, "buffer") else stream.read()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("tool_input"), dict):
        raise ValueError("tool_input")
    return data


def run(mode, stdin, err):
    try:
        data = read_input(stdin)
        ti = data["tool_input"]
        if mode == "bash":
            cmd = ti.get("command")
            if not isinstance(cmd, str):
                raise ValueError("command")
            got = check_bash(cmd)
        elif mode == "edit":
            path = ti.get("file_path", ti.get("notebook_path"))
            if not isinstance(path, str) or not path:
                raise ValueError("file_path")
            got = check_edit(path)
        else:
            raise ValueError("mode")
    except Exception:
        print("Claude 가드: 가드 입력을 읽지 못함 — 안전을 위해 막는다(fail-closed). 훅 설정(.claude/settings.json)과 "
              "scripts/claude_guard.py의 모드(bash·edit)를 확인하고, 운영자에게 알린다.", file=err)
        return BLOCK
    if got is None:
        return 0
    why, rule = got
    print(f"Claude 가드가 막음: {why}. 규칙: {rule}.", file=err)
    print(INSTEAD, file=err)
    return BLOCK


def main():
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    return run(mode, sys.stdin, sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
