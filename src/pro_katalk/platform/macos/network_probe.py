"""Whether an app holds a network connection. KakaoTalk's connections are read with nettop:
lsof does not list them, and netstat leaves them out when another program starts it."""

import subprocess

# One sample of every TCP connection, numbers only (no name lookups)
COMMAND = ("nettop", "-L", "1", "-n", "-x", "-m", "tcp")
COMMAND_TIMEOUT_SECONDS = 10.0
ESTABLISHED = "Established"


def has_established_connection(process_id: int) -> bool | None:
    """True or False, None when the connection table cannot be read"""
    try:
        table = subprocess.run(
            COMMAND, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL,
            timeout=COMMAND_TIMEOUT_SECONDS,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return read_connection_table(table, process_id)


def read_connection_table(table: str, process_id: int) -> bool | None:
    """A row per process ("name.pid") followed by its connections; a process without any has no row"""
    owner, connected_owners, is_table_read = None, set(), False
    for line in table.splitlines()[1:]:
        columns = line.split(",")
        if len(columns) < 4:
            continue
        if columns[1].startswith(("tcp4 ", "tcp6 ")):
            is_table_read = True
            if columns[3] == ESTABLISHED:
                connected_owners.add(owner)
        else:
            owner = columns[1].rpartition(".")[2]
    # Offline, the listening entries of other programs still show: no entry at all means nothing was read
    if not is_table_read:
        return None
    return str(process_id) in connected_owners
