"""CLI command handlers for model editing."""
import json
from pathlib import Path

from .build import build
from .describe import describe
from .editing import (add_automaton, add_event, new_model, set_alphabet, set_state,
                      transition)
from .layout import layout
from .storage import save_model
from .xmlio import read_model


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
