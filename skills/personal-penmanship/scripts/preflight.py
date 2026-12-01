#!/usr/bin/env python3
"""Check text or layout JSON against the fitted penmanship model."""
import argparse
import json
import sys
from pathlib import Path

from renderer import DEFAULT_MODEL, Hand, rendered_strings


def glyph_characters(nodes):
    for node in nodes:
        if node[0] == 'g':
            yield node[1]
        else:
            for child in node[1:]:
                yield from glyph_characters(child)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, default=DEFAULT_MODEL)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--text-file', type=Path)
    source.add_argument('--document', type=Path)
    parser.add_argument('--title', default='Personal notes')
    parser.add_argument('--seed', type=int, default=414)
    args = parser.parse_args()

    hand = Hand(args.model, args.seed)
    parse_errors = []
    if args.text_file:
        entries = [args.title]
        entries.extend(line for line in args.text_file.read_text().splitlines() if line.strip())
    else:
        try:
            entries = list(rendered_strings(json.loads(args.document.read_text())))
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            entries = []
            parse_errors.append({'text': '<layout document>', 'error': str(exc)})

    missing = set()
    used = set()
    for entry in entries:
        try:
            nodes = hand.parse(entry)
        except (AssertionError, IndexError, ValueError) as exc:
            parse_errors.append({'text': entry, 'error': str(exc)})
            continue
        entry_missing = set()
        for char in glyph_characters(nodes):
            if char in hand.glyphs:
                used.add(char)
            elif not char.isspace():
                entry_missing.add(char)
        missing.update(entry_missing)
        if not entry_missing:
            try:
                hand.width(nodes, 16)
            except (AssertionError, IndexError, ValueError) as exc:
                parse_errors.append({'text': entry, 'error': str(exc)})

    derived = sorted(char for char in used if all(g['synthetic'] for g in hand.glyphs[char]))
    result = {
        'model': str(args.model),
        'seed': args.seed,
        'text_items': len(entries),
        'used_characters': ''.join(sorted(used)),
        'approximation_only_characters': ''.join(derived),
        'missing_characters': ''.join(sorted(missing)),
        'square_brackets_rendered_as_parentheses': {
            'opening': sum(entry.count('[') for entry in entries),
            'closing': sum(entry.count(']') for entry in entries),
        },
        'parse_errors': parse_errors,
        'passed': not missing and not parse_errors,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
