from app.whitebox.prompts import build_system, force_final_message


def test_build_system_zh_requests_chinese_output():
    system = build_system("zh")
    assert "简体中文" in system


def test_force_final_message_localized():
    assert "JSON" in force_final_message("en")
    assert "JSON" in force_final_message("zh")
