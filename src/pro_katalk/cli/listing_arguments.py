"""Options the listing commands share: one chat or all, how many, and a time range."""

DEFAULT_LISTING_LIMIT = 30


def add_listing_arguments(parser, has_time_range: bool = True) -> None:
    chat_help = "chat id, alias or name part (every chat when left out). Windows: exact room title, where supported"
    parser.add_argument("chat", nargs="?", help=chat_help)
    parser.add_argument("--limit", type=int, default=DEFAULT_LISTING_LIMIT, help="newest N; 0 for all")
    if has_time_range:
        parser.add_argument("--since", help="local time, e.g. 2026-12-01 or 2026-12-01T09:30")
        parser.add_argument("--until", help="local time, exclusive")
