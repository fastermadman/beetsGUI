"""
What Segue knows about a track (#152): one answer per track, fact and tier in
segue.db, and the winner copied into beets as `sg_<axis>` so filters find it.
Design: docs/design/track-facts-data-model.md.

So far one fact, energy, and one writer, you. The copy to beets waits while a
job runs; your answer is in segue.db at once.
"""
import threading

from beets import library
from beets.dbcore import types

import identity
import jobs
import seguedb
from importsession import get_library
from seguedb import Change, SegueError, transaction

AXIS, FIELD = 'energy', 'sg_energy'
TIERS = ('guess', 'model', 'analysis', 'history', 'you')   # weakest first

MESSAGES = {
    'facts.energy_set': 'Energy {value} on {count} track(s)',
    'facts.energy_cleared': 'Energy cleared on {count} track(s)',
    'error.bad_energy': 'Energy is a whole number from 1 to 5.',
    'error.track_not_ready': "This can't be marked yet, because its file "
                             "can't be read. Is the drive connected?",
}

# This process only; config.yaml is never touched.
library.Item._types[FIELD] = types.INTEGER


def _read(con, uid, field):
    axis, tier = field.split('/')
    row = con.execute('SELECT value, producer FROM facts WHERE track_uid = ?'
                      ' AND axis = ? AND tier = ?', (uid, axis, tier)).fetchone()
    return row and [row['value'], row['producer']]


def _write(con, uid, field, answer):
    axis, tier = field.split('/')
    if answer is None:
        con.execute('DELETE FROM facts WHERE track_uid = ? AND axis = ?'
                    ' AND tier = ?', (uid, axis, tier))
    else:
        con.execute('INSERT OR REPLACE INTO facts (track_uid, axis, tier, value,'
                    ' producer, updated_at) VALUES (?, ?, ?, ?, ?, ?)',
                    (uid, axis, tier, *answer, seguedb.now_ms()))


seguedb.register_target('fact', _read, _write)


def winner(con, uid):
    """(value, tier) for a track and every track linked into it, or None."""
    uids = identity.members(con, uid)
    rows = con.execute(
        f'SELECT value, tier, updated_at FROM facts WHERE axis = ? AND track_uid'
        f' IN ({",".join("?" * len(uids))})', (AXIS, *uids)).fetchall()
    if not rows:
        return None
    best = max(rows, key=lambda r: (TIERS.index(r['tier']), r['updated_at']))
    return best['value'], best['tier']


CLAIMS = 'SELECT entity_id, value FROM item_attributes WHERE key = ?'


def energies(claims):
    """{item id: (value, tier)} for every item that has an energy.

    `claims` is {item id: sg_uid} as beets has it. An item counts only where
    segue.db agrees: beets reuses ids, and a re-import can copy `sg_uid` to
    another song."""
    with seguedb.session() as con:
        if not con.execute('SELECT 1 FROM facts LIMIT 1').fetchone():
            return {}
        found = {r['item_id']: winner(con, r['track_uid']) for r in con.execute(
                     'SELECT item_id, track_uid FROM track_files'
                     ' WHERE item_id IS NOT NULL')
                 if claims.get(r['item_id']) == r['track_uid']}
    return {i: v for i, v in found.items() if v}


def _claims(lib):
    with lib.transaction() as tx:
        return dict(tuple(r) for r in tx.query(CLAIMS, (identity.UID_FIELD,)))


def set_energy(item_ids, value):
    """Your answer on these items; None takes it away. Returns
    {'change': id of the change set or None, 'skipped': items not marked}."""
    if value is not None and (type(value) is not int or not 1 <= value <= 5):
        raise SegueError('error.bad_energy')
    lib = get_library()
    uids = {i: identity.track_for_item(lib, i) for i in item_ids}
    ready = [uid for uid in uids.values() if uid]
    if not ready:
        raise SegueError('error.track_not_ready')
    field = f'{AXIS}/you'
    with seguedb.session() as con, transaction(con):
        changes = []
        for uid in dict.fromkeys(ready):
            # Clearing takes your answer off every linked track, or an older
            # one would come back.
            for one in ([uid] if value is not None else identity.members(con, uid)):
                before = _read(con, one, field)
                after = None if value is None else [value, 'key']
                if before != after:
                    _write(con, one, field, after)
                    changes.append(Change(one, 'fact', field, before, after))
        change = seguedb.record(
            con, 'facts.energy_cleared' if value is None else 'facts.energy_set',
            {'value': value, 'count': len(changes)}, changes)
    project(item_ids)
    return {'change': change, 'skipped': len(uids) - len(ready)}


def undo(change_id):
    """Take a change back. Returns the item ids it touched."""
    with seguedb.session() as con:
        seguedb.undo(con, change_id)
        ids = [i for r in con.execute(
                   'SELECT track_uid FROM change_rows WHERE set_id = ?',
                   (change_id,)).fetchall()
               for i in identity.items_for_track(con, identity.root(con, r[0]))]
    project(ids)
    return ids


# ── The copy in beets ────────────────────────────────────────────────────

_waiting = set()
_lock = threading.Lock()


def project(item_ids):
    """Copy the winning answer to these items now, or when the job is over."""
    with _lock:
        _waiting.update(item_ids)
    jobs.when_idle(flush)
    flush()


def project_all():
    """After a reconcile: every item that has an answer or a copy of one."""
    lib = get_library()
    with lib.transaction() as tx:
        copied = [r[0] for r in tx.query(
            'SELECT entity_id FROM item_attributes WHERE key = ?', (FIELD,))]
    project([*copied, *energies(_claims(lib))])


def flush():
    if jobs.current():      # a job changes items; it calls this when it ends
        return
    with _lock:
        if not _waiting:
            return
        lib = get_library()
        found = energies(_claims(lib))
        with lib.transaction():
            for item_id in list(_waiting):
                item = lib.get_item(item_id)
                if item is not None:
                    value = found.get(item_id, (None,))[0]
                    if value is None and FIELD in item:
                        del item[FIELD]
                        item.store()
                    elif value is not None and item.get(FIELD) != value:
                        item[FIELD] = value
                        item.store()
                _waiting.discard(item_id)
