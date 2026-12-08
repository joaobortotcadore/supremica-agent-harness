"""Write a module to disk (exclusive create or atomic replace) after applying layout."""
import os
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from .layout import layout


def save_model(root, path, overwrite=False):
    path = Path(path).expanduser().resolve()
    if path.suffix.lower() != ".wmod":
        raise ValueError("O modelo deve ter extensão .wmod.")
    layout(root)
    ET.indent(root, space="  ")
    content = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if not overwrite:
        with path.open("xb") as stream:
            stream.write(content)
    else:
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
                temporary = stream.name
                stream.write(content)
            os.replace(temporary, path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
    return {"model": str(path), "name": root.get("Name"), "saved": True}
