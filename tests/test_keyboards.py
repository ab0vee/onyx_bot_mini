from bot.keyboards import INSTAGRAM_URL, main_menu_button, works_link


def test_main_menu_button_returns_to_menu():
    assert main_menu_button().callback_data == "menu"


def test_works_link_opens_instagram_profile():
    assert works_link().url == INSTAGRAM_URL
