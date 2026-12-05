#!/usr/bin/env python3
"""Select reviewed ad rules from one maintained upstream and publish atomically.

SPDX-License-Identifier: GPL-3.0-only
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ("Rule", "URL Rewrite", "Body Rewrite", "Map Local")
VALIDATOR = "https://services.nssurge.com/v1/config/validate"


def fetch(url, data=None):
    headers = {"User-Agent": "surge-personal-sync", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if urllib.parse.urlsplit(url).hostname == "api.github.com" and os.getenv("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read(512 * 1024 + 1)
    if len(content) > 512 * 1024:
        raise ValueError("Source exceeds 512 KiB: " + url)
    return content.decode("utf-8-sig")


def parse_module(content):
    sections = {}
    section = None
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";", "//")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            sections.setdefault(section, [])
        elif section is not None:
            sections[section].append(line)
        else:
            raise ValueError("Content before first module section")
    if not sections:
        raise ValueError("Source is not a module")
    return sections


def source_date(content, max_age_days, today):
    match = re.search(r"^#!date\s*=\s*(\d{4}-\d{2}-\d{2})", content, re.M)
    if not match:
        raise ValueError("Upstream module has no maintenance date")
    date = dt.date.fromisoformat(match[1])
    age = (today - date).days
    if not 0 <= age <= max_age_days:
        raise ValueError(f"Upstream module date {date} is outside the {max_age_days}-day window")
    return date.isoformat()


def select_app(app, contents):
    selected = {section: [] for section in SECTIONS}
    source_sections = [parse_module(content) for content in contents]
    for section, patterns in app["select"].items():
        if section not in SECTIONS:
            raise ValueError("Unreviewed section: " + section)
        for pattern in patterns:
            if not any(re.search(pattern, line) for source in source_sections for line in source.get(section, [])):
                raise ValueError(f"{app['id']}: upstream changed; selector no longer matches: {pattern}")
        for source in source_sections:
            for line in source.get(section, []):
                if not any(re.search(pattern, line) for pattern in patterns):
                    continue
                for before, after in app.get("replace", {}).items():
                    line = line.replace(before, after)
                # This edition has no remotely loaded resources or scripts.
                if any(value in line for value in ("{{{", "script-path=", " data=\"http", " data=http")):
                    raise ValueError(f"{app['id']}: unexpected remote resource or unresolved argument")
                if section == "Rule" and (",REJECT" not in line or line.startswith(("RULE-SET,", "DOMAIN-SET,"))):
                    raise ValueError(f"{app['id']}: only inline reject rules are allowed")
                if line not in selected[section]:
                    selected[section].append(line)
    if not any(selected.values()):
        raise ValueError("No applicable rules for " + app["id"])
    return selected


def render_module(title, description, selected, hosts, repository):
    lines = [f"#!name = {title}", f"#!desc = {description}",
             "#!author = fmz200/奶思；Karal23 按需筛选整合",
             "#!category = Personal Ads", f"#!homepage = https://github.com/{repository}",
             "# SPDX-License-Identifier: GPL-3.0-only",
             "# Adapted from fmz200/wool_scripts. See SOURCES.md and upstream.lock.json."]
    for section in SECTIONS:
        if selected[section]:
            lines += ["", f"[{section}]", *selected[section]]
    if hosts:
        if any(not re.fullmatch(r"[a-z0-9.-]+", host) for host in hosts):
            raise ValueError("Only exact MITM hostnames are allowed")
        lines += ["", "[MITM]", "hostname = %APPEND% " + ", ".join(dict.fromkeys(hosts))]
    return "\n".join(lines) + "\n"


def validation_profile(module):
    sections = parse_module(module)
    sections.setdefault("Rule", []).append("FINAL,DIRECT")
    lines = ["[General]", "dns-server = system", ""]
    for section, entries in sections.items():
        lines += [f"[{section}]"]
        lines += [line.replace("hostname = %APPEND% ", "hostname = ") for line in entries]
        lines.append("")
    return "\n".join(lines)


def validate_native(module):
    data = json.dumps({"profile": validation_profile(module)}).encode()
    result = json.loads(fetch(VALIDATOR, data))
    if result.get("valid") is not True:
        raise ValueError("Surge parser rejected generated profile: " + json.dumps(result, ensure_ascii=False))


def build(config, downloader=fetch, validator=validate_native, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    upstream = config["upstream"]
    commit = json.loads(downloader(f"https://api.github.com/repos/{upstream}/commits/{config['branch']}"))
    revision = commit["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid upstream commit")
    files = {}
    for app in config["apps"]:
        for path in app["sources"]:
            if path not in files:
                url = f"https://raw.githubusercontent.com/{upstream}/{revision}/{urllib.parse.quote(path)}"
                content = downloader(url)
                date = source_date(content, config["max_source_age_days"], today)
                files[path] = {"text": content, "date": date,
                               "sha256": hashlib.sha256(content.encode()).hexdigest()}
    output = {}
    combined = {section: [] for section in SECTIONS}
    all_hosts = []
    counts = {}
    for app in config["apps"]:
        selected = select_app(app, [files[path]["text"] for path in app["sources"]])
        counts[app["id"]] = {section: len(lines) for section, lines in selected.items() if lines}
        for section in SECTIONS:
            unique = [line for line in selected[section] if line not in combined[section]]
            if unique:
                combined[section] += ["# " + app["name"], *unique]
        all_hosts.extend(app["mitm"])
        output[f"modules/{app['id']}.sgmodule"] = render_module(
            "Personal Ads · " + app["name"], app["coverage"], selected, app["mitm"], config["repository"])
    combined_module = render_module("Personal Ads · 精简去广告",
        "按需收录 9 个 App 的广告规则；无远程脚本。范围与限制见仓库说明。",
        combined, all_hosts, config["repository"])
    validator(combined_module)
    output["Personal-Ads.sgmodule"] = combined_module
    lock = {"upstream": upstream, "commit": revision,
            "commit_date": commit["commit"]["committer"]["date"],
            "source_files": {path: {key: value for key, value in item.items() if key != "text"}
                             for path, item in files.items()}, "included": counts,
            "validation": "Surge native profile parser; no app-level acceptance claim"}
    output["upstream.lock.json"] = json.dumps(lock, ensure_ascii=False, indent=2) + "\n"
    return output


def publish(output, root):
    # All downloads, selections and native validation have succeeded before any write.
    with tempfile.TemporaryDirectory(prefix=".sync-", dir=root) as temporary:
        staging = Path(temporary)
        for name, content in output.items():
            destination = staging / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")
        for name in output:
            destination = root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staging / name, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate existing generated module without fetching upstream")
    args = parser.parse_args()
    config = json.loads((ROOT / "sources.json").read_text())
    if args.check:
        for app in config["apps"]:
            parse_module((ROOT / "modules" / (app["id"] + ".sgmodule")).read_text())
        validate_native((ROOT / "Personal-Ads.sgmodule").read_text())
        print("Generated modules and native Surge syntax: OK")
    else:
        output = build(config)
        publish(output, ROOT)
        print(f"Published {len(config['apps'])} app modules and one combined module; native Surge validation passed")


if __name__ == "__main__":
    main()
