"""The message box after something went wrong: only text this command put there is erased."""


def clear_own_text(read_box, write_box, own_text: str | None) -> bool:
    """True when the box is empty afterwards. Anything other than exactly own_text is the user's and stays"""
    value = read_box()
    if not value:
        return True
    if own_text is None or value.replace("\r\n", "\n").replace("\r", "\n") != own_text.replace("\r\n", "\n"):
        return False
    write_box("")
    return not read_box()


def say_draft_left(error) -> None:
    if error.data.get("is_draft_left"):
        return
    error.data["is_draft_left"] = True
    error.next_steps.append("Text is left in the message box of that chat: tell the user not to send it by accident")
