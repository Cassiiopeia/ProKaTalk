"""Caps written in code: no setting, token or argument raises them. A model that ignores the skill meets them too."""

from pro_katalk.services.setting_values import read_setting

# How long a grant may last: shorter once other people can make the assistant speak
LONGEST_GRANT_SECONDS = 7 * 24 * 3600
LONGEST_WIDENED_GRANT_SECONDS = 24 * 3600
UNASKED_ANSWERS_PER_ROOM_PER_HOUR = 30
UNASKED_ANSWERS_PER_ROOM_PER_DAY = 100
# The user's own account too: another assistant signed in as them would otherwise never stop
OWN_CALLS_PER_TEN_MINUTES = 15
# A call this soon after an answer, this many times in a row, looks like two programs talking
QUICK_CALL_SECONDS = 30
MOST_QUICK_EXCHANGES = 5
# Typing the next question at once is ordinary for the user
MOST_QUICK_EXCHANGES_OWN = 10
# Longer than this is shown to the user first: an answer is not a way to copy data out
UNASKED_TEXT_LIMIT_FOR_USER = 2000
UNASKED_TEXT_LIMIT_FOR_OTHERS = 700
WORKING_NOTES_PER_MESSAGE = 1
MOST_CALL_WORDS = 5
MOST_CALL_FORMS = 12
# The most each setting counts, whatever the file says
SETTING_CAPS = {
    "assistant.answers_per_call": 10,
    "assistant.calls_per_person": 20,
    "assistant.follow_up_minutes": 15,
    "assistant.answer_within_minutes": 60,
}


def read_capped(key: str) -> int:
    return min(read_setting(key), SETTING_CAPS[key])
