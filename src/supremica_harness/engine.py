"""Locate Waters/Supremica and run its native command-line tool."""
import os
from pathlib import Path
import shutil
import subprocess

from .errors import CLIError

MAIN_CLASS = "net.sourceforge.waters.model.analysis.cli.CommandLineTool"


def installation(value=None):
    explicit = value or os.environ.get("SUPREMICA_HOME")
    if explicit:
        home = Path(explicit).expanduser().resolve()
    else:
        subpaths = ("waters",)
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
