"""Max Footprint: what the public internet shows about the owner (self-audit), and, only when the owner asks, the public
accounts that match a name, username or email (people search). Inside Max mode, behind the BugHunter consent.

Credits: the idea and the set of checks follow OsintHunter (github.com/letox4/OsintHunter, MIT). The site list is
Sherlock's (github.com/sherlock-project/sherlock, MIT), downloaded at first use. No code from either is copied here.

Limits kept in this code, not just in the prompt:
- public sources only. No home address and no live location: nothing here reads or returns either.
- nothing watches a person over time: no schedule and no alerts. A search runs once, when the owner asks.
- breaches: the breach's name and date only, never the leaked data.
- phone numbers: country, carrier and line type only (offline, from libphonenumber), never who owns the number.
- a person search stops, and drops what it found, when the profiles point to a child.
- domains and IPs: only ones the owner says they own or are authorized to check.
Everything stays on this PC: cases are JSON files in Nova's data folder and the report goes to the Library.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from atomic_file import atomic_write

SITES_URL = "https://raw.githubusercontent.com/sherlock-project/sherlock/master/sherlock_project/resources/data.json"
SITES_MAX_AGE_S = 7 * 24 * 3600
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0"  # sites answer browsers
NOVA_UA = "Nova-Footprint/1.0"
TIMEOUT_S = 8
WORKERS = 24
MAX_BODY = 400_000
MAX_VARIANTS = 3
MAX_WAYBACK = 12
MAX_SUBDOMAINS = 60
RISKY_PORTS = {21: "FTP", 23: "Telnet", 445: "SMB", 3389: "Remote Desktop", 5900: "VNC", 3306: "MySQL",
               5432: "PostgreSQL", 6379: "Redis", 27017: "MongoDB", 9200: "Elasticsearch", 11211: "Memcached"}
BLOCKLISTS = ("zen.spamhaus.org", "bl.spamcop.net", "b.barracudacentral.org")
PURPOSES = ("Checking a contact before we meet", "Checking someone is who they say they are",
            "Business due diligence", "Reconnecting with someone", "Checking an account that contacted me")

Fetch = Callable[..., tuple[int, str, str]]  # (url, headers=None) -> (status, final url, body); status 0 = no answer


class Refused(ValueError):
    """A request Footprint will not run, with the reason in words."""


def fetch(url: str, headers: dict[str, str] | None = None) -> tuple[int, str, str]:
    if not url.startswith("https://"):  # the site list is downloaded: never let an entry make urllib open a file
        return 0, url, ""
    request = Request(url, headers={"User-Agent": NOVA_UA, **(headers or {})})
    try:
        with urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310 - https only, fixed hosts or Sherlock's list
            return response.status, response.geturl(), response.read(MAX_BODY).decode("utf-8", "replace")
    except HTTPError as exc:
        return exc.code, url, exc.read(MAX_BODY).decode("utf-8", "replace") if exc.fp else ""
    except (URLError, OSError, ValueError):
        return 0, url, ""


def get_json(get: Fetch, url: str, headers: dict[str, str] | None = None) -> Any:
    status, _final, body = get(url, headers)
    if status != 200:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return None


# ---------------------------------------------------------------- what the owner typed

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
USERNAME = re.compile(r"^@?[\w.\-]{2,40}$")
PHONE = re.compile(r"^\+?[\d\s().\-]{7,20}$")
DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$", re.I)


def kind_of(text: str) -> str:
    """email, phone, username or name: what a person-search input is."""
    text = text.strip()
    if EMAIL.match(text):
        return "email"
    if PHONE.match(text) and sum(ch.isdigit() for ch in text) >= 7:
        return "phone"
    if USERNAME.match(text) and " " not in text:
        return "username"
    if re.fullmatch(r"[^\W\d_]+(?:[ '\-][^\W\d_]+){1,3}", text):
        return "name"
    raise Refused("Give a name, a username or an email address.")


def aliases(username: str) -> list[str]:
    """The handle and the spellings people use for the same handle (dots, dashes and underscores swapped or dropped)."""
    handle = username.strip().lstrip("@")
    bare = re.sub(r"[._\-]", "", handle)
    swaps = [handle.replace(".", "_"), handle.replace("_", "."), handle.replace("-", "_")]
    return list(dict.fromkeys(item for item in [handle, bare, *swaps] if item))[:MAX_VARIANTS]


def name_usernames(name: str) -> list[str]:
    """Handles a person named this often picks: johnsmith, john.smith, john_smith, jsmith."""
    parts = [re.sub(r"[^\w]", "", part).lower() for part in name.split()]
    parts = [part for part in parts if part]
    if len(parts) < 2:
        return parts
    first, last = parts[0], parts[-1]
    return list(dict.fromkeys([first + last, f"{first}.{last}", f"{first}_{last}", first[0] + last]))


# ---------------------------------------------------------------- accounts (Sherlock's site list)

def load_sites(cache: Path, get: Fetch = fetch, now: float | None = None) -> dict[str, dict[str, Any]]:
    """Sherlock's site list, cached a week. Adult sites are left out."""
    now = time.time() if now is None else now
    data = None
    if cache.is_file() and now - cache.stat().st_mtime < SITES_MAX_AGE_S:
        data = json.loads(cache.read_text(encoding="utf-8"))
    if data is None:
        data = get_json(get, SITES_URL)
        if not isinstance(data, dict):
            if cache.is_file():
                data = json.loads(cache.read_text(encoding="utf-8"))
            else:
                raise RuntimeError("Couldn't download Sherlock's site list. Check the internet and try again.")
        else:
            cache.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(cache, json.dumps(data))
    return {name: site for name, site in data.items()
            if isinstance(site, dict) and "url" in site and not site.get("isNSFW")}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value] if value is not None else []


def check_site(site: dict[str, Any], username: str, get: Fetch) -> tuple[str, str] | None:
    """(profile url, page text) when the site has an account with this name, by the site's own rule in the list."""
    pattern = site.get("regexCheck")
    if pattern and not re.search(pattern, username):
        return None
    url = str(site["url"]).replace("{}", username)
    probe = str(site.get("urlProbe") or url).replace("{}", username)
    status, final, body = get(probe, {"User-Agent": BROWSER_UA, "Accept-Language": "en"})
    if status == 0:
        return None
    kinds = _as_list(site.get("errorType"))
    ok = 200 <= status < 300
    if "status_code" in kinds:
        codes = [int(code) for code in _as_list(site.get("errorCode")) if str(code).isdigit()]
        ok = ok and status not in codes
    if "message" in kinds:
        ok = ok and not any(str(message) in body for message in _as_list(site.get("errorMsg")))
    if "response_url" in kinds:
        ok = ok and final.rstrip("/") == probe.rstrip("/")
    return (url, body) if ok else None


@dataclass
class Account:
    site: str
    url: str
    handle: str
    confidence: int
    why: str
    first_seen: str = ""


def _mentions(text: str, words: list[str]) -> bool:
    low = text.casefold()
    return bool(words) and all(word.casefold() in low for word in words)


def score(handle: str, asked: str, how: str, text: str, name_words: list[str], other_ids: list[str]) -> tuple[int, str]:
    """0..100: how likely this account belongs to the person, and why, from what this one check saw."""
    base = {"exact": 60, "variant": 35, "from name": 25}[how]
    reasons = ["the exact handle" if how == "exact" else f"a spelling of {asked}" if how == "variant"
               else "a handle made from the name"]
    if _mentions(text, name_words):
        base += 25
        reasons.append("the page shows the name")
    if any(item and item.casefold() != handle.casefold() and item.casefold() in text.casefold() for item in other_ids):
        base += 15
        reasons.append("the page mentions another of the identifiers")
    return min(100, base), ", ".join(reasons)


def find_accounts(sites: dict[str, dict[str, Any]], handles: list[tuple[str, str, str]], get: Fetch,
                  name_words: list[str], other_ids: list[str], progress: Callable[[int, int], None] = lambda *_: None
                  ) -> tuple[list[Account], list[str]]:
    """handles: (handle, the input it came from, exact|variant|from name). Returns accounts and the page texts seen."""
    jobs = [(site_name, site, handle, asked, how) for handle, asked, how in handles for site_name, site in sites.items()]
    found: list[Account] = []
    texts: list[str] = []
    done = 0

    def one(job: tuple[str, dict[str, Any], str, str, str]) -> tuple[str, str, str, str, tuple[str, str] | None]:
        site_name, site, handle, asked, how = job
        try:
            return site_name, handle, asked, how, check_site(site, handle, get)
        except (re.error, KeyError, TypeError, ValueError):
            return site_name, handle, asked, how, None
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for site_name, handle, asked, how, hit in pool.map(one, jobs):
            done += 1
            if done % 50 == 0 or done == len(jobs):
                progress(done, len(jobs))
            if hit is None:
                continue
            url, text = hit
            confidence, why = score(handle, asked, how, text, name_words, other_ids)
            found.append(Account(site_name, url, handle, confidence, why))
            texts.append(text)
    best: dict[str, Account] = {}
    for account in found:  # one row per profile address, the strongest reading of it
        if account.url not in best or account.confidence > best[account.url].confidence:
            best[account.url] = account
    return sorted(best.values(), key=lambda item: (-item.confidence, item.site.casefold())), texts


# ---------------------------------------------------------------- a child: the search stops

MINOR_SIGNS = [
    re.compile(r"\b(?:i'?m|i am|age:?)\s*(?:1[0-7]|[5-9])\b(?!\s*(?:k|%|ft|cm|kg|lbs?|m\b|years? (?:in|of|exp)))", re.I),
    re.compile(r"\b(?:1[0-7]|[5-9])\s*(?:y/?o\b|yrs? old\b|years old\b)", re.I),
    re.compile(r"\b(?:middle school|elementary school|primary school|junior high|[5-9]th grade|year [5-9] student)\b", re.I),
]


def points_to_a_child(texts: list[str], today: date | None = None) -> bool:
    """Profiles that say the person is under 18: an age, a school grade, or a graduating class still in school."""
    year = (today or date.today()).year
    for text in texts:
        if any(sign.search(text) for sign in MINOR_SIGNS):
            return True
        for match in re.finditer(r"\bclass of (20\d\d)\b", text, re.I):
            if int(match.group(1)) > year:
                return True
    return False


# ---------------------------------------------------------------- email: breaches (names, dates), Gravatar

@dataclass
class Breach:
    name: str
    date: str


def breaches(email: str, get: Fetch = fetch) -> list[Breach]:
    """The breaches XposedOrNot knows this email was in: the breach's name and date, never what leaked."""
    found = get_json(get, f"https://api.xposedornot.com/v1/check-email/{quote(email.strip())}")
    names = [str(name) for group in (found or {}).get("breaches") or [] for name in _as_list(group)]
    if not names:
        return []
    catalog = get_json(get, "https://api.xposedornot.com/v1/breaches") or {}
    dates = {str(item.get("breachID")): str(item.get("breachedDate") or "")[:10]
             for item in catalog.get("exposedBreaches") or [] if isinstance(item, dict)}
    return sorted((Breach(name, dates.get(name, "")) for name in dict.fromkeys(names)), key=lambda item: item.date or "9")


def gravatar(email: str, get: Fetch = fetch) -> str:
    """The public Gravatar profile address for this email, or ""."""
    digest = hashlib.md5(email.strip().lower().encode(), usedforsecurity=False).hexdigest()
    status, _final, _body = get(f"https://gravatar.com/{digest}.json")
    return f"https://gravatar.com/{digest}" if status == 200 else ""


def first_archived(url: str, get: Fetch = fetch) -> str:
    """The Wayback Machine's first capture of this address, as YYYY-MM-DD, or ""."""
    rows = get_json(get, f"https://web.archive.org/cdx/search/cdx?url={quote(url, safe='')}&output=json&limit=1&fl=timestamp")
    if not isinstance(rows, list) or len(rows) < 2 or not rows[1]:
        return ""
    stamp = str(rows[1][0])
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}" if len(stamp) >= 8 else ""


# ---------------------------------------------------------------- phone: country, carrier, line type only

LINE_TYPES = {0: "landline", 1: "mobile", 2: "landline or mobile", 3: "toll-free", 4: "premium rate", 5: "shared cost",
              6: "internet (VoIP)", 7: "personal number", 8: "pager", 9: "universal access", 10: "voicemail"}


def phone_info(number: str, region: str = "US") -> dict[str, Any]:
    """Country, carrier and line type, worked out on this PC. Never who owns the number: nothing here can say that."""
    import phonenumbers
    from phonenumbers import carrier, geocoder
    try:
        parsed = phonenumbers.parse(number, None if number.strip().startswith("+") else region)
    except phonenumbers.NumberParseException as exc:
        raise Refused("That isn't a phone number Nova can read. Try it with the country code, like +1 555 123 4567.") from exc
    return {"valid": phonenumbers.is_valid_number(parsed),
            "country": geocoder.country_name_for_number(parsed, "en") or phonenumbers.region_code_for_number(parsed) or "",
            "carrier": carrier.name_for_number(parsed, "en") or "",
            "line": LINE_TYPES.get(phonenumbers.number_type(parsed), "unknown")}


# ---------------------------------------------------------------- domains and IPs the owner owns or may check

def dns(get: Fetch, name: str, kind: str) -> list[str]:
    answer = get_json(get, f"https://cloudflare-dns.com/dns-query?name={quote(name)}&type={kind}",
                      {"Accept": "application/dns-json"}) or {}
    return [str(item.get("data", "")).strip('"') for item in answer.get("Answer") or [] if isinstance(item, dict)]


def blocklisted(get: Fetch, ip: str) -> dict[str, str]:
    """Each blocklist: listed, clear, or unchecked (the list refused the public resolver or isn't IPv4)."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return {}
    if address.version != 4:
        return {name: "unchecked" for name in BLOCKLISTS}
    reverse = ".".join(reversed(ip.split(".")))
    out = {}
    for name in BLOCKLISTS:
        answers = [item for item in dns(get, f"{reverse}.{name}", "A") if item.startswith("127.")]
        if not answers:
            out[name] = "clear"
        elif all(item.startswith("127.255.255.") for item in answers):
            out[name] = "unchecked"
        else:
            out[name] = "listed"
    return out


def check_ip(get: Fetch, ip: str) -> dict[str, Any]:
    shodan = get_json(get, f"https://internetdb.shodan.io/{ip}") or {}
    return {"ip": ip, "ports": sorted(int(port) for port in shodan.get("ports") or []),
            "vulns": sorted(str(item) for item in shodan.get("vulns") or [])[:20],
            "blocklists": blocklisted(get, ip)}


def _rdap_events(data: dict[str, Any]) -> dict[str, str]:
    return {str(item.get("eventAction")): str(item.get("eventDate") or "")[:10]
            for item in data.get("events") or [] if isinstance(item, dict)}


def check_domain(get: Fetch, domain: str) -> dict[str, Any]:
    """DNS, registration (RDAP), certificates and subdomains (crt.sh), and each address's open ports and blocklists."""
    domain = domain.strip().lower().rstrip(".")
    addresses = [item for item in dns(get, domain, "A") if re.fullmatch(r"[\d.]+", item)][:4]
    txt = dns(get, domain, "TXT")
    rdap = _rdap_events(get_json(get, f"https://rdap.org/domain/{quote(domain)}") or {})
    certs = get_json(get, f"https://crt.sh/?q=%25.{quote(domain)}&output=json") or []
    names: set[str] = set()
    first_cert = ""
    for cert in certs if isinstance(certs, list) else []:
        for name in str(cert.get("name_value", "")).split("\n"):
            name = name.strip().lower()
            if name.endswith(domain) and "*" not in name:
                names.add(name)
        issued = str(cert.get("not_before") or "")[:10]
        if issued and (not first_cert or issued < first_cert):
            first_cert = issued
    return {"domain": domain, "addresses": addresses, "mx": dns(get, domain, "MX"),
            "spf": any(item.lower().startswith("v=spf1") for item in txt),
            "dmarc": any(item.lower().startswith("v=dmarc1") for item in dns(get, f"_dmarc.{domain}", "TXT")),
            "registered": rdap.get("registration", ""), "expires": rdap.get("expiration", ""),
            "first_cert": first_cert, "subdomains": sorted(names - {domain})[:MAX_SUBDOMAINS],
            "hosts": [check_ip(get, ip) for ip in addresses], "first_archived": first_archived(domain, get)}


# ---------------------------------------------------------------- the result: graph, timeline, fix checklist, report

@dataclass
class Result:
    kind: str                                  # self | person
    subject: str                               # what was searched (the owner's own identifiers, or the input)
    purpose: str = ""
    when: str = ""
    accounts: list[Account] = field(default_factory=list)
    breaches: dict[str, list[Breach]] = field(default_factory=dict)   # email -> breaches
    gravatars: dict[str, str] = field(default_factory=dict)
    phones: dict[str, dict[str, Any]] = field(default_factory=dict)
    domains: list[dict[str, Any]] = field(default_factory=list)
    ips: list[dict[str, Any]] = field(default_factory=list)
    stopped: str = ""                          # why the case stopped (a child), when it did
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.update(timeline=timeline(self), checklist=checklist(self), graph=graph(self))
        return data


def timeline(result: Result) -> list[dict[str, str]]:
    events = [{"date": item.date, "text": f"In the {item.name} breach ({email})"}
              for email, found in result.breaches.items() for item in found if item.date]
    events += [{"date": account.first_seen, "text": f"{account.site} profile first archived"}
               for account in result.accounts if account.first_seen]
    for domain in result.domains:
        for key, text in (("registered", "registered"), ("first_cert", "first certificate"),
                          ("first_archived", "first archived"), ("expires", "expires")):
            if domain.get(key):
                events.append({"date": domain[key], "text": f"{domain['domain']} {text}"})
    return sorted(events, key=lambda event: event["date"])


def checklist(result: Result, today: date | None = None) -> list[dict[str, str]]:
    """What to fix, worst first. Self-audit only: a person search is about someone else's accounts."""
    if result.kind != "self":
        return []
    today = today or date.today()
    items: list[tuple[int, str, str]] = []
    for email, found in result.breaches.items():
        for item in found:
            items.append((0, f"Change the password you used for {item.name}, and anywhere you reused it",
                          f"{email} was in the {item.name} breach{f' ({item.date})' if item.date else ''}. Turn on two-step sign-in."))
    for host in [*result.ips, *(host for domain in result.domains for host in domain["hosts"])]:
        for port in host["ports"]:
            if port in RISKY_PORTS:
                items.append((0, f"Close {RISKY_PORTS[port]} (port {port}) on {host['ip']}",
                              "It is open to the whole internet; reach it over a VPN instead."))
        if host["vulns"]:
            items.append((0, f"Patch {host['ip']}", f"Shodan lists known vulnerabilities: {', '.join(host['vulns'][:5])}."))
        for name, verdict in host["blocklists"].items():
            if verdict == "listed":
                items.append((1, f"Get {host['ip']} off {name}", "Mail from it is likely being rejected; find what sent spam."))
    for domain in result.domains:
        if domain.get("expires"):
            try:
                left = (date.fromisoformat(domain["expires"]) - today).days
            except ValueError:
                left = 999
            if left < 60:
                items.append((0, f"Renew {domain['domain']}", f"It expires {domain['expires']}; a lapsed domain can be bought by anyone."))
        if domain["mx"] and not domain["spf"]:
            items.append((1, f"Add an SPF record to {domain['domain']}", "Without it anyone can send mail that claims to be you."))
        if domain["mx"] and not domain["dmarc"]:
            items.append((1, f"Add a DMARC record to {domain['domain']}", "It tells mail servers to reject forged mail from your domain."))
        if len(domain["subdomains"]) >= 10:
            items.append((2, f"Review {domain['domain']}'s {len(domain['subdomains'])} public subdomains",
                          "Certificate logs show them to anyone; retire the ones you no longer use."))
    for email, url in result.gravatars.items():
        items.append((2, f"Check your public Gravatar for {email}", f"{url} is public and links that email to a profile."))
    if result.accounts:
        count = len(result.accounts)
        items.append((2, f"Review the {count} account{'' if count == 1 else 's'} found under your handles",
                      "Delete the ones you don't use; old accounts get taken over and used to impersonate you."))
    return [{"fix": fix, "why": why, "level": ("high", "medium", "low")[level]}
            for level, fix, why in sorted(items, key=lambda item: item[0])]


def graph(result: Result) -> dict[str, list[dict[str, Any]]]:
    """Nodes and links: the subject in the middle, then identifiers, then what each one led to (with a confidence)."""
    nodes = [{"id": "you", "label": "You" if result.kind == "self" else result.subject, "kind": "subject", "confidence": 100}]
    links = []

    def add(node_id: str, label: str, kind: str, confidence: int, parent: str = "you") -> None:
        if not any(node["id"] == node_id for node in nodes):
            nodes.append({"id": node_id, "label": label, "kind": kind, "confidence": confidence})
        links.append({"from": parent, "to": node_id})
    for account in result.accounts:
        add(f"handle:{account.handle}", f"@{account.handle}", "handle", 100)
        add(f"account:{account.url}", account.site, "account", account.confidence, f"handle:{account.handle}")
    for email, found in result.breaches.items():
        add(f"email:{email}", email, "email", 100)
        for item in found:
            add(f"breach:{item.name}", item.name, "breach", 100, f"email:{email}")
    for email in result.gravatars:
        add(f"email:{email}", email, "email", 100)
        add(f"gravatar:{email}", "Gravatar", "account", 100, f"email:{email}")
    for number, info in result.phones.items():
        add(f"phone:{number}", f"{info.get('country') or 'phone'} {info.get('line', '')}".strip(), "phone", 100)
    for domain in result.domains:
        add(f"domain:{domain['domain']}", domain["domain"], "domain", 100)
        for host in domain["hosts"]:
            add(f"ip:{host['ip']}", host["ip"], "ip", 100, f"domain:{domain['domain']}")
    for host in result.ips:
        add(f"ip:{host['ip']}", host["ip"], "ip", 100)
    return {"nodes": nodes, "links": links}


def report(result: Result) -> str:
    """The Library note: what was found, how sure, and (self-audit) what to fix."""
    data = result.as_dict()
    lines = [f"Footprint {'self-audit' if result.kind == 'self' else 'person search'}, {result.when}."]
    if result.purpose:
        lines.append(f"Purpose: {result.purpose}.")
    if result.stopped:
        lines.append(result.stopped)
        return "\n".join(lines)
    if data["checklist"]:
        lines += ["", "Fix first:"] + [f"- [{item['level']}] {item['fix']}: {item['why']}" for item in data["checklist"]]
    if result.accounts:
        lines += ["", "Accounts (confidence 0-100):"] + [
            f"- {account.site} {account.url} ({account.confidence}: {account.why})" for account in result.accounts]
    for email, found in result.breaches.items():
        lines.append(f"\nBreaches for {email} (names and dates only): "
                     + ", ".join(f"{item.name} {item.date}".strip() for item in found))
    for number, info in result.phones.items():
        lines.append(f"\nPhone {number}: {info['country']}, {info['carrier'] or 'carrier unknown'}, {info['line']}.")
    for domain in result.domains:
        lines.append(f"\n{domain['domain']}: registered {domain['registered'] or '?'}, expires {domain['expires'] or '?'}, "
                     f"{len(domain['subdomains'])} subdomains in certificate logs.")
    if data["timeline"]:
        lines += ["", "Timeline:"] + [f"- {event['date']} {event['text']}" for event in data["timeline"]]
    lines += ["", "Sources: Sherlock site list (MIT), XposedOrNot, Gravatar, Wayback Machine, Cloudflare DNS, RDAP, "
                  "crt.sh, Shodan InternetDB, DNS blocklists. Idea after OsintHunter (MIT)."]
    return "\n".join(lines)


def stamp() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------- the two searches

CHILD_STOP = ("Stopped: these profiles point to someone under 18. Nova doesn't search for children, so nothing from "
              "this search was kept.")
NO_REVERSE_PHONE = ("Nova doesn't look up who owns a phone number. Here is what the number itself says: its country, "
                    "carrier and line type.")


def _ip_or_domain(target: str) -> str:
    target = target.strip().lower()
    try:
        ipaddress.ip_address(target)
        return "ip"
    except ValueError:
        return "domain" if DOMAIN.match(target) else ""


def self_audit(ids: dict[str, Any], sites: dict[str, dict[str, Any]], get: Fetch = fetch, owner_name: str = "",
               progress: Callable[[str], None] = lambda _text: None) -> Result:
    """The owner's own usernames, emails, phone numbers, and the domains and IPs they own or may check."""
    usernames = [str(item).strip().lstrip("@") for item in ids.get("usernames") or [] if str(item).strip()]
    emails = [str(item).strip().lower() for item in ids.get("emails") or [] if EMAIL.match(str(item).strip())]
    result = Result("self", ", ".join([*usernames, *emails]) or "you", when=stamp())
    if usernames:
        handles = [(alias, name, "exact" if alias == name else "variant") for name in usernames for alias in aliases(name)]
        progress(f"Checking {len(sites)} sites for {len(handles)} handles")
        result.accounts, _texts = find_accounts(sites, handles, get, owner_name.split(), [*usernames, *emails],
                                                lambda done, total: progress(f"Sites checked: {done} of {total}"))
        for account in result.accounts[:MAX_WAYBACK]:
            account.first_seen = first_archived(account.url, get)
    for email in emails:
        progress(f"Breaches and Gravatar for {email}")
        result.breaches[email] = breaches(email, get)
        if found := gravatar(email, get):
            result.gravatars[email] = found
    for number in ids.get("phones") or []:
        try:
            result.phones[str(number)] = phone_info(str(number))
        except Refused as exc:
            result.notes.append(str(exc))
    targets = [str(item).strip() for item in ids.get("domains") or [] if str(item).strip()]
    if targets and not ids.get("authorized"):
        result.notes.append("Domains and IPs were skipped: tick that you own them or are authorized to check them.")
        targets = []
    for target in targets:
        progress(f"Checking {target}")
        kind = _ip_or_domain(target)
        if kind == "ip":
            result.ips.append(check_ip(get, target))
        elif kind == "domain":
            result.domains.append(check_domain(get, target))
        else:
            result.notes.append(f"{target} isn't a domain or an IP address.")
    return result


def person_search(text: str, purpose: str, sites: dict[str, dict[str, Any]], get: Fetch = fetch,
                  progress: Callable[[str], None] = lambda _text: None, today: date | None = None) -> Result:
    """Public accounts that match a name, username or email, each with a confidence. Never an address, a location or
    who owns a phone number; it stops if the profiles point to a child."""
    text = " ".join(text.split())
    if purpose not in PURPOSES:
        raise Refused("Pick why you are searching first; it is kept with the case.")
    kind = kind_of(text)
    result = Result("person", text, purpose=purpose, when=stamp())
    if kind == "phone":
        result.phones[text] = phone_info(text)
        result.notes.append(NO_REVERSE_PHONE)
        return result
    name_words: list[str] = []
    if kind == "email":
        local = text.split("@")[0]
        handles = [(alias, text, "variant") for alias in aliases(local)]
        progress("Breach names and Gravatar")
        result.breaches[text] = breaches(text, get)
        if found := gravatar(text, get):
            result.gravatars[text] = found
    elif kind == "username":
        handles = [(alias, text, "exact" if index == 0 else "variant") for index, alias in enumerate(aliases(text))]
    else:
        name_words = text.split()
        handles = [(handle, text, "from name") for handle in name_usernames(text)]
    progress(f"Checking {len(sites)} public sites for {len(handles)} handles")
    other_ids = [] if kind == "name" else [text]  # a name is already scored through name_words
    accounts, texts = find_accounts(sites, handles, get, name_words, other_ids,
                                    lambda done, total: progress(f"Sites checked: {done} of {total}"))
    if points_to_a_child(texts, today):
        return Result("person", text, purpose=purpose, when=result.when, stopped=CHILD_STOP)
    result.accounts = accounts
    return result
