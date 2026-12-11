"""One rule for "the same room name": spaces, punctuation and emoji do not count."""


def reduce_to_letters(name: str) -> str:
    return "".join(character for character in name.lower() if character.isalnum())
