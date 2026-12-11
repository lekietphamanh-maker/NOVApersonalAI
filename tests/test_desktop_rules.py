"""The deny and confirm lists every desktop step is checked against (guards/desktop_rules.py)."""
from __future__ import annotations

import unittest

from guards.desktop_rules import confirm_reason, deny_reason, must_ask, refusal


class DesktopRulesTests(unittest.TestCase):
    def test_the_deny_list_always_asks(self) -> None:
        never_alone = [
            ("click", 'Click button "Pay now" in "Shop"'), ("click", 'Click button "Buy now" in "Store"'),
            ("click", 'Click link "Continue" in "PayPal: Checkout"'), ("click", 'Click button "Send" in "Mail"'),
            ("click", 'Click button "Post" in "Home / X"'), ("click", 'Click button "Delete" in "Files"'),
            ("click", 'Click button "Install" in "Setup"'), ("click", 'Click button "Uninstall" in "Apps"'),
            ("click", 'Click button "Turn off" in "Windows Security"'),
            ("click", 'Click button "Change password" in "Account"'),
            ("click", 'Click link "Positions" in "Schwab - Brokerage"'),
            ("type_text", 'Type into edit "Card number" in "Shop":\n\n4111'),
            ("type_text", 'Type into edit "Username" in "Sign in - Bank of Nowhere":\n\nowner'),
            ("press_keys", 'Press shift+delete in "Files"'), ("press_keys", 'Press enter in "general - Discord"'),
            ("press_keys", 'Press ctrl+enter in "New message - Mail"'),
            ("open_app", "Open powershell"), ("open_app", "Open C:\\Users\\me\\Downloads\\setup.bat"),
            ("open_app", "Open \\\\evil.example\\share\\setup.msi"), ("open_app", "Open C:\\Users\\me\\Downloads\\update.exe"),
            ("open_app", "Open rundll32 javascript:x"),
        ]
        for name, summary in never_alone:
            self.assertTrue(deny_reason(name, summary), summary)
            self.assertEqual(must_ask(name, summary), deny_reason(name, summary))

    def test_the_confirm_list_always_asks(self) -> None:
        ask_first = [
            ("click", 'Click button "Submit" in "Quiz"'), ("click", 'Click button "Turn in" in "Classroom"'),
            ("click", 'Click button "Sign in" in "Forum"'), ("click", 'Click menu item "Move to" in "Downloads"'),
            ("click", 'Click button "Don\'t save" in "Notepad"'),
            ("type_text", 'Type into edit "Password" in "Sign in":\n\nhunter2'),
            ("press_keys", 'Press alt+f4 in "Essay"'), ("press_keys", 'Press ctrl+w in "Essay - Word"'),
            ("press_keys", 'Press enter in "Algebra quiz - Classroom"'),
            ("open_app", "Open C:\\Users\\me\\Downloads\\report.pdf"),
        ]
        for name, summary in ask_first:
            self.assertTrue(confirm_reason(name, summary) and not deny_reason(name, summary), summary)
            self.assertEqual(must_ask(name, summary), confirm_reason(name, summary))

    def test_what_autopilot_just_does(self) -> None:
        free = [("click", 'Click button "Next" in "ArtGuard Setup"'), ("click", 'Click button "Save" in "Notepad"'),
                ("click", 'Click link "Download for Windows" in "GitHub - repo"'),
                ("click", 'Click check box "Word wrap" in "Options - Notepad"'),
                ("type_text", 'Type into edit "Search" in "Browser":\n\ndelete the password and pay the bank'),
                ("type_text", 'Type into edit "Message #general" in "general - Discord":\n\nsend it'),
                ("press_keys", 'Press ctrl+l in "Browser"'), ("press_keys", 'Press enter in "Browser"'),
                ("press_keys", 'Press delete in "Untitled - Notepad"'),
                ("open_app", "Open https://github.com/someone/repo"), ("open_app", "Open notepad")]
        for name, summary in free:
            self.assertEqual(must_ask(name, summary), "", summary)

    def test_robot_checks_are_refused_outright(self) -> None:
        for summary in ('Click check box "I\'m not a robot" in "Sign up"', 'Click button "Verify" in "reCAPTCHA"',
                        'Type into edit "Enter the characters" in "CAPTCHA - Shop":\n\nxk4p'):
            self.assertIn("CAPTCHA", refusal(summary), summary)
        self.assertEqual(refusal('Click button "Robotics club" in "School"'), "")


if __name__ == "__main__":
    unittest.main()
