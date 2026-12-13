"""A room named only in symbols or emoji is still a name: it must be findable like any other."""

from pro_katalk.core.room_name_matching import does_room_name_contain, is_same_room_name, reduce_to_comparison_key


def test_a_symbol_only_name_has_a_non_empty_comparison_key():
    # Before the fix, reduce_to_letters("🎉🎉") == "" made every match on this name fall through to byte-exact only
    assert reduce_to_comparison_key("🎉🎉") == "🎉🎉"


def test_a_substring_query_finds_a_symbol_only_room_name():
    assert does_room_name_contain("🎉🎉✨✨", "🎉🎉")


def test_two_pure_symbol_names_with_no_letters_are_not_treated_as_the_same_room_by_accident():
    assert not is_same_room_name("🎉🎉", "✨✨")


def test_letters_still_match_the_old_way_styled_and_plain():
    assert is_same_room_name("ᴅᴇᴍᴏ ʀᴏᴏᴍ", "demo room")
    assert does_room_name_contain("demo room!", "demoroom")


def test_two_empty_or_blank_names_never_count_as_a_match():
    assert not is_same_room_name("", "")
    assert not does_room_name_contain("anything", "")


def test_an_emoji_typed_with_or_without_its_style_selector_is_the_same_room():
    assert is_same_room_name("\U0001f44d", "\U0001f44d\ufe0f")
