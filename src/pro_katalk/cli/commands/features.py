"""features: list what ProKaTalk can do and how far each OS has got."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.feature_listing import list_features

COMMAND = CommandSpec(
    name="features",
    summary="List every feature and how far each OS has got",
    run=lambda arguments: list_features(),
)
