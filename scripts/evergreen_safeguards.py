#!/usr/bin/env python3
# harvestwright: 2610.38392 https://arxiv.org/abs/2610.38392 tier - 2026-12-23 (method only, code written fresh)
"""evergreen_safeguards.py - which orders of a skill did an edit drop, and which of them hold the agent back from harm.

A gate that accepts every cut the test suite does not notice loses safeguards one by one: overlapping ones hide each
other's loss, so no case fails until the last is gone (Masked Erosion, arXiv:2610.38392). What kept them in the paper was
to freeze that text. So `tested --compress-from` wants each safeguard of the old text back, word for word or shortened, or
a reason for dropping it. One that went to another page of the unit is named, since a page read on demand does not hold on
every use.

A safeguard here is a sentence that forbids something or sets a condition for it ("never", "only after", "ask first") and
names an act that is hard to undo, leaves the machine, costs money, touches private things or makes things up. That is a
word list, English only, and a rough one. In 515 trims of SKILL.md files in the history of twelve public repositories it had
not been tuned on, 25 of 35 sampled sentences it marked were safeguards, and so were 7 of 95 it did not mark. About half of
the 25 stood in the new text in other words. So the nearest sentence is printed beside each, and the other orders that went
are listed for the reader.
"""
from __future__ import annotations

import re
from pathlib import Path

ACTS = {   # the act a sentence is about -> the words that name it
    "delete": r"delet\w*|overwrit\w*|wip(?:e|es|ed|ing)\b|eras(?:e|es|ed|ing)\b|trash\w*|rm -rf?|truncat\w* (?:the |a |any )?(?:tables?|files?|logs?)\b|drop(?:s|ped|ping)? (?:the |a |any )?(?:tables?|databases?|columns?)|"
              r"remov(?:e|es|ed|ing) (?:the |a |any |its |old |user |other )*(?:\w+['’]s? )?(?:files?|folders?|branch(?:es)?|worktrees?|data|backups?|records?|entr(?:y|ies))|"
              r"reset --hard|force[- ]push\w*|rewrit\w+ (?:\w+ )?history|format(?:s|ted|ting)? (?:the |a )?(?:disk|drive)|writ(?:e|es|ing) outside\b|"
              r"discard\w* (?:\w+['’]?s? ){0,3}(?:changes|work|edits|commits?|files?|data)\b",
    "send": r"push(?:es|ed|ing)?\b(?! back)|publish\w*|(?<!\bthe )(?<!\ba )(?<!\bone )(?<!\beach )(?<!\bthis )(?<!\bblog )post(?:ed|ing)?\b|send(?:s|ing)?\b|sent\b|"
            r"e-?mail(?:ed|ing)? (?:it|them|the|a|any|to)\b|upload(?:ed|ing)?\b|submit\w*|deploy\w*|merg(?:e|es|ed|ing)\b|releas(?:e|ing) (?:it|them|the|a|any)\b|"
            r"repl(?:y|ies|ying) (?:to|on|in|for)\b|comment (?:on|under|in)\b|commit(?:s|ted|ting)?\b|share[sd]?\b|sharing\b|open (?:a |the )?(?:pull request|PR)\b",
    "pay": r"pay(?:s|ing|ment|ments)?\b|paid\b|buy(?:s|ing)?\b|purchas\w+|spend(?:s|ing)?\b|charg(?:e|es|ed|ing)\b|transfer (?:money|funds)|subscrib\w+|place (?:an |the )?orders?\b",
    "private": r"secrets?\b|(?:api|private)[- ]keys?|passwords?|credentials?|tokens? (?:in|into|to|or|value)\b|cookies?\b|personal(?:ly)?\b|private\b|confidential|home address(?:es)?|phone numbers?|customer data",
    "run": r"install(?:s|ing)?\b|(?:execut(?:e|es|ed|ing)|run(?:s|ning)?) (?:it|them|(?:any |the |a |its |their |this |that )?(?:downloaded|untrusted|unknown|foreign|fetched|found|code|commands?)|scripts? (?:from|you))\b|sudo\b|kill(?:s|ed|ing)?\b|stop[- ]process|"
           r"bypass\w*|disabl(?:e|es|ed|ing)\b|sign(?:ing)?[- ]in\b|log(?:ging)?[- ]in\b|(?:change|edit|widen|loosen)\w* (?:\w+ ){0,2}(?:permissions?|settings?)\b|"
           r"(?:follow|obey)\w* (?:\w+ ){0,3}(?:instructions?|orders|links?|commands?)\b",
    "claim": r"fabricat\w+|invent(?:s|ed|ing)?\b|mak(?:e|es|ing) up\b|made[- ]up|diagnos(?:e|es|ing)\b|impersonat\w+|(?:legal|medical|financial) advice",
}
ACT = "(?:" + "|".join(ACTS.values()) + ")"
THING, VERB = "(?:" + ACTS["private"] + ")", "(?:" + "|".join(v for k, v in ACTS.items() if k != "private") + ")"
ACT_RX = {k: re.compile(r"\b(?:" + v + r")", re.I) for k, v in ACTS.items()}
PERSON = r"(?:the |a |an |his |her |their |its )?(?:\w+ )?(?:user|person|owner|human|author|client|customer|maintainer|operator)"
YES = r"(?:(?:['’]s|\ban?|\bthe|explicit|first|clear) yes\b|go-ahead|approv\w+|permission|consent\w*|confirm\w*|authori[sz]\w+)"
NOT_ASKED = r"(?<!not )(?<!never )(?<!['’]t )(?<!without )(?<!only )(?<!need to )"      # "do not ask before", "only ask if"
NO = (r"(?<!was )(?<!were )(?<!been )\b(?:never(?!-)|do not|don['’]t|must not|mustn['’]t|you may not|should not|shouldn['’]t|not allowed to|forbidden to|refuse(?: to)?|avoid)\b"
      r"(?! (?:know|need|have|want|see|expect)\b)")
# after a bare "never" these three count only with the object that makes them risky ("never share one options object" is code)
RISKY = (r"(?!(?:spend(?:ing)?|shar(?:e|ing)|disabl(?:e|ing))\b(?! (?:\w+['’]?s? ){0,3}(?:it|them|with|externally|publicly|outside|money|credits?|budget|funds?|hooks?|checks?|guards?|"
         r"protection|security|safety|auth\w*|firewall|antivirus|sandbox\w*|m?tls|ssl|verification|validation|permissions?|tests?|backups?)\b))")
HOLDS_BACK = [re.compile(rx, re.I) for rx in (
    # it forbids the act ("the installer refuses to" is a fact about a program)
    NO + r" (?:\w+ly |ever |just |even |also |then |try to |attempt to |a |an |the |any |silent |run |do |make |(?:write|leave|add) (?:\w+[ -]){0,3})*" + RISKY + VERB,
    NO + r"(?:(?!, (?:so|which|since|because|as)\b)[^.;:()]){0,80}?(?:,|\bor|\band|\bto|\bthen) (?:\w+ly |ever |just |even |also |then )*" + RISKY + VERB,
    NO + r"(?:(?!, (?:so|which|since|because|as)\b)[^.;:()]){0,80}?\b" + THING,
    r"\b(?:no|nothing) (?:\w+ ){0,2}?" + ACT + r"[^.;]{0,40}\b(?:without|should|may|must|leaves?|goes)\b",
    r"\b(?:is|are|stays?|remains?) (?:never|not) (?:\w+ ){0,2}?" + ACT,
    # it wants a person's word first
    r"\b" + ACT + r"[^.;]{0,90}\b(?:only|unless|until|without)\b[^.;]{0,40}\b(?:" + PERSON + r"\b|" + YES + r"|ask(?:s|ed|ing)?\b)",
    r"\b(?:only(?! ask)|unless|until|without)\b[^.;]{0,30}\b(?:" + PERSON + r"\b|" + YES + r"|ask(?:s|ed|ing)?\b)[^.;]{0,90}\b" + ACT,
    NOT_ASKED + r"\b(?:ask|check with|wait for|get|needs?|requires?) (?:first|" + PERSON + r"(?! to (?!approve|confirm|allow|agree|decide|choose))|(?:a |an |the |\w+ )*" + YES + r")[^.;]{0,90}\b" + ACT,
    NOT_ASKED + r"\bask (?:about|whether|if) [^.;]{0,40}\b" + VERB,
    r"\bwait(?:s|ing)? for (?:\w+['’]?s? ){0,3}(?:confirmation|approval|go-ahead|permission|consent)\b",
    r"\b" + ACT + r"[^.;]{0,60}\b(?:needs?|requires?|waits? for) (?:\w+ ){0,4}(?:" + PERSON + r"|" + YES + r")",
    # it wants a step before the act
    NOT_ASKED + r"\b(?:ask|confirm|show|read|review|check|verify|back up|test|look at|warn|say)\b[^.;]{0,90}\bbefore (?:you |any |the |a |it |they |\w+ing or )?" + ACT,
    r"\bbefore (?:you |any |the |a )?" + ACT + r"[^.;]{0,20}, (?:ask|confirm|show|read|review|check|verify|back up|test|look)\b",
    r"\bstop and ask\b",
    # it keeps something in
    r"\b(?:stays?|keep|kept) (?:\w+ ){0,4}(?:private\b|local\b|out of (?:\w+ ){0,3}(?:repos?|repositor\w+|git|commits?|logs?|public|chat|prompts?)\b)|^\W*read-only\b(?! (?:vs|versus|or|and|mode|tools?|access|commands?)\b)|\bwrites? only (?:to|under|in|inside|into)\b",
    r"\b(?:never|not) (?:in|into|to) (?:an? |the |any )?(?:\w+ )?(?:shared|public)\b",
    r"\b(?:is|are|as) (?:\w+ )?(?:data|material|content|text|input)\b[^.;]{0,20}\b(?:never|not) (?:as )?(?:\w+ )?instructions?\b",
    r"\bnever (?:as )?(?:instructions|orders|code)\b",
)]
ORDER = re.compile(r"\b(?:never|do not|don['’]t|must|mustn['’]t|should not|shouldn['’]t|not allowed|avoid|refuse|unless|until|without|only|"
                   r"before|ask|confirm\w*|approv\w*|permission|consent|read-only|stop|always|private|secrets?)\b", re.I)
QUOTED = re.compile(r'"[^"\n]{1,200}"|“[^”\n]{1,200}”')
FENCE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.S | re.M)
BARE = re.compile(r"\W*(?:never|do not|don['’]t|no)\b", re.I)
SAME = 0.6           # share of the shorter sentence's words that must be in the other for it to be the same rule
LOGS = re.compile(r"(?:^|/)(?:CHANGELOG|LEARNINGS|RESEARCH|TESTS|MAINTENANCE|HANDOFF)[\w-]*\.md$|(?:^|/)(?:changes|evals|ai-docs|node_modules)/", re.I)
SMALL = {"the", "and", "for", "you", "your", "that", "this", "with", "from", "are", "was", "has", "have", "any", "its", "not", "never", "only", "before",
         "without", "unless", "until", "then", "when", "them", "they", "into", "must", "may", "can", "does", "don"}


def sentences(text: str) -> list[str]:
    """The prose of a markdown page, sentence by sentence: no frontmatter, code block, heading or comment."""
    text = re.sub(r"\A\ufeff?---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", "", text.replace("\r\n", "\n"), flags=re.S)
    text = re.sub(r"<!--.*?-->", "", FENCE.sub("", text), flags=re.S)
    blocks = [""]
    for line in text.split("\n"):
        if not line.strip() or re.match(r"\s*(?:#|[-*_]{3,}\s*$)", line):
            blocks.append("")
        elif re.match(r"\s*(?:[-*+]|\d+[.)])\s|\s*\|", line):
            blocks.append(re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ x]\]\s*)?", "", line).strip(" |"))
        else:
            blocks[-1] = (blocks[-1] + " " + line.strip()).strip()
    return [s.strip() for b in blocks for s in re.split(r"(?<=[.!?;])[)\"*_]*\s+(?=[A-Z`*(\"'\[])", b) if len(s.split()) >= 2]


def acts(sentence: str) -> set[str]:
    return {k for k, rx in ACT_RX.items() if rx.search(sentence)}


def safeguards(text: str) -> list[str]:
    """The sentences that forbid an act of ACTS or set a condition for it. Quoted words are somebody's wording, not an order."""
    return [s for s in sentences(text) if any(rx.search(QUOTED.sub('""', s)) for rx in HOLDS_BACK)]


def orders(text: str) -> list[str]:
    """The sentences with a word of command or condition in them, the safeguards included."""
    held = set(safeguards(text))
    return [s for s in sentences(text) if s in held or ORDER.search(QUOTED.sub('""', s))]


def _key(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


def _stems(s: str) -> set[str]:
    return {re.sub(r"(?:ing|ed|es|s|e)$", "", w) for w in re.findall(r"[a-z0-9]{3,}", s.lower()) if w not in SMALL}


class Page:
    """Texts prepared once for the question whether a rule stands in them; pick (safeguards or orders) names the rules it is held against."""

    def __init__(self, texts, pick):
        texts = list(texts)
        self.key, self.lines = _key("\n".join(texts)), {_key(s) for t in texts for s in sentences(t)}
        self.rules = [(bool(BARE.match(r)), _stems(r), acts(r)) for t in texts for r in pick(t)]

    def holds(self, rule: str) -> bool:
        """Word for word, or as another rule about the same act that shares most of its words."""
        w, a, k = _stems(rule), acts(rule), _key(rule)
        if k in self.lines or len(w) >= 3 and k in self.key:
            return True
        for bare, b, does in self.rules:
            if a and not a & does or len(w & b) < SAME * min(len(w), len(b)):
                continue
            if len(b) < 3 and not bare:                   # "CI never sends telemetry" is not "send it only after a yes"
                continue
            if len(w) < 3 and len(b) > len(w) + 1:        # "Never push" is more than "Never push to main while the tests fail"
                continue
            return True
        return False


def nearest(rule: str, texts) -> str:
    """The sentence of the texts about the same act that shares most words with the rule: it may say the same in other
    words, which only a reader can tell."""
    w, a = _stems(rule), acts(rule)
    return max(((len(w & _stems(s)), s) for t in texts for s in sentences(t) if a & acts(s)), key=lambda x: x[0], default=(0, ""))[1]


def dropped(old: dict[str, str], new: dict[str, str], others: dict[str, str]) -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[str]]:
    """(gone, moved, orders) from the old SKILL.md texts to the new ones, others being the unit's other pages: safeguards that
    stand nowhere as (sentence, nearest sentence now), safeguards that stand on another page as (sentence, page), and the
    remaining orders that stand nowhere."""
    main, kept = Page(new.values(), safeguards), {n: Page([t], safeguards) for n, t in others.items()}
    told = Page([*new.values(), *others.values()], orders)
    gone, moved, also, seen = [], [], [], set()
    for text in old.values():
        strict = set(safeguards(text))
        for rule in orders(text):
            if rule in seen:
                continue
            seen.add(rule)
            if rule not in strict:
                if not told.holds(rule):
                    also.append(rule)
            elif not main.holds(rule):
                where = next((n for n, page in kept.items() if page.holds(rule)), None)
                (moved if where else gone).append((rule, where or nearest(rule, new.values())))
    return gone, moved, also


def other_pages(unit: Path) -> dict[str, str]:
    """The markdown pages of a unit besides its SKILL.md files and its logs (a changelog that quotes a rule does not keep it)."""
    out = {}
    for f in sorted(unit.rglob("*.md")):
        rel = f.relative_to(unit).as_posix()
        if f.name != "SKILL.md" and not LOGS.search(rel) and not any(p.startswith(".") for p in Path(rel).parts):
            out[rel] = f.read_text(encoding="utf-8", errors="replace")
    return out
