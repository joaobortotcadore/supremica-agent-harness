"""Read-only summary of a Waters module."""
from .editing import graph
from .xmlio import tag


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
