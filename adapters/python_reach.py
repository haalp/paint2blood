"""What reaches outside of a program: the network, other processes and files that are written. python.py says so of each function that
leads there, and stops it when it happens while the project's own code runs."""
import ast, os, sys

NETWORK, PROCESS, FILES = "reaches the network", "starts or stops processes", "writes files"
OUTSIDE = {NETWORK: """aiohttp boto3 botocore fake_useragent ftplib grpc http.client http.server httpx httpx2 imaplib mysql nntplib openai paramiko playwright poplib praw
               psycopg2 pymongo redis requests selenium smtplib socket socketserver ssl stripe telnetlib tweepy twilio urllib.request urllib.robotparser urllib3 websocket websockets
               xmlrpc yfinance asyncio.open_connection asyncio.start_server""",
           PROCESS: """asyncio.create_subprocess_exec asyncio.create_subprocess_shell concurrent.futures.ProcessPoolExecutor multiprocessing os.abort os.execl os.execle os.execlp os.execlpe
               os.execv os.execve os.execvp os.execvpe os.fork os.forkpty os.kill os.killpg os.popen os.posix_spawn os.posix_spawnp os.spawnl os.spawnle os.spawnlp os.spawnlpe os.spawnv
               os.spawnve os.spawnvp os.spawnvpe os.startfile os.system pty subprocess webbrowser""",
           FILES: """cv2.imwrite dbm logging.FileHandler logging.basicConfig numpy.save numpy.savetxt numpy.savez os.chmod os.chown os.link os.makedirs os.mkdir os.mkfifo os.remove
               os.removedirs os.rename os.renames os.replace os.rmdir os.symlink os.truncate os.unlink os.utime shelve shutil.copy shutil.copy2 shutil.copyfile shutil.copymode
               shutil.copystat shutil.copytree shutil.make_archive shutil.move shutil.rmtree shutil.unpack_archive sqlite3 tempfile"""}
OUTSIDE = {name: what for what, names in OUTSIDE.items() for name in names.split()}
WRITERS = {"write_text", "write_bytes", "savefig", "imwrite"}


def full_name(n, homes):
    """`requests.get` for `get` from `from requests import get`, or "" for what isn't imported."""
    parts = []
    while isinstance(n, ast.Attribute):
        parts.append(n.attr)
        n = n.value
    if not isinstance(n, ast.Name) or n.id not in homes:
        return ""
    return ".".join(x for x in (*homes[n.id], *reversed(parts)) if x)


def outside(name):
    """What a name of a library reaches, with that name, or ""."""
    parts = name.split(".")
    for i in range(1, len(parts) + 1):
        if ".".join(parts[:i]) in OUTSIDE:
            found = ".".join(parts[:i])
            return f"{OUTSIDE[found]} through {found}"
    return ""


def written(call, homes):
    """Whether this is open() for writing, or with a mode that only the running program knows."""
    name = call.func.id if isinstance(call.func, ast.Name) and call.func.id not in homes else full_name(call.func, homes)
    if name not in ("open", "io.open", "codecs.open", "gzip.open", "bz2.open", "lzma.open", "os.open"):
        return isinstance(call.func, ast.Attribute) and (call.func.attr in WRITERS or call.func.attr == "open" and any(
            isinstance(x, ast.Constant) and isinstance(x.value, str) and set(x.value) & set("wax+") and set(x.value) <= set("rwaxbt+") for x in call.args[:1]))
    mode = next((k.value for k in call.keywords if k.arg in ("mode", "flags")), call.args[1] if len(call.args) > 1 else ast.Constant("r"))
    return not isinstance(mode, ast.Constant) or not isinstance(mode.value, str) or bool(set(mode.value) & set("wax+"))


def direct(node, homes, bound):
    """What this code itself reaches, or "". `bound`: names of the module that stand for something that does, such as SESSION."""
    homes = {**homes, **{x.partition(".")[0]: (x.partition(".")[0], "") for x in homes if "." in x}}  # import urllib.request
    for n in ast.walk(node):
        if isinstance(n, ast.Import):
            homes.update({(x.asname or x.name).split(".")[0]: (x.name if x.asname else x.name.split(".")[0], "") for x in n.names})
        elif isinstance(n, ast.ImportFrom) and not n.level:
            homes.update({x.asname or x.name: (n.module, x.name) for x in n.names})
    own = {x.arg for x in ast.walk(node) if isinstance(x, ast.arg)} | {x.id for x in ast.walk(node) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
    for n in ast.walk(node):
        if isinstance(n, (ast.Name, ast.Attribute)):
            base = n
            while isinstance(base, ast.Attribute):
                base = base.value
            if not isinstance(base, ast.Name) or base.id in own:
                continue
            found = outside(full_name(n, homes)) or bound.get(base.id, "")
            if found:
                return found
        elif isinstance(n, ast.Call) and written(n, homes):
            return FILES
    return ""


def reaching(project, types):
    """For each function, method and class that leads outside, by module and name, what it does."""
    found, uses = {}, {}
    for module, _, functions, _, _, _, classes, homes in project:
        bound = {}
        for n in getattr(homes, "loaded", []):
            if isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value:
                reached = direct(ast.Expr(n.value), homes, bound)
                for to in n.targets if isinstance(n, ast.Assign) else [n.target]:
                    if reached and isinstance(to, ast.Name):
                        bound[to.id] = reached
        bodies = {**functions, **classes, **{f"{c}.{n.name}": n for c, made in classes.items() for n in made.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}}
        for name, node in bodies.items():
            if isinstance(node, ast.ClassDef):  # what making one does, not what its methods can
                kept = [n for n in node.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) or n.name in ("__init__", "__new__", "__post_init__")]
                node = ast.Module([*(ast.Expr(x) for x in [*node.bases, *node.decorator_list]), *kept], [])
            reached = direct(node, homes, bound)
            if reached:
                found[module, name] = reached
            uses[module, name] = {at for n in ast.walk(node) if isinstance(n, (ast.Name, ast.Attribute)) and isinstance(n.ctx, ast.Load)
                                  for at in (types.find(module, n, types.functions), types.find(module, n, types.classes)) if at}
    moved = True
    while moved:
        moved = False
        for at, used in uses.items():
            lead = next((x for x in sorted(used) if x in found and x != at), None) if at not in found else None
            if lead:
                what = next(x for x in (NETWORK, PROCESS, FILES) if x in found[lead])
                found[at], moved = f"calls {lead[1]}, which {what}", True
    return found


class Reaches(PermissionError):
    """Raised for the project's code instead of what it was about to do."""


EVENTS = {**dict.fromkeys(("socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo",
                           "urllib.Request", "http.client.connect", "smtplib.connect", "ftplib.connect", "imaplib.open", "poplib.connect"), NETWORK),
          **dict.fromkeys(("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty", "os.kill", "os.killpg", "pty.spawn", "webbrowser.open", "os.startfile"), PROCESS),
          **dict.fromkeys(("os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.link", "os.symlink", "os.truncate", "os.chmod", "os.chown", "os.utime", "os.setxattr", "os.removexattr",
                           "shutil.copyfile", "shutil.copymode", "shutil.copystat", "shutil.copytree", "shutil.move", "shutil.rmtree", "shutil.make_archive", "shutil.unpack_archive",
                           "tempfile.mkstemp", "tempfile.mkdtemp", "sqlite3.connect"), FILES)}
stopped = []  # what was stopped, so that a function that goes on after the error is noticed too


def loads_library(root):
    """Whether this happens while a library is imported, and not in the project's own code: some look for fonts, or keep a cache."""
    frame = sys._getframe(2)
    while frame:
        name = frame.f_code.co_filename
        if name.startswith("<frozen importlib"):
            return True
        if name.startswith(root):
            return False
        frame = frame.f_back
    return False


def guard(root):
    """From here on, nothing that runs in this process reaches outside."""
    root = os.path.join(os.path.realpath(root), "")
    writing = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    sys.dont_write_bytecode = True

    def hook(event, args):
        what = EVENTS.get(event)
        if event == "open":
            path, _, flags = args
            if isinstance(flags, int) and flags & writing and not isinstance(path, int) and path not in (os.devnull, os.devnull.encode()):
                what = FILES
        if not what or event == "sqlite3.connect" and args and args[0] == ":memory:" or what != NETWORK and loads_library(root):
            return
        stopped.append(what)
        raise Reaches(f"paint2blood doesn't let it run: it {what} ({event})")

    sys.addaudithook(hook)
