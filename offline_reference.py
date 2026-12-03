"""An offline reference Nova can quote without the internet, folded from two open collections:
  - hacker-laws (github.com/dwmkerr/hacker-laws, CC-BY): laws and principles of building software.
  - BlueTeam-Tools (github.com/A-poc/BlueTeam-Tools, MIT): defensive / blue-team tooling, by what it is for.
Only the owner's own defence and learning; the blue-team entries are defensive (detection, response, hardening).
look_up(query) returns the few entries that match, as plain text Nova reads back in her own words.
"""
from __future__ import annotations

# (name, what it says) — the well-known laws, summarised.
LAWS: tuple[tuple[str, str], ...] = (
    ("Amdahl's Law", "The speed-up from parallelising is capped by the part that stays sequential."),
    ("Brooks's Law", "Adding people to a late software project makes it later."),
    ("Conway's Law", "A system's design mirrors the communication structure of the team that built it."),
    ("Cunningham's Law", "The best way to get the right answer online is to post the wrong one."),
    ("Dunbar's Number", "A person keeps stable relationships with only about 150 people; teams feel it too."),
    ("The Dunning-Kruger Effect", "The less skilled overrate themselves; experts underrate themselves."),
    ("Gall's Law", "A working complex system grew from a working simple one; designing the complex one straight off fails."),
    ("Goodhart's Law", "When a measure becomes a target, it stops being a good measure."),
    ("Hofstadter's Law", "It always takes longer than you expect, even when you account for Hofstadter's Law."),
    ("Hyrum's Law", "With enough users, every observable behaviour of your API will be depended on by someone."),
    ("The Law of Leaky Abstractions", "Every abstraction leaks the details it was meant to hide, sometimes."),
    ("Metcalfe's Law", "A network's value grows with the square of the number of connected users."),
    ("Murphy's Law", "Anything that can go wrong will go wrong."),
    ("Occam's Razor", "The simplest explanation that fits is usually the right one."),
    ("Parkinson's Law", "Work expands to fill the time available for it."),
    ("The Pareto Principle (80/20)", "Roughly 80% of effects come from 20% of causes."),
    ("The Peter Principle", "People rise to their level of incompetence."),
    ("The Principle of Least Astonishment", "A system should behave the way its users expect, with the fewest surprises."),
    ("The Robustness Principle (Postel's Law)", "Be conservative in what you send, liberal in what you accept."),
    ("The Law of Triviality (Bikeshedding)", "People give disproportionate weight to trivial, easy-to-grasp issues."),
    ("Wirth's Law", "Software gets slower faster than hardware gets faster."),
    ("The Broken Windows Theory", "Visible neglect invites more neglect; small rot spreads in a codebase too."),
    ("YAGNI", "You aren't gonna need it: don't build for a requirement that isn't real yet."),
    ("KISS", "Keep it simple: the simplest design that works is usually best."),
    ("DRY", "Don't repeat yourself: every piece of knowledge has one home."),
    ("The Single Responsibility Principle", "A unit of code should have one reason to change."),
)

# (name, category, what it is for) — defensive tooling, grouped by the job.
BLUE_TEAM: tuple[tuple[str, str, str], ...] = (
    ("Sysmon", "Endpoint logging", "Windows system monitor: detailed process, network and file events for detection."),
    ("Wazuh", "SIEM / XDR", "Open-source SIEM and endpoint detection: log analysis, file integrity, alerting."),
    ("Velociraptor", "Endpoint DFIR", "Hunt and collect forensic artifacts across many endpoints at once."),
    ("TheHive", "Incident response", "Case management for security incidents, with observables and tasks."),
    ("Cortex", "Analysis", "Runs analyzers on observables (IPs, hashes, domains) for triage."),
    ("MISP", "Threat intel", "Share and correlate indicators of compromise across a community."),
    ("Suricata", "Network IDS/IPS", "Inspect network traffic for known-bad patterns and anomalies."),
    ("Zeek", "Network monitoring", "Turn network traffic into rich logs for hunting and forensics."),
    ("Security Onion", "Network / SIEM", "A whole monitoring stack: Suricata, Zeek, the Elastic stack, hunting tools."),
    ("YARA", "Detection rules", "Describe and match malware families by patterns in files or memory."),
    ("Sigma", "Detection rules", "Write detection rules once, convert them to many SIEM query languages."),
    ("osquery", "Endpoint visibility", "Query your fleet's state as if the OS were a database."),
    ("CyberChef", "Analysis", "A toolbox for decoding, decrypting and inspecting data in the browser."),
    ("Autopsy", "Forensics", "Disk forensics: timelines, deleted files, artifacts from an image."),
    ("Volatility", "Memory forensics", "Pull processes, connections and injected code out of a memory dump."),
    ("GRR Rapid Response", "Endpoint DFIR", "Remote live forensics and response at scale."),
    ("Atomic Red Team", "Detection testing", "Small, safe tests that exercise your detections against known techniques."),
    ("Caldera", "Adversary emulation", "Automate authorized adversary emulation to check your defences."),
    ("Lynis", "Hardening audit", "Audit a Unix system's configuration for hardening gaps."),
    ("OpenVAS / Greenbone", "Vulnerability scan", "Scan your own hosts for known vulnerabilities."),
)


def _score(query: str, *fields: str) -> int:
    words = [word for word in query.lower().split() if len(word) > 2]
    hay = " ".join(fields).lower()
    return sum(hay.count(word) for word in words) + sum(5 for word in words if word in hay.split())


def look_up(query: str, limit: int = 4) -> str:
    """The laws and defensive tools that best match the query, as text; a short note when nothing matches."""
    query = " ".join(str(query or "").split())[:200]
    if not query:
        return "Ask about a law or principle (e.g. Conway's Law, Goodhart) or a defensive topic (SIEM, detection, forensics)."
    laws = sorted(((_score(query, name, what), name, what) for name, what in LAWS), reverse=True)
    tools = sorted(((_score(query, name, cat, what), name, cat, what) for name, cat, what in BLUE_TEAM), reverse=True)
    lines: list[str] = []
    for score, name, what in laws[:limit]:
        if score > 0:
            lines.append(f"- {name}: {what}")
    hits = [f"- {name} ({cat}): {what}" for score, name, cat, what in tools[:limit] if score > 0]
    if hits:
        lines.append("Defensive tools:")
        lines.extend(hits)
    if not lines:
        return (f"Nothing in the offline reference matches “{query}”. It holds software laws (Conway, Goodhart, Hyrum, "
                "Occam…) and defensive tools (SIEM, IDS, forensics, detection rules).")
    return "From Nova's offline reference (hacker-laws, BlueTeam-Tools):\n" + "\n".join(lines)
