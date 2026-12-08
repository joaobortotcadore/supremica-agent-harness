"""Edit FSM components of a Waters module (events, automata, states, transitions)."""
import xml.etree.ElementTree as ET

from .xmlio import find_named, name, tag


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
