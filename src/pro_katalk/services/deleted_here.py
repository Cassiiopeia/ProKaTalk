"""Messages the user deleted on this computer keep their text in the database: hidden once, where it is opened,
so no command has to remember to leave it out."""

from pro_katalk.core.chat_models import DELETED_HERE_STATUS, DELETED_TYPE_FLAG

# Columns that carry what was written or sent
CONTENT_COLUMNS = ("message", "attachment", "supplement", "localFilePath")


def hide_deleted_here(connection) -> None:
    """A temporary view over the message table, which every unqualified query then reads: a message deleted here
    reads like one deleted for everyone, with no content. status stays, so the two can still be told apart.
    A database without that column has no such messages"""
    columns = [row[1] for row in connection.execute("PRAGMA main.table_info(NTChatMessage)")]
    if "status" not in columns:
        return
    is_deleted_here = f"status = {DELETED_HERE_STATUS}"

    def select(column: str) -> str:
        # Quoted: a column an app update adds may be named like an SQL word
        quoted = '"' + column.replace('"', '""') + '"'
        if column == "type":
            return f"CASE WHEN {is_deleted_here} THEN {quoted} | {DELETED_TYPE_FLAG} ELSE {quoted} END AS {quoted}"
        if column in CONTENT_COLUMNS:
            return f"CASE WHEN {is_deleted_here} THEN NULL ELSE {quoted} END AS {quoted}"
        return quoted

    connection.execute(
        f"CREATE TEMP VIEW IF NOT EXISTS NTChatMessage AS SELECT {', '.join(map(select, columns))} "
        "FROM main.NTChatMessage")
