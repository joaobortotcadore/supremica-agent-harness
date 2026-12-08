"""Basic graphical layout so the Waters editor can open generated models."""
import math
import xml.etree.ElementTree as ET

from .xmlio import tag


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
