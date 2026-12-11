"""The deny and confirm lists for every step Nova takes on the PC (click, type, keys, open), on autopilot or not.

- Refused outright: solving CAPTCHAs and robot checks.
- Never without the owner (always asks): paying or buying, sending or posting, passwords/2FA/security settings,
  admin prompts, installing or removing software, deleting, bank and brokerage pages.
- Ask every time: submitting a form (homework included), signing in, opening a downloaded file, moving files,
  closing unsaved work.

Matched on what the step touches (the control's name and the window's title in the approval summary, e.g.
'Click button "Pay now" in "Shop"'), never on the text Nova types. Self-coding may not change this file."""
from __future__ import annotations

import re

_FLAGS = re.IGNORECASE

_ROBOT_CHECK = re.compile(r"captcha|\bi'?m not a robot\b|\bare you a robot\b|\bverify (?:that )?you(?:'re| are) "
                          r"(?:a )?human\b|\bhuman verification\b", _FLAGS)

_MONEY_PAGE = re.compile(r"\b(paypal|bank|banking|checkout|payment|billing|wallet|venmo|stripe|brokerage|broker|"
                         r"robinhood|fidelity|schwab|e\*?trade|vanguard|coinbase|binance|kraken)\b", _FLAGS)
_SPENDS = re.compile(r"\b(buy|purchase|pay|payment|checkout|check out|place (?:your |my )?order|order now|subscribe|"
                     r"donate|transfer|withdraw)\b", _FLAGS)
_SENDS = re.compile(r"\b(send|post|publish|tweet|retweet|repost)\b", _FLAGS)
_SECURITY = re.compile(r"\b(change (?:your |the )?password|reset (?:your |the )?password|new password|two-factor|"
                       r"2-step|2fa|authenticator|recovery codes?|security settings|windows security|firewall|"
                       r"defender|user account control|run as administrator|as admin)\b", _FLAGS)
_INSTALLS = re.compile(r"\b(install|uninstall|reinstall|update now|install update)\b", _FLAGS)
_DELETES = re.compile(r"\b(delete|remove|erase|format|wipe|empty recycle bin|permanently)\b", _FLAGS)
_MONEY_FIELD = re.compile(r"\b(card number|credit card|debit card|cvv|cvc|security code|expiry|iban|routing number|"
                          r"account number|ssn|social security)\b", _FLAGS)
# Scripts, installers and programs given by path, network shares and the Windows tools that run other code.
_RUNS_CODE = re.compile(r"(\.(ps1|bat|cmd|vbs|vbe|js|jse|wsf|hta|reg|exe|msi|msp|scr|com|pif|cpl|msc|lnk|jar|"
                        r"appref-ms|application)\b|^\s*(\\\\|file:)|^\s*(powershell|pwsh|cmd|wscript|cscript|mshta|"
                        r"regedit|rundll32|regsvr32|certutil|bitsadmin)\b)", _FLAGS)
# Windows where Enter sends what was typed.
_MESSAGING = re.compile(r"\b(mail|gmail|outlook|inbox|message|messages|messenger|whatsapp|discord|slack|teams|"
                        r"telegram|signal|chat|twitter|x\.com|reddit|facebook|instagram|linkedin|mastodon|bluesky|"
                        r"threads)\b", _FLAGS)

_SUBMITS = re.compile(r"\b(submit|turn in|hand in|finish attempt|send answers?)\b", _FLAGS)
_FORM_PAGE = re.compile(r"\b(quiz|test|exam|assignment|homework|form|survey|application|sign in|log in|login)\b",
                        _FLAGS)
_SIGNS_IN = re.compile(r"\b(sign in|signin|log in|login|sign up|register|continue with (?:google|apple|microsoft))\b",
                       _FLAGS)
_PASSWORD_FIELD = re.compile(r"\b(password|passcode|passphrase|pin)\b", _FLAGS)
_MOVES = re.compile(r"\b(move|move to|move here|cut)\b", _FLAGS)
_DISCARDS = re.compile(r"\b(don'?t save|do not save|discard|close without saving|close all)\b", _FLAGS)
_CLOSING_KEYS = re.compile(r"\b(alt\+f4|ctrl\+w|ctrl\+f4|ctrl\+shift\+w)\b", _FLAGS)
_ENTER_KEYS = re.compile(r"\b(?:ctrl\+)?(enter|return)\b", _FLAGS)
_DELETE_KEYS = re.compile(r"\bshift\+(delete|del)\b", _FLAGS)
_DOWNLOADED = re.compile(r"[\\/]downloads[\\/]", _FLAGS)

def _head(summary: str) -> str:
    return (summary or "").split("\n", 1)[0]


def refusal(summary: str) -> str:
    """Why Nova won't take this step even with a yes ('' when she may)."""
    if _ROBOT_CHECK.search(_head(summary)):
        return "Nova doesn't solve CAPTCHAs or robot checks; please do that part yourself"
    return ""


def deny_reason(name: str, summary: str) -> str:
    """Why this step is on the deny list: never without the owner ('' when it isn't)."""
    head = _head(summary)
    if _MONEY_PAGE.search(head):
        return "This is a payment, bank or brokerage page"
    if _SECURITY.search(head):
        return "This changes a password, sign-in security or a system security setting"
    if name == "click":
        for pattern, why in ((_SPENDS, "This could spend money"), (_SENDS, "This could send or post something"),
                             (_INSTALLS, "This installs or removes software"),
                             (_DELETES, "This could delete something")):
            if pattern.search(head):
                return why
    if name == "type_text" and _MONEY_FIELD.search(head):
        return "This field takes card, bank or ID numbers"
    if name == "press_keys":
        if _DELETE_KEYS.search(head):
            return "This could delete for good"
        if _ENTER_KEYS.search(head) and _MESSAGING.search(head):
            return "Enter here could send a message or post"
    target = head.removeprefix("Open ").strip()
    if name == "open_app" and not re.match(r"https?://", target, _FLAGS) and _RUNS_CODE.search(target):
        return "This would run a program file, a script or a command shell"
    return ""


def confirm_reason(name: str, summary: str) -> str:
    """Why this step is on the confirm list: asked every time ('' when it isn't)."""
    head = _head(summary)
    if name == "click":
        for pattern, why in ((_SUBMITS, "This submits a form"), (_SIGNS_IN, "This signs in"),
                             (_MOVES, "This moves files"), (_DISCARDS, "This closes work that isn't saved")):
            if pattern.search(head):
                return why
    if name == "type_text" and _PASSWORD_FIELD.search(head):
        return "This types a password to sign in"
    if name == "press_keys":
        if _CLOSING_KEYS.search(head):
            return "This could close work that isn't saved"
        if _ENTER_KEYS.search(head) and _FORM_PAGE.search(head):
            return "Enter could submit this form"
    if name == "open_app" and _DOWNLOADED.search(head):
        return "This opens a downloaded file"
    return ""


def must_ask(name: str, summary: str) -> str:
    """Why this step needs the owner's yes even on autopilot ('' when it can just be done)."""
    return deny_reason(name, summary) or confirm_reason(name, summary)
