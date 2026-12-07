"""Native Waters FSM modeling and basic graphical layout."""
import json
import math
import os
from pathlib import Path
import tempfile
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


def new_model(title):
    root = ET.Element(tag("Module"), Name=name(title))
    events = ET.SubElement(root, tag("EventDeclList"))
    ET.SubElement(events, tag("EventDecl"), Name=":accepting", Kind="PROPOSITION")
    ET.SubElement(root, tag("ComponentList"))
    return root


def graph(root, component):
    node = find_named(root.find(tag("ComponentList")), "SimpleComponent", component)
    result = node.find(tag("Graph"))
    if result is None:
        raise ValueError(f"Componente sem Graph: {component}")
    nodes = result.find(tag("NodeList"))
    if nodes is not None and any(n.tag != tag("SimpleNode") for n in nodes):
        raise ValueError("Edição disponível apenas para estados simples.")
    return result


def section(g, kind):
    result = g.find(tag(kind))
    if result is None:
        result = ET.Element(tag(kind))
        order = {tag("LabelBlock"): 0, tag("NodeList"): 1, tag("EdgeList"): 2}
        index = next((i for i, n in enumerate(g) if order.get(n.tag, 3) > order[tag(kind)]), len(g))
        g.insert(index, result)
    return result


def add_event(root, value, kind):
    name(value)
    if kind not in ("controllable", "uncontrollable"):
        raise ValueError("Evento deve ser controllable ou uncontrollable.")
    events = root.find(tag("EventDeclList"))
    if any(n.get("Name") == value for n in events):
        raise ValueError(f"Evento já existe: {value}")
    ET.SubElement(events, tag("EventDecl"), Name=value, Kind=kind.upper())


def check_event(root, value):
    event = find_named(root.find(tag("EventDeclList")), "EventDecl", value)
    if event.get("Kind") not in ("CONTROLLABLE", "UNCONTROLLABLE"):
        raise ValueError(f"{value} não é um evento de transição.")


def add_automaton(root, value, kind):
    name(value)
    if kind not in ("plant", "spec"):
        raise ValueError("Autômato deve ser plant ou spec.")
    components = root.find(tag("ComponentList"))
    if any(n.get("Name") == value for n in components):
        raise ValueError(f"Componente já existe: {value}")
    component = ET.SubElement(components, tag("SimpleComponent"), Name=value, Kind=kind.upper())
    ET.SubElement(component, tag("Graph"))


def set_state(root, component, value, initial=None, marked=None, create=False):
    nodes = section(graph(root, component), "NodeList")
    if create:
        name(value)
        if any(n.get("Name") == value for n in nodes):
            raise ValueError(f"Estado já existe: {value}")
        node = ET.SubElement(nodes, tag("SimpleNode"), Name=value)
    else:
        node = find_named(nodes, "SimpleNode", value)
    if initial is not None:
        if initial:
            for other in nodes:
                other.attrib.pop("Initial", None)
            node.set("Initial", "true")
        else:
            node.attrib.pop("Initial", None)
    if marked is not None:
        events = node.find(tag("EventList"))
        if marked:
            declaration = find_named(root.find(tag("EventDeclList")), "EventDecl", ":accepting")
            if declaration.get("Kind") != "PROPOSITION":
                raise ValueError(":accepting deve ser uma proposição.")
            if events is None:
                events = ET.Element(tag("EventList"))
                node.insert(0, events)
            if not any(n.get("Name") == ":accepting" for n in events):
                ET.SubElement(events, tag("SimpleIdentifier"), Name=":accepting")
        elif events is not None:
            for n in list(events):
                if n.tag == tag("SimpleIdentifier") and n.get("Name") == ":accepting":
                    events.remove(n)
            if not len(events):
                node.remove(events)


def set_alphabet(root, component, events):
    if not isinstance(events, list) or not events or any(not isinstance(e, str) for e in events) or len(set(events)) != len(events):
        raise ValueError("O alfabeto deve ser uma lista não vazia de eventos distintos.")
    for event in events:
        check_event(root, event)
    block = section(graph(root, component), "LabelBlock")
    block.clear()
    for event in events:
        ET.SubElement(block, tag("SimpleIdentifier"), Name=event)


def transition(root, component, source, event, target, remove=False):
    g = graph(root, component)
    nodes = section(g, "NodeList")
    for state in (source, target):
        find_named(nodes, "SimpleNode", state)
    check_event(root, event)
    edges = section(g, "EdgeList")
    for edge in list(edges):
        labels = edge.find(tag("LabelBlock"))
        identifiers = [] if labels is None else list(labels.findall(tag("SimpleIdentifier")))
        if edge.get("Source") != source or not any(n.get("Name") == event for n in identifiers):
            continue
        if not remove:
            raise ValueError(f"Já existe transição de {source} com {event}; remova-a antes de alterar.")
        if edge.get("Target") == target:
            if edge.find(tag("GuardActionBlock")) is not None:
                raise ValueError("Remoção com guardas/ações não é suportada.")
            for n in identifiers:
                if n.get("Name") == event:
                    labels.remove(n)
            if not labels.findall(tag("SimpleIdentifier")):
                edges.remove(edge)
            if not len(edges):
                g.remove(edges)
            return
    if remove:
        raise ValueError("Transição não encontrada.")
    # Waters represents several events with the same source and target as
    # multiple identifiers in one LabelBlock. Keeping them as parallel edges
    # gives both edges identical geometry and can make the Supremica 2.7.1
    # editor hang while rendering the component.
    for edge in list(edges):
        if edge.get("Source") != source or edge.get("Target") != target:
            continue
        if edge.find(tag("GuardActionBlock")) is not None:
            continue
        labels = edge.find(tag("LabelBlock"))
        if labels is None:
            labels = ET.SubElement(edge, tag("LabelBlock"))
        ET.SubElement(labels, tag("SimpleIdentifier"), Name=event)
        return
    edge = ET.SubElement(edges, tag("Edge"), Source=source, Target=target)
    ET.SubElement(ET.SubElement(edge, tag("LabelBlock")), tag("SimpleIdentifier"), Name=event)


def layout(root, force=False):
    def geometry(parent, kind, points, before=()):
        existing = parent.find(tag(kind))
        if existing is not None:
            if not force:
                return
            parent.remove(existing)
        node = ET.Element(tag(kind))
        index = next((i for i, child in enumerate(parent) if child.tag in {tag(k) for k in before}), len(parent))
        parent.insert(index, node)
        if kind == "LabelGeometry":
            node.set("Anchor", "NW")
        for x, y in points:
            ET.SubElement(node, tag("Point"), X=str(round(x)), Y=str(round(y)))

    for component in root.findall(f"{tag('ComponentList')}/{tag('SimpleComponent')}"):
        g = component.find(tag("Graph"))
        if g is None:
            continue
        nodes = g.findall(f"{tag('NodeList')}/{tag('SimpleNode')}")
        radius = max(140, len(nodes) * 32)
        positions = {}
        # Assign missing states unused slots even during incremental editing.
        occupied = {(float(p.get("X")), float(p.get("Y"))) for p in g.findall(f"{tag('NodeList')}/{tag('SimpleNode')}/{tag('PointGeometry')}/{tag('Point')}")} if not force else set()
        for i, node in enumerate(nodes):
            angle = 2 * math.pi * i / max(1, len(nodes)) + math.pi
            point = (round(radius + 100 + radius * math.cos(angle)), round(radius + 100 + radius * math.sin(angle)))
            if not force and node.find(tag("PointGeometry")) is None:
                while point in occupied:
                    point = (point[0] + 200, point[1])
            occupied.add(point)
            geometry(node, "PointGeometry", [point], ("InitialArrowGeometry", "LabelGeometry"))
            actual = node.find(f"{tag('PointGeometry')}/{tag('Point')}")
            positions[node.get("Name")] = (float(actual.get("X")), float(actual.get("Y")))
            if node.get("Initial") in ("true", "1"):
                geometry(node, "InitialArrowGeometry", [(-45, 0)], ("LabelGeometry",))
            geometry(node, "LabelGeometry", [(18, 18)])
        for edge in g.findall(f"{tag('EdgeList')}/{tag('Edge')}"):
            source, target = edge.get("Source"), edge.get("Target")
            if source not in positions or target not in positions:
                continue
            x1, y1 = positions[source]
            x2, y2 = positions[target]
            if source == target:
                # Waters/Supremica 2.7.1 encodes a self-loop with one spline
                # control point. Two points look plausible in the XML and are
                # accepted by the analyser, but the graphical editor hangs
                # while opening the component.
                points = [(x1, y1 - 70)]
            else:
                length = math.hypot(x2 - x1, y2 - y1)
                bend = min(55, length / 4)
                points = [((x1 + x2) / 2 - (y2 - y1) * bend / max(1, length),
                           (y1 + y2) / 2 + (x2 - x1) * bend / max(1, length))]
            geometry(edge, "SplineGeometry", points, ("EndPointGeometry", "GuardActionBlock"))
            block = edge.find(tag("LabelBlock"))
            if block is not None:
                geometry(block, "LabelGeometry", [(0, -20)])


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


def describe(root):
    result = {"name": root.get("Name"), "events": [], "automata": []}
    for event in root.find(tag("EventDeclList")):
        if event.get("Kind") != "PROPOSITION":
            result["events"].append({"name": event.get("Name"), "kind": event.get("Kind", "").lower()})
    for comp in root.find(tag("ComponentList")):
        if comp.tag != tag("SimpleComponent"):
            continue
        g = graph(root, comp.get("Name"))
        item = {"name": comp.get("Name"), "kind": comp.get("Kind", "").lower(), "states": [], "transitions": []}
        for state in g.findall(f"{tag('NodeList')}/{tag('SimpleNode')}"):
            item["states"].append({"name": state.get("Name"), "initial": state.get("Initial") in ("true", "1"),
                                   "marked": any(n.get("Name") == ":accepting" for n in state.findall(f"{tag('EventList')}/{tag('SimpleIdentifier')}"))})
        for edge in g.findall(f"{tag('EdgeList')}/{tag('Edge')}"):
            for event in edge.findall(f"{tag('LabelBlock')}/{tag('SimpleIdentifier')}"):
                item["transitions"].append({"source": edge.get("Source"), "event": event.get("Name"), "target": edge.get("Target")})
        block = g.find(tag("LabelBlock"))
        if block is not None:
            item["alphabet"] = [n.get("Name") for n in block.findall(tag("SimpleIdentifier"))]
        result["automata"].append(item)
    result["scope"] = "simple-fsm; expressions, guards/actions and instances are not expanded"
    return result


def build(definition):
    def fields(value, required, optional=()):
        if not isinstance(value, dict) or set(required) - value.keys() or value.keys() - set(required) - set(optional):
            raise ValueError(f"Objeto inválido; campos obrigatórios: {', '.join(required)}; opcionais: {', '.join(optional)}")

    def array(value):
        if not isinstance(value, list):
            raise ValueError("Esperada uma lista JSON.")
        return value

    fields(definition, ("name", "events", "automata"))
    root = new_model(definition["name"])
    for event in array(definition["events"]):
        fields(event, ("name", "kind"))
        add_event(root, event["name"], event["kind"])
    for automaton in array(definition["automata"]):
        fields(automaton, ("name", "kind", "states", "transitions"), ("alphabet",))
        component = automaton["name"]
        add_automaton(root, component, automaton["kind"])
        states = array(automaton["states"])
        for state in states:
            fields(state, ("name",), ("initial", "marked"))
            if any(type(state.get(k, False)) is not bool for k in ("initial", "marked")):
                raise ValueError("initial e marked devem ser booleanos JSON.")
            set_state(root, component, state["name"], state.get("initial", False), state.get("marked", False), create=True)
        if sum(s.get("initial", False) for s in states) != 1:
            raise ValueError(f"{component}: defina exatamente um estado inicial.")
        if "alphabet" in automaton:
            set_alphabet(root, component, array(automaton["alphabet"]))
        for edge in array(automaton["transitions"]):
            fields(edge, ("source", "event", "target"))
            transition(root, component, edge["source"], edge["event"], edge["target"])
    if not definition["automata"]:
        raise ValueError("Defina pelo menos um autômato.")
    return root


def dispatch(args):
    if args.command == "model":
        if args.action == "new":
            return save_model(new_model(args.name), args.model)
        if args.action == "build":
            with Path(args.definition).open(encoding="utf-8-sig") as stream:
                root = build(json.load(stream))
            return save_model(root, args.output, args.overwrite)
        root = read_model(args.model)
        if args.action == "layout":
            layout(root, force=args.force)
            return save_model(root, args.model, overwrite=True)
        return describe(root)
    root = read_model(args.model)
    if args.command == "event":
        add_event(root, args.name, args.kind)
    elif args.command == "automaton":
        if args.action == "add":
            add_automaton(root, args.name, args.kind)
        else:
            set_alphabet(root, args.name, args.events)
    elif args.command == "state":
        set_state(root, args.automaton, args.name, args.initial, args.marked, args.action == "add")
    else:
        transition(root, args.automaton, args.source, args.event, args.target, args.action == "remove")
    return save_model(root, args.model, overwrite=True)
