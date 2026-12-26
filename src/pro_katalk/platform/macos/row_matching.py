"""Shared by sharing, reacting, replying, editing and deleting: can the screen rows also be read one step off?"""


def do_rows_match(rows: list, lines: list, is_same) -> bool:
    """Bottom up, as far as both reach"""
    return all(is_same(row, line) for row, line in zip(reversed(rows), reversed(lines), strict=False))


def has_shifted_reading(rows: list, lines: list, compared_count: int, is_same, lag_limit: int) -> bool:
    """The screen behind the database, then the screen ahead of it: among equal rows either one shifts the target.
    rows: screen, lines: database, both oldest first"""
    for offset in range(1, lag_limit + 1):
        older_lines = lines[: max(len(lines) - offset, 0)]
        if len(older_lines) >= compared_count and do_rows_match(rows, older_lines[-compared_count:], is_same):
            return True
        earlier_rows = rows[: max(len(rows) - offset, 0)]
        if len(earlier_rows) >= compared_count and do_rows_match(
                earlier_rows[-compared_count:], lines[-compared_count:], is_same):
            return True
    return False
