"""Batch-local names for a new item, a single action or a decomposition. Validate inside the write transaction."""

from personalized import MAX_DECOMPOSE_ACTIONS


class AliasError(ValueError):
    """An ambiguous batch must not be previewed or applied."""


def check_aliases(connection, commands):
    """Reserve every name, including derived slots, before interpreting any reference."""
    keys = set()
    for command in commands:
        if 'as' not in command:
            continue
        alias = command['as']
        if not isinstance(alias, str) or not alias.strip():
            raise AliasError('invalid alias')
        names = [alias]
        if command['type'] == 'decompose':
            actions = command['payload'].get('actions')
            if not isinstance(actions, list) or not 1 <= len(actions) <= MAX_DECOMPOSE_ACTIONS:
                raise AliasError('invalid action list for alias')
            names.extend(action_slot(alias, i) for i in range(len(actions)))
        elif command['type'] not in ('createItem','createSingleAction'):
            raise AliasError('unsupported alias binding')
        for name in names:
            if name in keys:
                raise AliasError('duplicate alias or action slot')
            keys.add(name)

    if keys:
        # At most 32 * (1 + 16) bound parameters per statement, even on older SQLite.
        placeholders = ','.join('?' for _ in keys)
        for table in ('items', 'actions'):
            if connection.execute(
                f'SELECT 1 FROM {table} WHERE id IN ({placeholders}) LIMIT 1', tuple(keys)
            ).fetchone():
                raise AliasError('alias shadows an existing identifier')


def action_slot(alias, index):
    return f'{alias}:{index}'


def bind_result(aliases, command, result):
    if 'as' not in command:
        return
    alias = command['as']
    if command['type'] == 'createItem':
        aliases[alias] = result['itemId']
    elif command['type'] == 'createSingleAction':
        aliases[alias] = result['actionId']
    else:  # check_aliases restricts the other producer to decompose.
        aliases[alias] = None
        for index, action_id in enumerate(result['actionIds']):
            aliases[action_slot(alias, index)] = action_id
