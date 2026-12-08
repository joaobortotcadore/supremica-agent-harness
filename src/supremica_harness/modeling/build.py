"""Build a complete module from a JSON definition."""
from .editing import add_automaton, add_event, new_model, set_alphabet, set_state, transition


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
