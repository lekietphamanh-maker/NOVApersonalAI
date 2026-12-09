"""Plain words for Nova's replies, on screen and spoken: no emoji, emoticons or *actions*."""
from __future__ import annotations

import re

# Pictographs, symbols and dingbats, skin tones, flags, and the joiners that build emoji sequences.
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF\U0000FE0E\U0000FE0F"
                    "\U0000200D\U000020E3]")
# :) ;-) :D =P <3 ^_^ xD, but not times (2:30), ratios (2:3) or links (https://).
_EMOTICON = re.compile(r"(?<![\w:/])(?:[:;=][-'^o]?[)(\]\[DPpOo3|/\\*]+|<3|\^_\^|[xX]D)(?![\w/])")
_ACTION = re.compile(r"\*(?:smiles?|grins?|laughs?|winks?|giggles?|chuckles?|sighs?|nods?|waves?|shrugs?|blushes|"
                     r"beams?|hugs?|claps?)(?: [a-z]+){0,3}\*", re.IGNORECASE)


def without_emoji(text: str) -> str:
    text = _ACTION.sub("", text)
    text = _EMOTICON.sub("", text)
    text = _EMOJI.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", text)


# AI filler the owner hates: openers, sign-offs and service phrases that carry no meaning. Nova and the Roommasters are
# told never to say them (ANTI_SLOP_RULE); a sentence that is nothing but one of them is dropped if one slips through.
BANNED_PHRASES = ("Great question", "Good question", "I'd be happy to", "I'd be glad to", "Certainly", "Absolutely",
                  "Of course", "I hope this helps", "Let me know if", "Feel free to", "As an AI",
                  "I'm here to help", "Is there anything else")
# Words that mark text as machine-written when used figuratively. List from blader/humanizer (MIT, Siqi Chen; see
# licenses/humanizer-MIT.txt); technical uses ("a robust test", "a key file") are fine, so this only steers the prompt.
AI_VOCABULARY = ("delve", "tapestry", "testament", "pivotal", "meticulous", "showcase", "underscore", "garner",
                 "interplay", "intricate", "vibrant", "bolstered", "enduring", "landscape", "deep dive")
HUMANIZER_RULE = ("Write like a person: don't use the words " + ", ".join(f"\"{w}\"" for w in AI_VOCABULARY) + "; "
                  "no rule-of-three lists, no \"not just X, but Y\", and no more than one dash per reply.")
ANTI_SLOP_RULE = ("Never use filler: no \"" + "\", no \"".join(BANNED_PHRASES[:9]) + "…\", no \"Feel free to…\", "
                  "no \"Is there anything else…\". No restating the question, no summary of what you just said. "
                  "Start with the answer; stop when it is said. " + HUMANIZER_RULE)
_SLOP_SENTENCE = re.compile(
    r"(?:great|good|excellent) question|certainly|absolutely|of course|sure thing|"
    r"i(?:'d| would) be (?:happy|glad) to(?: help)?(?: (?:you )?with (?:that|this))?|i hope (?:this|that) helps|"
    r"(?:please )?(?:let me know|feel free to (?:ask|reach out))(?: if| whenever| anytime)?[^.!?]*|"
    r"is there anything else[^.!?]*|i'm here to help[^.!?]*", re.IGNORECASE)
_SLOP_LEAD = re.compile(r"^(?:certainly|absolutely|of course|sure thing|great question|good question)[,!]\s+(?=\S)",
                        re.IGNORECASE)
_SENTENCES = re.compile(r"(?<=[.!?])\s+")


def without_slop(text: str, keep_if_empty: bool = True) -> str:
    """Drops sentences that are only filler ("Great question!", "Let me know if you need anything else.") and a
    filler word leading a real sentence ("Certainly, the train leaves at 6" -> "The train leaves at 6"). A reply that
    is nothing but filler stays as it is on screen (keep_if_empty) but is not spoken."""
    kept = []
    for sentence in _SENTENCES.split(text.strip()):
        if _SLOP_SENTENCE.fullmatch(sentence.strip().rstrip(".!?").strip()):
            continue
        trimmed = _SLOP_LEAD.sub("", sentence)
        kept.append(trimmed[:1].upper() + trimmed[1:] if trimmed is not sentence else sentence)
    return " ".join(kept) if kept or not keep_if_empty else text


def plain_reply(text: str) -> str:
    """A finished reply as the owner sees and hears it: no emoji and no filler."""
    return without_slop(without_emoji(text))
