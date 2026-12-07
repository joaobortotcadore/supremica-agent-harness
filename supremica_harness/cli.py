"""Repository CLI: model editing plus the real Waters/Supremica engine."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from . import modeling

MAIN_CLASS = "net.sourceforge.waters.model.analysis.cli.CommandLineTool"
ALGORITHMS = ("mono", "comp", "bdd", "gnb", "mod", "native", "po", "slice", "sup", "trcomp", "trmono")
CHECKS = {"nonblocking": "conf", "controllable": "cont", "deadlock": "dl", "language-inclusion": "lang",
          "diagnosable": "diag", "coobservable": "coobs", "loop": "loop"}


class CLIError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise CLIError(message)


def installation(value=None):
    explicit = value or os.environ.get("SUPREMICA_HOME")
    if explicit:
        home = Path(explicit).expanduser().resolve()
    else:
        subpaths = (
            ("waters/windows/waters", "waters/windows", "waters", "waters/linux/waters")
            if os.name == "nt"
            else ("waters/linux/waters", "waters/linux", "waters", "waters/windows/waters")
        )
        roots = [Path.cwd(), *Path(__file__).resolve().parents]
        candidates = [root / sub for root in roots for sub in subpaths]
        home = next((p for p in candidates if (p / "Supremica.jar").is_file()), candidates[0])
    if not (home / "Supremica.jar").is_file():
        raise CLIError(f"Supremica.jar não encontrado em {home}. Use --home ou SUPREMICA_HOME.")
    return home


def execute(args, native):
    home = installation(args.home)
    java = shutil.which(args.java or os.environ.get("SUPREMICA_JAVA") or "java")
    if not java:
        raise CLIError("Java não encontrado. Configure PATH ou --java.")
    command = [java, "-Djava.awt.headless=true", "-Dfile.encoding=UTF-8", "-Duser.language=en",
               "-Duser.country=US", f"-Djava.library.path={home}", f"-Xmx{args.heap}",
               "-cp", str(home / "*"), MAIN_CLASS] + native
    try:
        proc = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=args.timeout)
    except subprocess.TimeoutExpired as exc:
        raise CLIError(f"Tempo limite excedido ({args.timeout}s); processo Java encerrado.") from exc
    if proc.returncode or "FATAL ERROR" in proc.stderr or "FATAL ERROR" in proc.stdout:
        raise CLIError((proc.stderr or proc.stdout).strip() or f"Java terminou com código {proc.returncode}")
    return {"command": command, "returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}


def input_file(value):
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise CLIError(f"Arquivo não encontrado: {path}")
    return path


def xml_info(path):
    root = modeling.read_xml(path)
    local = lambda node: node.tag.rsplit("}", 1)[-1]
    if local(root) not in ("Module", "ProductDES"):
        raise CLIError(f"Formato não suportado: {local(root)}")
    return {"path": str(path), "name": root.get("Name"), "format": local(root),
            "components": [{"name": n.get("Name"), "kind": n.get("Kind"),
                            "states": sum(local(s) in ("SimpleNode", "State") for s in n.iter()),
                            "transitions": sum(local(s) in ("Transition", "Edge") for s in n.iter())}
                           for n in root.iter() if local(n) in ("SimpleComponent", "Instance", "Automaton")],
            "events": [{"name": n.get("Name"), "kind": n.get("Kind")}
                       for n in root.iter() if local(n) in ("EventDecl", "Event")]}


def analyze(args):
    model = input_file(args.model)
    operation = {"verify": CHECKS.get(getattr(args, "property", "")),
                 "synthesize": "synth", "sync": "sync", "count": "count"}[args.command]
    output = Path(args.output).expanduser().resolve() if getattr(args, "output", None) else None
    if output:
        if output == model:
            raise CLIError("A saída deve ser diferente da entrada.")
        if output.exists() and not args.overwrite:
            raise CLIError(f"Saída já existe: {output}. Use --overwrite.")
        if output.suffix.lower() != ".wmod":
            raise CLIError("Use a extensão .wmod para a saída de synthesize.")
        if not output.parent.is_dir():
            raise CLIError(f"Diretório de saída não existe: {output.parent}")
    with tempfile.TemporaryDirectory(prefix="supremica-") as folder:
        stats = Path(folder) / "stats.csv"
        artifact = Path(folder) / ("result" + output.suffix) if output else None
        native = [f"-{args.algorithm}", f"-{operation}"]
        native += ["-csv", str(stats)]
        if artifact:
            native += ["-o", str(artifact)]
        if args.stats:
            native.append("-stats")
        result = execute(args, native + ["--", str(model)])
        rows = []
        if stats.is_file():
            with stats.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
        if len(rows) != 1 or rows[0].get("Result") not in ("true", "false"):
            raise CLIError("O Supremica não concluiu a análise.\n" + result["stdout"] + result["stderr"])
        result.update(operation=args.command, model=str(model),
                      satisfied=rows[0]["Result"] == "true" if rows else None,
                      statistics=rows, output=None)
        if artifact and artifact.is_file():
            if artifact.suffix.lower() == ".wmod":
                modeling.save_model(modeling.read_model(artifact), artifact, overwrite=True)
            xml_info(artifact)
            if args.overwrite:
                shutil.copyfile(artifact, output)
            else:
                with output.open("xb") as target, artifact.open("rb") as source:
                    shutil.copyfileobj(source, target)
            result["output"] = str(output)
        elif artifact and result["satisfied"]:
            raise CLIError("O Supremica não produziu a saída solicitada.")
        return result


def parser():
    shared = Parser(add_help=False)
    shared.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    for option, help_text in (("home", "diretório dos JARs"), ("java", "executável Java"), ("heap", "memória Java, ex.: 512m")):
        shared.add_argument(f"--{option}", default=argparse.SUPPRESS, help=help_text)
    shared.add_argument("--timeout", type=float, default=argparse.SUPPRESS, help="limite total em segundos")
    p = Parser(prog="supremica-cli", parents=[shared], description="Modelagem e análise Waters/Supremica.")
    subs = p.add_subparsers(dest="command")
    subs.add_parser("doctor", parents=[shared], help="diagnóstico do ambiente Waters/Supremica")
    info = subs.add_parser("inspect", parents=[shared], help="resumo da estrutura XML")
    info.add_argument("model")
    help_cmd = subs.add_parser("native-help", parents=[shared], help="opções oficiais da CLI nativa do Supremica")
    help_cmd.add_argument("--algorithm", choices=ALGORITHMS, default="mono")
    help_cmd.add_argument("--operation", choices=sorted(set(CHECKS.values()) | {"synth", "sync", "count"}), default="synth")
    raw = subs.add_parser("native", parents=[shared], help="argumentos nativos após --")
    raw.add_argument("args", nargs=argparse.REMAINDER)
    for group, actions in {"model": ("new", "show", "build", "layout"), "event": ("add",),
                           "automaton": ("add", "alphabet"), "state": ("add", "set"),
                           "transition": ("add", "remove")}.items():
        group_parser = subs.add_parser(group, parents=[shared], help="modelagem de autômatos FSM")
        action_parsers = group_parser.add_subparsers(dest="action", required=True)
        for action in actions:
            sub = action_parsers.add_parser(action, parents=[shared])
            if group == "model" and action == "build":
                sub.add_argument("definition", help="definição JSON completa")
                sub.add_argument("-o", "--output", required=True)
                sub.add_argument("--overwrite", action="store_true")
                continue
            sub.add_argument("model", help="arquivo .wmod; edições salvam no próprio arquivo")
            if group == "model":
                if action == "new":
                    sub.add_argument("--name", required=True)
                elif action == "layout":
                    sub.add_argument("--force", action="store_true")
            elif group in ("event", "automaton"):
                sub.add_argument("name")
                if action == "alphabet":
                    sub.add_argument("events", nargs="+")
                else:
                    sub.add_argument("--kind", required=True, choices=("plant", "spec") if group == "automaton" else ("controllable", "uncontrollable"))
            else:
                sub.add_argument("automaton")
                if group == "state":
                    sub.add_argument("name")
                    sub.add_argument("--initial", action=argparse.BooleanOptionalAction, default=None)
                    sub.add_argument("--marked", action=argparse.BooleanOptionalAction, default=None)
                else:
                    for field in ("source", "event", "target"):
                        sub.add_argument(field)
    for command in ("verify", "synthesize", "sync", "count"):
        sub = subs.add_parser(command, parents=[shared])
        sub.add_argument("model")
        sub.add_argument("--algorithm", choices=ALGORITHMS, default="mono")
        sub.add_argument("--stats", action="store_true")
        if command == "verify":
            sub.add_argument("property", choices=CHECKS)
        if command == "synthesize":
            sub.add_argument("-o", "--output", required=True)
            sub.add_argument("--overwrite", action="store_true")
    return p


def dispatch(args):
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        raise CLIError("--timeout deve ser positivo e finito.")
    if args.command in ("model", "event", "automaton", "state", "transition"):
        return modeling.dispatch(args)
    if args.command == "inspect":
        return xml_info(input_file(args.model))
    if args.command == "doctor":
        result = execute(args, ["-version"])
        result["home"] = str(installation(args.home))
        return result
    if args.command == "native-help":
        return execute(args, [f"-{args.algorithm}", f"-{args.operation}", "-help"])
    if args.command == "native":
        native = args.args[1:] if args.args[:1] == ["--"] else args.args
        if not native:
            raise CLIError("Informe argumentos nativos após --. Consulte native-help.")
        return execute(args, native)
    return analyze(args)


def emit(result, as_json):
    if as_json or "stdout" not in result:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["stdout"], end="")
        if result.get("stderr"):
            print(result["stderr"], end="", file=sys.stderr)
        if result.get("output"):
            print("Arquivo: " + result["output"])


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in (argv[:argv.index("--")] if "--" in argv else argv)
    try:
        args = parser().parse_args(argv)
        for key, value in {"json": False, "home": None, "java": None, "heap": "512m", "timeout": 120.0}.items():
            if not hasattr(args, key):
                setattr(args, key, value)
        if args.command is None:
            if args.json or not sys.stdin.isatty():
                raise CLIError("Informe um comando. Use --help.")
            print("Supremica CLI. Digite help, exit ou um comando.")
            while True:
                try:
                    line = input("supremica> ").strip()
                except EOFError:
                    break
                if line in ("exit", "quit"):
                    break
                if not line:
                    continue
                config = ["--heap", args.heap, "--timeout", str(args.timeout)]
                for key in ("home", "java"):
                    if getattr(args, key):
                        config += [f"--{key}", getattr(args, key)]
                try:
                    tokens = shlex.split(line, posix=False)
                    tokens = [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'" else t for t in tokens]
                    main(config + (["--help"] if line == "help" else tokens))
                except SystemExit:
                    pass
                except ValueError as exc:
                    print(f"Erro: {exc}", file=sys.stderr)
            return 0
        emit(dispatch(args), args.json)
        return 0
    except (ValueError, OSError, ET.ParseError) as exc:
        if as_json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"Erro: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
