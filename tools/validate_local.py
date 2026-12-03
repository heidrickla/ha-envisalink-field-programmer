"""Local stand-in for the checks CI would run.

hassfest and the HACS action run on GitHub; this approximates the parts of
them that can be checked with no network at all, plus the cross-file
consistency that nothing else checks: actions registered against actions
described, exceptions raised against exceptions declared, the quality scale
against the pinned rule list, the versions against each other. Run it before
a push so the push is not the first verification.

    python tools/validate_local.py
"""

from __future__ import annotations

import ast
import ipaddress
import json
import os
import re
import struct
import sys
from typing import Any

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DOMAIN = "envisalink_field_programmer"
COMP = os.path.join(ROOT, "custom_components", DOMAIN)
PLATFORMS = (
    "alarm_control_panel",
    "binary_sensor",
    "button",
    "number",
    "select",
    "sensor",
    "switch",
)
# Files that raise or re-raise for the user: platforms, services, setup.
EXCEPTION_SOURCES = (
    "__init__.py",
    "coordinator.py",
    "programming.py",
    "field_programming.py",
    "field_programming_services.py",
    *(f"{p}.py" for p in PLATFORMS),
)
# Exception classes whose message reaches the user, so each raise of one has
# to name a translation key. KeystrokeGuardError is this integration's own
# ServiceValidationError subclass; ZoneRefused is the Home Assistant-free zone
# refusal the zone action re-raises with the same key.
TRANSLATED_EXCEPTIONS = frozenset(
    {
        "ConfigEntryAuthFailed",
        "ConfigEntryNotReady",
        "HomeAssistantError",
        "KeystrokeGuardError",
        "ServiceValidationError",
        "UpdateFailed",
        "ZoneRefused",
    }
)
FORWARDED = "<forwarded>"

# hassfest requires these for a custom integration, and hacs/action's
# INTEGRATION_MANIFEST_JSON_SCHEMA requires all but iot_class.
REQUIRED_MANIFEST = [
    "domain",
    "name",
    "documentation",
    "codeowners",
    "iot_class",
    "issue_tracker",
    "version",
]
VALID_IOT_CLASS = {
    "assumed_state",
    "cloud_polling",
    "cloud_push",
    "local_polling",
    "local_push",
    "calculated",
}

# Manifest URLs every user follows, so every one of them has to resolve off
# this network. A non-routable host answers on one network only, and a bare
# hostname resolves against whatever search domain the reader happens to
# have, so both are failures rather than notes.
MANIFEST_URL_KEYS = ("documentation", "issue_tracker")

# hacs/action validates hacs.json against HACS_MANIFEST_JSON_SCHEMA in
# hacs/integration's utils/validate.py, which is extra=vol.PREVENT_EXTRA: an
# unknown key fails the reviewer's run. These are that schema's keys and the
# types it accepts. name is the one required key.
HACS_MANIFEST_KEYS: dict[str, tuple[type, ...]] = {
    "content_in_root": (bool,),
    "country": (str, list),
    "filename": (str,),
    "hacs": (str,),
    "hide_default_branch": (bool,),
    "homeassistant": (str,),
    "name": (str,),
    "persistent_directory": (str,),
    "render_readme": (bool,),
    "zip_release": (bool,),
}
# hacs/integration's const.LOCALE, the only values its country validator
# accepts. Outside this list the reviewer's run fails; a wrong value inside it
# hides the store listing from every user whose HACS country is set.
HACS_LOCALE = frozenset(
    (
        "ALL AF AL DZ AS AD AO AI AQ AG AR AM AW AU AT AZ BS BH BD BB BY BE "
        "BZ BJ BM BT BO BQ BA BW BV BR IO BN BG BF BI KH CM CA CV KY CF TD CL "
        "CN CX CC CO KM CG CD CK CR HR CU CW CY CZ CI DK DJ DM DO EC EG SV GQ "
        "ER EE ET FK FO FJ FI FR GF PF TF GA GM GE DE GH GI GR GL GD GP GU GT "
        "GG GN GW GY HT HM VA HN HK HU IS IN ID IR IQ IE IM IL IT JM JP JE JO "
        "KZ KE KI KP KR KW KG LA LV LB LS LR LY LI LT LU MO MK MG MW MY MV ML "
        "MT MH MQ MR MU YT MX FM MD MC MN ME MS MA MZ MM NA NR NP NL NC NZ NI "
        "NE NG NU NF MP NO OM PK PW PS PA PG PY PE PH PN PL PT PR QA RO RU RW "
        "RE BL SH KN LC MF PM VC WS SM ST SA SN RS SC SL SG SX SK SI SB SO ZA "
        "GS SS ES LK SD SR SJ SZ SE CH SY TW TJ TZ TH TL TG TK TO TT TN TR TM "
        "TC TV UG UA AE GB US UM UY UZ VU VE VN VG VI WF EH YE ZM ZW"
    ).split()
)

# Pinned from developers.home-assistant.io/docs/core/integration-quality-scale/checklist
# (checked 2026-09-02: 54 rules, none new or deprecated). The list is pinned
# here on purpose: a quality_scale.yaml that is missing a rule reads as
# complete, and checking against the full list turns an omission into a
# failure.
ALL_RULES = {
    # Bronze
    "action-setup",
    "appropriate-polling",
    "brands",
    "common-modules",
    "config-flow-test-coverage",
    "config-flow",
    "dependency-transparency",
    "docs-actions",
    "docs-conditions",
    "docs-high-level-description",
    "docs-installation-instructions",
    "docs-removal-instructions",
    "docs-triggers",
    "entity-event-setup",
    "entity-unique-id",
    "has-entity-name",
    "runtime-data",
    "test-before-configure",
    "test-before-setup",
    "unique-config-entry",
    # Silver
    "action-exceptions",
    "config-entry-unloading",
    "docs-configuration-parameters",
    "docs-installation-parameters",
    "entity-unavailable",
    "integration-owner",
    "log-when-unavailable",
    "parallel-updates",
    "reauthentication-flow",
    "test-coverage",
    # Gold
    "devices",
    "diagnostics",
    "discovery-update-info",
    "discovery",
    "docs-data-update",
    "docs-examples",
    "docs-known-limitations",
    "docs-supported-devices",
    "docs-supported-functions",
    "docs-troubleshooting",
    "docs-use-cases",
    "dynamic-devices",
    "entity-category",
    "entity-device-class",
    "entity-disabled-by-default",
    "entity-translations",
    "exception-translations",
    "icon-translations",
    "reconfiguration-flow",
    "repair-issues",
    "stale-devices",
    # Platinum
    "async-dependency",
    "inject-websession",
    "strict-typing",
}

failures: list[str] = []
notes: list[str] = []


def read(*parts: str) -> str:
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def read_json(*parts: str) -> Any:
    return json.loads(read(*parts))


def check(condition: bool, message: str) -> None:
    if not condition:
        failures.append(message)


def constants(source: str, prefix: str) -> dict[str, str]:
    """Module-level string assignments whose name starts with prefix."""
    found: dict[str, str] = {}
    for node in ast.parse(source).body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        target = node.targets[0] if isinstance(node, ast.Assign) else node.target
        if (
            isinstance(target, ast.Name)
            and target.id.startswith(prefix)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            found[target.id] = node.value.value
    return found


def entity_translation_keys(source: str) -> set[str]:
    """Entity translation keys a platform module uses.

    Two spellings count, because both name an entity: the class attribute
    ``_attr_translation_key = "x"``, and a ``translation_key="x"`` handed to an
    entity's constructor, which is how the platforms that build several
    entities from one class name each of them. A raise of a translated
    exception carries the same keyword and is not an entity name, so calls of
    those classes are skipped.
    """
    keys: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                name = (
                    target.id
                    if isinstance(target, ast.Name)
                    else getattr(target, "attr", "")
                )
                if (
                    name == "_attr_translation_key"
                    and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)
                ):
                    keys.add(node.value.value)
        elif isinstance(node, ast.Call):
            name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else getattr(node.func, "attr", "")
            )
            if name in TRANSLATED_EXCEPTIONS:
                continue
            for keyword in node.keywords:
                if (
                    keyword.arg == "translation_key"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                ):
                    keys.add(keyword.value.value)
    return keys


def raised_exceptions(source: str) -> list[tuple[str, str | None, int]]:
    """Every raise of a user-facing exception: class, translation key, line.

    The key is None when the raise passes none, "<not a literal>" when it
    passes something the cross-check against en.json cannot resolve, and
    FORWARDED when it passes on ``<name>.translation_key`` inside ``except
    <translated exception> as <name>``: those keys are checked where the
    caught exception is raised.
    """
    tree = ast.parse(source)
    forwarded: set[int] = set()
    for handler in ast.walk(tree):
        if not isinstance(handler, ast.ExceptHandler) or handler.name is None:
            continue
        caught = handler.type
        caught_name = (
            caught.id if isinstance(caught, ast.Name) else getattr(caught, "attr", "")
        )
        if caught_name not in TRANSLATED_EXCEPTIONS:
            continue
        for inner in ast.walk(handler):
            if isinstance(inner, ast.Raise) and isinstance(inner.exc, ast.Call):
                for keyword in inner.exc.keywords:
                    value = keyword.value
                    if (
                        keyword.arg == "translation_key"
                        and isinstance(value, ast.Attribute)
                        and value.attr == "translation_key"
                        and isinstance(value.value, ast.Name)
                        and value.value.id == handler.name
                    ):
                        forwarded.add(id(inner))
    found: list[tuple[str, str | None, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call):
            continue
        func = node.exc.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        if name not in TRANSLATED_EXCEPTIONS:
            continue
        key: str | None = None
        for keyword in node.exc.keywords:
            if keyword.arg != "translation_key":
                continue
            if id(node) in forwarded:
                key = FORWARDED
            elif isinstance(keyword.value, ast.Constant) and isinstance(
                keyword.value.value, str
            ):
                key = keyword.value.value
            else:
                key = "<not a literal>"
        found.append((name, key, node.lineno))
    return found


def pyproject_version() -> str | None:
    text = read(ROOT, "pyproject.toml")
    match = re.search(r'^\[project\][^\[]*?^version\s*=\s*"([^"]+)"', text, re.M | re.S)
    return match.group(1) if match else None


def version_tuple(version: str) -> tuple[int, int, int]:
    """Parse a Home Assistant version into integers so 2026.10 outranks 2026.3."""
    parts: list[int] = []
    for part in version.split(".")[:3]:
        match = re.match(r"\d+", part)
        parts.append(int(match.group()) if match else 0)
    while len(parts) < 3:
        parts.append(0)
    return parts[0], parts[1], parts[2]


REPO_ALLOWED_HOSTS: frozenset[str] = frozenset()


# ------------------------------------------------- development-host refusal
# hassfest and the HACS action read the manifest and nothing else, so a
# development address anywhere in the tree - a workflow comment, a README, a
# docstring - ships with every check green. Two rules, one strict and one
# narrower: the manifest URLs are refused for anything a user cannot open,
# and every published file is refused for anything that names this network.
import subprocess as _subprocess  # noqa: E402
from urllib.parse import urlsplit as _urlsplit  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _netblocks  # noqa: E402

MANIFEST_NETS = tuple(
    ipaddress.ip_network(c)
    for c in _netblocks.TREE_CIDRS + _netblocks.MANIFEST_ONLY_CIDRS
)
TREE_NETS = tuple(ipaddress.ip_network(c) for c in _netblocks.TREE_CIDRS)
MANIFEST_ONLY_NAMES = ("localhost",)
PRIVATE_SUFFIXES = _netblocks.PRIVATE_SUFFIXES

# Hosts that look like a development host and are not one: only the entries
# REPO_ALLOWED_HOSTS gives, each with its reason on its line.
ALLOWED_HOSTS: frozenset[str] = REPO_ALLOWED_HOSTS

# Development host names are matched too, and they cannot be listed here:
# naming them in a published file is the disclosure this rule exists to
# prevent. The environment carries them in from outside the tree.
DEV_HOST_ENV = "HA_DEV_HOST_NAMES"


def internal_names() -> list[str]:
    """Development host names, comma separated, from the environment.

    Each name matches with any trailing word characters, so a bare name also
    catches its -ci and -02 variants. No example name is written here: an
    example is itself a string in a published file, and a maintainer whose
    host carries that name would see the scan fail on this line.
    """
    raw = os.environ.get(DEV_HOST_ENV, "")
    return [n.strip().lower() for n in raw.split(",") if n.strip()]


# Text that ships to whoever clones or installs the repository. The file list
# comes from git rather than a walk: git already knows what is ignored, which
# is how private operational notes under an ignored directory stay out, and
# --others adds a file written but not yet staged, so a new file is scanned
# before it is committed.
PUBLISHED_SUFFIXES = {
    ".cfg",
    ".html",
    ".ini",
    ".json",
    ".md",
    ".py",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}
PUBLISHED_NAMES = {
    ".gitattributes",
    ".gitignore",
    "CODEOWNERS",
    "LICENSE",
    "LICENSE-APACHE",
    "NOTICE",
}
# The one published file the scan skips: it holds the CIDRs the scan matches
# on, so it would report itself. Nothing else may live in it.
SCAN_EXEMPT = ("tools/_netblocks.py",)

IP_LITERAL_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
# A bare IPv6 literal. The pattern over-matches - a MAC address and the "abc:"
# of a YAML key both reach it - and ipaddress.ip_address() decides.
IPV6_LITERAL_RE = re.compile(r"(?<![0-9A-Za-z:.])[0-9A-Fa-f:]{3,45}(?![0-9A-Za-z:.])")
# The optional bracketed group carries the colons of an IPv6 host. The trailing
# class excludes ] so that a URL does not run on past a closing bracket, which
# on its own truncates a bracketed host at the opening bracket.
URL_RE = re.compile(
    r"\b[a-zA-Z][a-zA-Z0-9+.\-]*://(?:\[[0-9A-Fa-f:.]+\])?[^\s\"'`<>)\]},]*"
)
# A host written in prose with no scheme. The suffix must end the name:
# \b would match the "home" of home-assistant.io. A file extension after the
# suffix makes a file name (settings.local.json, CLAUDE.local.md) and no host.
BARE_HOST_RE = re.compile(
    r"(?<![\w.-])(?:[a-z0-9][a-z0-9-]*\.)+"
    r"(?:corp|home|home\.arpa|intranet|internal|lan|local|localdomain)"
    r"(?![\w-]|\.[a-z])",
    re.IGNORECASE,
)
# A host made of anything else is a template - f"http://{host}/" - not a host.
HOST_CHARS_RE = re.compile(r"^[a-z0-9.\-\[\]:]+$", re.IGNORECASE)


def is_netmask(text: str) -> bool:
    """A dotted quad written as a contiguous subnet mask, 255.255.255.0 and up.

    Every such mask sits in the top reserved block and would otherwise be
    refused as a reserved address. The all-zero mask is a mask too, and is
    deliberately not exempt: as a host it is the unspecified address.
    """
    if not text.startswith("255."):
        return False
    try:
        value = int(ipaddress.IPv4Address(text))
    except ipaddress.AddressValueError:
        return False
    inverted = (~value) & 0xFFFFFFFF
    return inverted & (inverted + 1) == 0


def blocked_address(text: str, nets: tuple[Any, ...]) -> bool:
    """Whether text is an address literal inside one of nets."""
    if is_netmask(text):
        return False
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    return any(address in net for net in nets)


def blocked_host(host: str, nets: tuple[Any, ...], names: tuple[str, ...] = ()) -> bool:
    """Whether a hostname resolves or routes inside one network only.

    `names` are hosts refused by spelling rather than by address family. Only
    the manifest rule passes any: "localhost" names no machine on this
    network, so it is a dead documentation link but not a disclosure.
    """
    host = host.strip().rstrip(".").lower()
    if not host or host in ALLOWED_HOSTS:
        return False
    if host in names:
        return True
    if blocked_address(host, nets):
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        # A literal outside nets is a public address, whatever its shape.
        return False
    if host.endswith(PRIVATE_SUFFIXES):
        return True
    # A name with no dot is resolved against whatever search domain the reader
    # happens to have, so it names a machine on a LAN rather than on the net.
    return "." not in host


def unreachable_host(url: str) -> str | None:
    """The host of a manifest URL no user outside this network can open."""
    if not isinstance(url, str) or not url:
        return None
    try:
        host = _urlsplit(url).hostname or ""
    except ValueError:
        return None
    if host and not HOST_CHARS_RE.match(host):
        return None
    return host if blocked_host(host, MANIFEST_NETS, MANIFEST_ONLY_NAMES) else None


def malformed_url(url: Any) -> bool:
    """A manifest URL that is not an absolute http(s) URL with a host.

    unreachable_host answers with a host or None, so a string with no host at
    all, such as "not-a-url", has nothing to report. This check catches it.
    """
    if not isinstance(url, str) or not url:
        return True
    try:
        parts = _urlsplit(url)
    except ValueError:
        return True
    return parts.scheme not in {"http", "https"} or not parts.hostname


def published_files() -> list[str]:
    """Every text file that ships, relative to ROOT, from git's own index.

    Falls back to a walk when git is not there - an extracted tarball - so the
    rule still runs, and says so, rather than passing on an empty list.
    """
    paths: list[str] = []
    try:
        listing = _subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except OSError, _subprocess.SubprocessError:
        listing = None
    if listing is not None and listing.returncode == 0:
        paths = [p for p in listing.stdout.split("\0") if p]
    else:
        notes.append("git not available - the tree scan walked the directory instead")
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = [
                d
                for d in dirs
                if d not in {"__pycache__", "venv", "htmlcov", "node_modules"}
                and not (d.startswith(".") and d != ".github")
            ]
            for f in files:
                paths.append(
                    os.path.relpath(os.path.join(dirpath, f), ROOT).replace("\\", "/")
                )
    keep: list[str] = []
    for path in paths:
        if path in SCAN_EXEMPT:
            continue
        name = path.rsplit("/", 1)[-1]
        if (
            os.path.splitext(name)[1].lower() in PUBLISHED_SUFFIXES
            or name in PUBLISHED_NAMES
        ):
            keep.append(path)
    return sorted(keep)


def tree_hits(text: str, name_re: Any = None) -> list[tuple[int, str]]:
    """Every development host named in text, as (line number, host)."""
    hits: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if name_re is not None:
            for name in name_re.findall(line):
                if name.lower() not in ALLOWED_HOSTS:
                    hits.append((number, name.lower()))
        for literal in IP_LITERAL_RE.findall(line):
            if literal not in ALLOWED_HOSTS and blocked_address(literal, TREE_NETS):
                hits.append((number, literal))
        for literal in IPV6_LITERAL_RE.findall(line):
            if ":" not in literal or literal.lower() in ALLOWED_HOSTS:
                continue
            if blocked_address(literal, TREE_NETS):
                hits.append((number, literal.lower()))
        for url in URL_RE.findall(line):
            try:
                host = _urlsplit(url).hostname or ""
            except ValueError:
                continue
            if not host or not HOST_CHARS_RE.match(host):
                continue
            if blocked_host(host, TREE_NETS):
                hits.append((number, host))
        for name in BARE_HOST_RE.findall(line):
            if name.lower() not in ALLOWED_HOSTS:
                hits.append((number, name.lower()))
    return hits


def scan_published_tree() -> None:
    """Refuse a development host anywhere in the published tree."""
    exempt = os.path.join(ROOT, *SCAN_EXEMPT[0].split("/"))
    if os.path.isfile(exempt):
        allowed_names = {"TREE_CIDRS", "MANIFEST_ONLY_CIDRS", "PRIVATE_SUFFIXES"}
        for node in ast.parse(read(exempt)).body:
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                continue
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            targets = node.targets if isinstance(node, ast.Assign) else []
            if not all(
                isinstance(t, ast.Name) and t.id in allowed_names for t in targets
            ):
                failures.append(
                    f"{SCAN_EXEMPT[0]} holds more than the pinned address space; "
                    "the tree scan skips this file, so nothing else may live in it"
                )
                break
    # The run always says how many names it had, so a scan that was given none
    # does not read like a scan that found none.
    names = internal_names()
    name_re = None
    if names:
        name_re = re.compile(
            r"\b(?:" + "|".join(re.escape(n) for n in names) + r")\w*",
            re.IGNORECASE,
        )
    plural = "name" if len(names) == 1 else "names"
    notes.append(f"{len(names)} development host {plural} from {DEV_HOST_ENV}")
    seen = 0
    for path in published_files():
        full = os.path.join(ROOT, *path.split("/"))
        if not os.path.isfile(full):
            continue
        try:
            text = read(full)
        except OSError, UnicodeDecodeError:
            continue
        seen += 1
        for number, host in tree_hits(text, name_re):
            failures.append(
                f"{path}:{number} names {host} - that host is on the development "
                "network and means nothing to a user who installs this"
            )
    check(seen > 0, "the published-tree scan read no files, so it proved nothing")


def main() -> int:
    manifest = read_json(COMP, "manifest.json")
    const_src = read(COMP, "const.py")
    # The Marketplace ships translations/en.json alone; hassfest validates it.
    strings = read_json(COMP, "translations", "en.json")

    # ---------------------------------------------------------- manifest
    for key in REQUIRED_MANIFEST:
        check(key in manifest, f"manifest.json missing required key {key!r}")
    check(
        manifest.get("domain") == DOMAIN,
        f"manifest domain is {manifest.get('domain')!r}",
    )
    check(
        manifest.get("iot_class") in VALID_IOT_CLASS,
        f"manifest iot_class {manifest.get('iot_class')!r} is not a valid value",
    )
    check(
        isinstance(manifest.get("codeowners"), list)
        and all(c.startswith("@") for c in manifest["codeowners"]),
        "manifest codeowners entries must start with @",
    )
    keys = list(manifest)
    check(
        keys[:2] == ["domain", "name"] and keys[2:] == sorted(keys[2:]),
        "manifest keys must be domain, name, then alphabetical (hassfest MANIFEST)",
    )
    for key in MANIFEST_URL_KEYS:
        url = manifest.get(key)
        if not isinstance(url, str):
            check(key != "documentation", f"manifest.json {key} must be a URL string")
            continue
        host = unreachable_host(url)
        check(
            host is None,
            f"manifest.json {key} host {host!r} resolves on one network only; "
            "every user of a published integration follows this URL",
        )
    check(
        "quality_scale" not in manifest,
        "quality_scale in manifest.json: the badge is core-only, a custom "
        "integration builds to the rules and does not claim a tier",
    )
    # Every homeassistant.components import must be declared, one way or the other.
    declared_components = set(manifest.get("dependencies", [])) | set(
        manifest.get("after_dependencies", [])
    )
    used_components: set[str] = set()
    for f in os.listdir(COMP):
        if f.endswith(".py"):
            used_components |= set(
                re.findall(
                    r"^from homeassistant\.components\.(\w+)", read(COMP, f), re.M
                )
            )
    # Entity platform bases are imported by every platform and never declared.
    used_components -= set(PLATFORMS) | {"diagnostics"}
    check(
        used_components <= declared_components,
        f"manifest does not declare imported components {sorted(used_components - declared_components)}",
    )

    # Three files carry the version. Home Assistant reports the manifest, HACS
    # reads the release against it, and pyproject is what a packaging tool
    # reads; const.VERSION is the copy a Python reader can import.
    const_version = constants(const_src, "VERSION").get("VERSION")
    check(
        const_version == manifest.get("version"),
        f"const.VERSION {const_version!r} != manifest version {manifest.get('version')!r}",
    )
    project_version = pyproject_version()
    check(
        project_version == manifest.get("version"),
        f"pyproject version {project_version!r} != manifest version {manifest.get('version')!r}",
    )

    # ---------------------------------------------------------- hacs.json
    hacs = read_json(ROOT, "hacs.json")
    check("name" in hacs, "hacs.json must contain name")
    for key, value in hacs.items():
        types = HACS_MANIFEST_KEYS.get(key)
        if types is None:
            check(
                False,
                f"hacs.json key {key!r} is not in HACS's manifest schema, which "
                "is PREVENT_EXTRA, so the reviewer's hacs/action run fails on it",
            )
            continue
        check(
            isinstance(value, types),
            f"hacs.json {key!r} is {type(value).__name__}, must be "
            + " or ".join(t.__name__ for t in types),
        )
    country = hacs.get("country")
    countries = [country] if isinstance(country, str) else country
    if isinstance(countries, list):
        for value in countries:
            check(
                isinstance(value, str) and value.upper() in HACS_LOCALE,
                f"hacs.json country {value!r} is not in HACS's LOCALE list",
            )
    # Compare the parts as numbers: as strings "2026.10.0" sorts below "2026.3.0".
    check(
        version_tuple(hacs.get("homeassistant", "0")) >= (2026, 3, 0),
        "hacs.json homeassistant floor below 2026.3.0, the release whose brands "
        "component serves brand/ out of a custom integration; below it this "
        "integration has no icon at all, and it is in no brands repository",
    )

    # ---------------------------------------------------------- brand images
    # home-assistant/brands: an icon is square, 256 and 512; a logo is landscape
    # with its shortest side 128-256 (normal) and 256-512 (hDPI). Home Assistant
    # 2026.3 and later serves all four straight out of this directory, so these
    # are the sizes that have to be right here rather than in a pull request
    # against another repository.
    # The logo is pinned to one size inside that range, 512x256 and 1024x512,
    # which is what the sibling integrations ship. A range accepts a pair at a
    # different aspect, which renders at a different size beside them.
    brand = os.path.join(COMP, "brand")
    images: dict[str, bytes] = {}
    for name in ("icon.png", "icon@2x.png", "logo.png", "logo@2x.png"):
        path = os.path.join(brand, name)
        if not os.path.isfile(path):
            check(False, f"missing brand/{name}")
            continue
        with open(path, "rb") as fh:
            images[name] = fh.read()
        # IHDR is always the first chunk of a PNG: width then height, big-endian.
        width, height = struct.unpack(">II", images[name][16:24])
        if name.startswith("icon"):
            side = 512 if "@2x" in name else 256
            check(
                (width, height) == (side, side),
                f"brand/{name} is {width}x{height}, must be {side}x{side}",
            )
        else:
            want = (1024, 512) if "@2x" in name else (512, 256)
            check(
                (width, height) == want,
                f"brand/{name} is {width}x{height}, must be {want[0]}x{want[1]}",
            )
    icon_bytes = {v for k, v in images.items() if k.startswith("icon")}
    for name, data in images.items():
        check(
            not (name.startswith("logo") and data in icon_bytes),
            f"brand/{name} is a byte-for-byte copy of an icon, not a logo",
        )

    # ---------------------------------------------------------- translations
    check(
        not os.path.exists(os.path.join(COMP, "strings.json")),
        "strings.json is shipped; the Marketplace takes translations/en.json alone",
    )
    check(
        "[%key:" not in read(COMP, "translations", "en.json"),
        "translations/en.json holds a [%key:...] reference, which ships as literal text",
    )
    for flow in ("config", "options"):
        for step, spec in strings.get(flow, {}).get("step", {}).items():
            parts = {step: spec} | {
                f"{step}.{name}": sub for name, sub in spec.get("sections", {}).items()
            }
            for where, part in parts.items():
                data = set(part.get("data", {}))
                described = set(part.get("data_description", {}))
                check(
                    data == described,
                    f"{flow}.{where}: data_description {sorted(data ^ described)} out of step with data",
                )
    # Every form the flows show has its title and text.
    flow_src = read(COMP, "config_flow.py")
    shown = set(re.findall(r'step_id="(\w+)"', flow_src))
    declared_steps = set(strings.get("config", {}).get("step", {})) | set(
        strings.get("options", {}).get("step", {})
    )
    check(
        bool(shown) and shown <= declared_steps,
        f"config_flow.py shows steps {sorted(shown - declared_steps)} that en.json does not declare",
    )

    # ------------------------------------------------- entity translations
    # Every entity name comes from a translation key, and every declared key
    # belongs to an entity. A key on neither side is a name that silently
    # falls back to the object id.
    entity_strings = strings.get("entity", {})
    for platform in PLATFORMS:
        used = entity_translation_keys(read(COMP, f"{platform}.py"))
        declared_keys = set(entity_strings.get(platform, {}))
        check(
            used <= declared_keys,
            f"{platform}.py uses translation keys {sorted(used - declared_keys)} "
            "that en.json does not declare",
        )
        check(
            declared_keys <= used,
            f"en.json declares entity keys {sorted(declared_keys - used)} "
            f"that {platform}.py does not use",
        )
    check(
        set(entity_strings) <= set(PLATFORMS),
        f"en.json entity section names non-platforms {sorted(set(entity_strings) - set(PLATFORMS))}",
    )

    # ---------------------------------------------------------- actions
    services_yaml = os.path.join(COMP, "services.yaml")
    check(os.path.isfile(services_yaml), "services.yaml is missing")
    service_consts = set(constants(const_src, "SERVICE_").values())
    check(bool(service_consts), "const.py names no SERVICE_ constants")
    try:
        import yaml

        services = yaml.safe_load(read(services_yaml)) or {}
        check(
            set(services) == service_consts,
            f"services.yaml declares {sorted(services)} but const.py names "
            f"{sorted(service_consts)}",
        )
        # Fields are described inline in services.yaml (no services section
        # in en.json yet); when one appears the two must agree.
        if "services" in strings:
            for name, spec in services.items():
                yaml_fields = set((spec or {}).get("fields", {}))
                described = set(strings["services"].get(name, {}).get("fields", {}))
                check(
                    yaml_fields == described,
                    f"action {name}: services.yaml fields {sorted(yaml_fields)} != "
                    f"en.json fields {sorted(described)}",
                )
        # docs/reference.md documents every field of every action.
        reference = read(ROOT, "docs/reference.md")
        for name, spec in services.items():
            check(
                f"`{DOMAIN}.{name}`" in reference,
                f"docs/reference.md does not document action {name}",
            )
            for field in (spec or {}).get("fields", {}):
                check(
                    f"| `{field}` |" in reference,
                    f"docs/reference.md does not document field {field!r} of action {name}",
                )
    except ImportError:
        check(
            False,
            "PyYAML not installed - services.yaml was not parsed, so its "
            "checks did not run; run under the repo .venv",
        )

    # ---------------------------------------------------------- icons
    # Actions and the entities with no device class carry an icon; entities
    # whose device class already supplies one are deliberately absent, so an
    # entry here that en.json does not know is a typo, not an override.
    icons_path = os.path.join(COMP, "icons.json")
    check(os.path.isfile(icons_path), "icons.json is missing")
    if os.path.isfile(icons_path):
        icons = read_json(COMP, "icons.json")
        check(
            set(icons.get("services", {})) == service_consts,
            f"icons.json gives icons for {sorted(icons.get('services', {}))} but "
            f"const.py names {sorted(service_consts)}",
        )
        for platform, keys in icons.get("entity", {}).items():
            declared_keys = set(strings.get("entity", {}).get(platform, {}))
            check(
                set(keys) <= declared_keys,
                f"icons.json {platform} keys {sorted(set(keys) - declared_keys)} "
                "are not entity translation keys",
            )

    # ---------------------------------------------------------- quality scale
    scale_path = os.path.join(COMP, "quality_scale.yaml")
    check(os.path.isfile(scale_path), "quality_scale.yaml is missing")
    if os.path.isfile(scale_path):
        try:
            import yaml

            declared = yaml.safe_load(read(scale_path)).get("rules", {})
            missing = ALL_RULES - set(declared)
            check(not missing, f"quality_scale.yaml does not mention {sorted(missing)}")
            unknown = set(declared) - ALL_RULES
            check(not unknown, f"quality_scale.yaml invents rules {sorted(unknown)}")
            for rule, value in sorted(declared.items()):
                if isinstance(value, dict):
                    check(
                        value.get("status") in {"done", "todo", "exempt"},
                        f"{rule}: status must be done/todo/exempt",
                    )
                    if value.get("status") != "done":
                        check(
                            bool(str(value.get("comment", "")).strip()),
                            f"{rule}: a non-done status needs a comment saying why",
                        )
                else:
                    check(value == "done", f"{rule}: bare value must be 'done'")
            todo = sorted(
                r
                for r, v in declared.items()
                if isinstance(v, dict) and v.get("status") == "todo"
            )
            if todo:
                notes.append(f"quality scale still todo: {', '.join(todo)}")
        except ImportError:
            check(
                False,
                "PyYAML not installed - quality_scale.yaml was not parsed, so its "
                "checks did not run; run under the repo .venv",
            )

    # ------------------------------------------------- exception translations
    # Every user-facing exception raised anywhere in EXCEPTION_SOURCES carries
    # a translation key, that key is declared, and nothing declared is unused.
    # Read from the syntax tree, not a regex, so a raise the message formatting
    # hides is still seen.
    raised: set[str] = set()
    for f in EXCEPTION_SOURCES:
        for name, key, line in raised_exceptions(read(COMP, f)):
            check(
                key is not None,
                f"{f}:{line}: {name} raised without a translation key",
            )
            if key is not None and key != FORWARDED:
                raised.add(key)
    declared_exc = set(strings.get("exceptions", {}))
    check(
        raised <= declared_exc,
        f"code raises undeclared exception keys {sorted(raised - declared_exc)}",
    )
    check(
        declared_exc <= raised,
        f"en.json declares unused exceptions {sorted(declared_exc - raised)}",
    )

    # ----------------------------------------------------- issue translations
    issue_consts = set(constants(const_src, "ISSUE_").values())
    declared_issues = set(strings.get("issues", {}))
    check(
        issue_consts == declared_issues,
        f"const.py issues {sorted(issue_consts)} != en.json issues {sorted(declared_issues)}",
    )

    # ------------------------------------------------------------ platforms
    init_src = read(COMP, "__init__.py")
    check(
        "CONFIG_SCHEMA" in init_src, "__init__.py has async_setup but no CONFIG_SCHEMA"
    )
    for platform in PLATFORMS:
        check(
            f"Platform.{platform.upper()}" in init_src,
            f"{platform}.py exists but Platform.{platform.upper()} is not forwarded",
        )
        source = read(COMP, f"{platform}.py")
        check(
            "PARALLEL_UPDATES" in source,
            f"{platform}.py does not set PARALLEL_UPDATES",
        )
        check(
            "hass.data[" not in source,
            f"{platform}.py reads hass.data; the coordinator is entry.runtime_data",
        )

    # ---------------------------------------------- development-host refusal
    for _key in ("documentation", "issue_tracker"):
        if _key in manifest:
            check(
                not malformed_url(manifest.get(_key)),
                f"manifest {_key} is not an absolute http(s) URL a user can open",
            )
    scan_published_tree()

    # ---------------------------------------------------------- syntax
    for dirpath, _dirs, files in os.walk(COMP):
        for f in files:
            if f.endswith(".py"):
                path = os.path.join(dirpath, f)
                try:
                    ast.parse(read(path))
                except SyntaxError as err:
                    failures.append(f"{f}: {err}")

    # ---------------------------------------------------------- report
    print(f"manifest {manifest.get('domain')} {manifest.get('version')}")
    for n in notes:
        print(f"  NOTE   {n}")
    for f in failures:
        print(f"  FAIL   {f}")
    if not failures:
        print("  all offline checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
