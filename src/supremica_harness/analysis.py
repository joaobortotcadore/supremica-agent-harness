"""Verification, synthesis, synchronous product and state count via the real engine."""
import csv
from pathlib import Path
import shutil
import tempfile

from . import modeling
from .engine import execute, input_file
from .errors import CLIError
from .inspection import xml_info

ALGORITHMS = ("mono", "comp", "bdd", "gnb", "mod", "native", "po", "slice", "sup", "trcomp", "trmono")
CHECKS = {"nonblocking": "conf", "controllable": "cont", "deadlock": "dl", "language-inclusion": "lang",
          "diagnosable": "diag", "coobservable": "coobs", "loop": "loop"}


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
