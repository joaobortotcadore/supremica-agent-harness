"""Structural summary of .wmod/.xml files (no engine needed)."""
from .errors import CLIError
from . import modeling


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
