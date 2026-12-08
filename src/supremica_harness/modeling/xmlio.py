"""Waters module XML: namespaces, safe reading and saving."""
from pathlib import Path
import xml.etree.ElementTree as ET

NS = "http://waters.sourceforge.net/xsd/module"
ET.register_namespace("", NS)
ET.register_namespace("B", "http://waters.sourceforge.net/xsd/base")


def tag(value):
    return f"{{{NS}}}{value}"


def name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Nome deve ser uma string não vazia.")
    return value


def read_xml(path):
    raw = Path(path).read_bytes()
    probe = raw.replace(b"\x00", b"").upper()
    if b"<!DOCTYPE" in probe or b"<!ENTITY" in probe:
        raise ValueError("XML com DTD/entidades não é aceito.")
    return ET.fromstring(raw)


def read_model(path):
    root = read_xml(path)
    if root.tag != tag("Module"):
        raise ValueError("A modelagem exige um Module Waters (.wmod).")
    for section in ("EventDeclList", "ComponentList"):
        if root.find(tag(section)) is None:
            raise ValueError(f"Module sem {section}.")
    return root


def find_named(parent, kind, value):
    matches = [] if parent is None else [n for n in parent.findall(tag(kind)) if n.get("Name") == value]
    if len(matches) != 1:
        raise ValueError(f"{kind} '{value}': esperado um elemento, encontrados {len(matches)}.")
    return matches[0]
