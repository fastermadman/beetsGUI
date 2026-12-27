"""
Edits single values in a YAML file and leaves every other byte alone.

Loading a config and dumping it again loses comments, quoting and layout, so
this splices new values into the original text instead, using the positions
PyYAML records for each node. apply() then re-reads the result and refuses it
unless it means exactly "the old file plus the requested edits". Anything it
can't edit that way raises PatchError: refusing is always better than writing
a file that is almost right.

Parsing uses confuse's loader, the one beets reads config.yaml with, so a
file beets accepts (e.g. an unquoted `%upper{...}`) is accepted here too.

Operations, where `path` is a tuple of mapping keys:
    ('set', path, value)        scalar, or any value for a missing key
    ('delete', path)            remove the key
    ('add_items', path, items)  append to a list
    ('remove_items', path, items)
"""
import yaml
from confuse.yaml_util import Loader

# `plugins: a b c` is a list to beets. Other string values are not.
SPACE_SEPARATED = {('plugins',)}


class PatchError(ValueError):
    """The file can't be edited safely. The message is shown to the user."""


def load(text: str) -> dict:
    """The file's content as a mapping ({} for a file of only comments)."""
    try:
        data = yaml.load(text, Loader=Loader)
    except yaml.YAMLError as e:
        raise PatchError(f'your config file is not valid YAML: {e}')
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise PatchError('your config file is not a list of settings')
    return _plain(data)


def apply(text: str, ops: list) -> str:
    """`text` with `ops` applied, verified. Raises PatchError."""
    if not ops:
        return text
    expected = load(text)
    for token in yaml.scan(text, Loader=Loader):
        if isinstance(token, (yaml.AliasToken, yaml.AnchorToken)):
            raise PatchError('your config file uses YAML anchors (& and *), '
                             'which beetsGUI cannot edit safely')
    for op in ops:
        _expect(expected, op)
        text = _splice(text, op)
    if _exact(load(text)) != _exact(expected):
        raise PatchError('beetsGUI could not make this change without '
                         'altering something else in your config file')
    return text


# ── What the result must mean ─────────────────────────────────────────────────

def _plain(v):
    """Ordinary dicts and lists, with nothing shared between two places."""
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


def _exact(v):
    """Comparable form that keeps key order and tells 1, 1.0 and True apart."""
    if isinstance(v, dict):
        return ('dict', [(_exact(k), _exact(x)) for k, x in v.items()])
    if isinstance(v, list):
        return ('list', [_exact(x) for x in v])
    return (type(v).__name__, repr(v))


def _items(value, path):
    if value is None:
        return []
    if isinstance(value, list):
        return list(value)
    if isinstance(value, str) and path in SPACE_SEPARATED:
        return value.split()
    raise PatchError(f'{".".join(path)} is not a list in your config file')


def _expect(data, op):
    kind, path = op[0], op[1]
    parents = [data]
    for key in path[:-1]:
        d = parents[-1]
        if d.get(key) is None:
            d[key] = {}
        if not isinstance(d[key], dict):
            raise PatchError(f'{key} in your config file is not a group of '
                             'settings')
        parents.append(d[key])
    d, key = parents[-1], path[-1]
    if kind == 'set':
        d[key] = _plain(op[2])
    elif kind == 'delete':
        # A group left empty stays a group: beets won't start on `key:`
        # with nothing under it where it expects settings.
        d.pop(key, None)
    else:
        items = _items(d.get(key), path)
        if kind == 'add_items':
            items += [i for i in op[2] if i not in items]
        else:
            items = [i for i in items if i not in op[2]]
        was_string = isinstance(d.get(key), str)
        d[key] = ' '.join(items) if was_string else items


# ── Editing the text ──────────────────────────────────────────────────────────

def _scalar(value) -> str:
    """`value` written on one line."""
    style = '"' if isinstance(value, str) and '\n' in value else None
    out = yaml.safe_dump([value], default_flow_style=True, allow_unicode=True,
                         default_style=style, width=float('inf')).strip()
    # default_style quotes non-strings with a tag, but only strings get it.
    return out[1:-1]


def _empty(node) -> bool:
    """`key:` with nothing after it. Its recorded position is the next token."""
    return (isinstance(node, yaml.ScalarNode) and node.style is None
            and node.value == '')


def _end(text, key, node) -> int:
    """Index just past the last character belonging to `node`."""
    if _empty(node):
        if key is None:
            raise PatchError('your config file has an empty list entry')
        return text.index(':', key.end_mark.index) + 1
    if isinstance(node, yaml.ScalarNode) or node.flow_style:
        start = node.start_mark.index
        return start + len(text[start:node.end_mark.index].rstrip())
    if isinstance(node, yaml.MappingNode):
        return _end(text, *node.value[-1])
    return _end(text, None, node.value[-1])


def _line_start(text, i):
    return text.rfind('\n', 0, i) + 1


def _line_end(text, i):
    j = text.find('\n', i)
    return len(text) if j < 0 else j + 1


def _insert_lines(text, pos, block):
    """Put whole lines at `pos`, which is a line boundary or the end."""
    nl = '\r\n' if '\r\n' in text else '\n'
    block = block.replace('\n', nl)
    if pos == len(text) and text and not text.endswith('\n'):
        block = nl + block
    return text[:pos] + block + text[pos:]


def _block(data, indent) -> str:
    out = yaml.safe_dump(data, default_flow_style=False, sort_keys=False,
                         allow_unicode=True, width=float('inf'))
    return ''.join(' ' * indent + line + '\n' for line in out.splitlines())


def _find(root, path):
    """(chain, found): the (mapping, key, value) triples along `path` as far
    as it exists, and whether it exists all the way."""
    chain, node = [], root
    for key in path:
        if not isinstance(node, yaml.MappingNode):
            return chain, False
        matches = [(k, v) for k, v in node.value if k.value == key]
        if len(matches) > 1:
            raise PatchError(f'your config file has "{key}" twice. Remove one '
                             'and try again')
        if not matches:
            return chain, False
        chain.append((node, *matches[0]))
        node = matches[0][1]
    return chain, True


def _splice(text, op):
    kind, path = op[0], op[1]
    root = yaml.compose(text, Loader=Loader)
    chain, found = _find(root, path) if root is not None else ([], False)

    if kind == 'delete':
        return _delete(text, chain) if found else text
    if kind == 'set':
        if found:
            return _replace(text, chain[-1][1], chain[-1][2], op[2])
        return _create(text, root, chain, path, op[2])

    if not found:
        if kind == 'remove_items':
            return text
        return _create(text, root, chain, path, list(op[2]))
    _, key, node = chain[-1]
    name = '.'.join(path)
    if isinstance(node, yaml.ScalarNode):
        if _empty(node) or node.tag == 'tag:yaml.org,2002:null':
            if kind == 'remove_items':
                return text
            return _fill(text, key, node, list(op[2]))
        items = _items(node.value, path)
        if kind == 'add_items':
            items += [i for i in op[2] if i not in items]
        else:
            items = [i for i in items if i not in op[2]]
        return _replace(text, key, node, ' '.join(items))
    if not isinstance(node, yaml.SequenceNode):
        raise PatchError(f'{name} is not a list in your config file')

    values = [n.value for n in node.value]
    if node.flow_style:
        if kind == 'add_items':
            values += [i for i in op[2] if i not in values]
        else:
            values = [v for v in values if v not in op[2]]
        start, end = node.start_mark.index, _end(text, key, node)
        if '#' in text[start:end]:
            raise PatchError(f'{name} has comments inside [ ], which beetsGUI '
                             'cannot edit safely')
        flow = '[' + ', '.join(_scalar(v) for v in values) + ']'
        return text[:start] + flow + text[end:]

    def lead(item):
        """The `  - ` in front of an item."""
        before = text[_line_start(text, item.start_mark.index):
                      item.start_mark.index]
        if before.strip() != '-':
            raise PatchError(f'{name} is written in a way beetsGUI cannot '
                             'edit safely')
        return before

    if kind == 'add_items':
        indent = lead(node.value[-1])
        lines = ''.join(f'{indent}{_scalar(i)}\n'
                        for i in op[2] if i not in values)
        return _insert_lines(
            text, _line_end(text, _end(text, None, node.value[-1])), lines)

    gone = [n for n in node.value if n.value in op[2]]
    for item in reversed(gone):
        lead(item)
        start = _line_start(text, item.start_mark.index)
        text = text[:start] + text[_line_end(text, _end(text, None, item)):]
    if gone and len(gone) == len(node.value):
        colon = text.index(':', key.end_mark.index) + 1
        text = text[:colon] + ' []' + text[colon:]
    return text


def _replace(text, key, node, value):
    if _empty(node):
        return _fill(text, key, node, value)
    if not isinstance(node, yaml.ScalarNode) or isinstance(value, (dict, list)):
        raise PatchError(f'{key.value} is written in a way beetsGUI cannot '
                         'edit safely')
    start, end = node.start_mark.index, _end(text, key, node)
    return text[:start] + _scalar(value) + text[end:]


def _fill(text, key, node, value):
    """Give a value to `key:` or `key: ~`."""
    colon = text.index(':', key.end_mark.index) + 1
    if not _empty(node):
        text = (text[:node.start_mark.index].rstrip(' ')
                + text[node.end_mark.index:])
    if isinstance(value, (dict, list)) and value:
        return _insert_lines(text, _line_end(text, colon),
                             _block(value, key.start_mark.column + 2))
    written = _scalar(value) if not isinstance(value, (dict, list)) else (
        '[]' if isinstance(value, list) else '{}')
    return text[:colon] + ' ' + written + text[colon:]


def _create(text, root, chain, path, value):
    """Add a key that isn't there, with any missing parents."""
    rest = path[len(chain):]
    for key in reversed(rest[1:]):
        value = {key: value}
    new = {rest[0]: value}
    if chain:
        _, key, node = chain[-1]
        if _empty(node) or (isinstance(node, yaml.ScalarNode)
                            and node.tag == 'tag:yaml.org,2002:null'):
            return _fill(text, key, node, new)
    else:
        key, node = None, root
    if node is None:
        return _insert_lines(text, len(text), _block(new, 0))
    if not isinstance(node, yaml.MappingNode):
        raise PatchError(f'{".".join(path)} cannot be added to your config '
                         'file')
    if node.flow_style:
        close = _end(text, key, node) - 1
        inner = yaml.safe_dump(new, default_flow_style=True, sort_keys=False,
                               allow_unicode=True, width=float('inf'))
        inner = inner.strip()[1:-1]
        if node.value:
            inner = ', ' + inner
        return text[:close] + inner + text[close:]
    return _insert_lines(text, _line_end(text, _end(text, key, node)),
                         _block(new, node.value[0][0].start_mark.column))


def _delete(text, chain):
    """Remove the last key of `chain`, leaving `{}` if its group is emptied."""
    parent, key, node = chain[-1]
    refuse = PatchError(f'{key.value} is written in a way beetsGUI cannot '
                        'remove safely')
    start = _line_start(text, key.start_mark.index)
    last = len(parent.value) == 1 and len(chain) > 1
    if parent.flow_style:
        first, end = parent.start_mark.index, parent.end_mark.index
        if not last or '#' in text[first:end]:
            raise refuse
        return text[:first] + '{}' + text[end:]
    if text[start:key.start_mark.index].strip():
        raise refuse
    text = text[:start] + text[_line_end(text, _end(text, key, node)):]
    if last:
        colon = text.index(':', chain[-2][1].end_mark.index) + 1
        text = text[:colon] + ' {}' + text[colon:]
    return text
