"""posts: Talk board posts and polls that appeared in chats."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.listing_arguments import add_listing_arguments
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.board_reading import list_posts
from pro_katalk.services.data_freshness import with_freshness


def _add_arguments(parser) -> None:
    add_listing_arguments(parser)
    parser.add_argument("--query", help="text the title, body or poll items contain")

def _run(arguments) -> CommandResult:
    posts = list_posts(arguments.chat, arguments.limit, arguments.since, arguments.until, arguments.query)
    return with_freshness(CommandResult(
        is_ok=True,
        code="posts_listed",
        summary=f"{len(posts)} post(s), newest first",
        data={"posts": posts},
        hints=[
            "Only posts that were shared into a chat are on this computer",
            "Comments and vote counts stay on Kakao servers: say so, do not guess",
        ],
    ))


COMMAND = CommandSpec(
    name="posts",
    summary="List Talk board posts and polls",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="board",
)
