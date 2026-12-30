#!/usr/bin/env python3
"""update_releases.py — regenerate the release list in pgview.html from RELEASE.md.

Usage:
    python3 update_releases.py <RELEASE.md> <pgview.html>

Replaces the content between <!-- BEGIN RELEASES --> and <!-- END RELEASES -->.
Each "## vX.Y.Z" section becomes a card; the newest one is open. The type and
the one-line summary come from the overview table. "Unreleased" is skipped.

Exit codes: 0 success or already up-to-date, 1 error (nothing is written).
"""

import html
import re
import sys

BEGIN = "<!-- BEGIN RELEASES -->"
END = "<!-- END RELEASES -->"


def inline(text: str) -> str:
    """Render the inline Markdown used in RELEASE.md: code, bold, and links."""
    out = []
    for part in re.split(r"(`[^`]+`)", text):
        if part.startswith("`") and len(part) > 2:
            out.append(f"<code>{html.escape(part[1:-1])}</code>")
            continue
        part = html.escape(part)
        part = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", part)
        part = re.sub(r"\[([^\]]+)\]\((https://[^)\s]+)\)", r'<a href="\2" target="_blank">\1</a>', part)
        out.append(part)
    return "".join(out)


def parse(markdown: str) -> list[dict]:
    overview = {
        m[1]: (m[2].strip(), m[3].strip())
        for m in re.finditer(r"^\| \[(v[\d.]+)\]\([^)]*\) \|[^|]*\|([^|]*)\|(.*)\|\s*$", markdown, re.M)
    }
    releases = []
    for section in re.split(r"^## ", markdown, flags=re.M)[1:]:
        heading, _, body = section.partition("\n")
        version = heading.strip()
        if not re.fullmatch(r"v\d+\.\d+\.\d+", version):
            continue
        intro = re.search(r"^\*\*(\d{4}-\d\d-\d\d)\*\* · (.+)$", body, re.M)
        if intro is None or version not in overview:
            raise ValueError(f"{version}: date line or overview row not found")
        release = {"version": version, "date": intro[1], "intro": intro[2], "groups": [], "facts": {}}
        release["type"], release["summary"] = overview[version]
        group = None
        for line in body.splitlines():
            if m := re.fullmatch(r"\*\*([^*]+)\*\*", line):
                group = (m[1], [])
                release["groups"].append(group)
            elif m := re.match(r"- \*\*(Binaries|Links):\*\* (.+)", line):
                release["facts"][m[1]] = m[2]
            elif line.startswith("- "):
                if group is None:
                    raise ValueError(f"{version}: list item outside a group: {line}")
                group[1].append(line[2:])
        releases.append(release)
    return releases


def render_release(release: dict, latest: bool) -> str:
    version = release["version"]
    lines = [
        f'            <details class="release" id="release-{version}"{" open" if latest else ""}>',
        "                <summary>",
        f'                    <span class="release-version">{version}</span>',
    ]
    if latest:
        lines.append('                    <span class="badge badge-teal">Latest</span>')
    kind = release["type"]
    color = "badge-gray" if kind == "Patch" else "badge-blue"
    lines += [
        f'                    <span class="badge {color}">{html.escape(kind)}</span>',
        f'                    <time datetime="{release["date"]}">{release["date"]}</time>',
        f'                    <span class="release-summary">{inline(release["summary"])}</span>',
        "                </summary>",
        '                <div class="release-body">',
        f"                    <p>{inline(release['intro'])}</p>",
    ]
    for title, items in release["groups"]:
        upgrade = title == "Upgrade notes"
        if upgrade:
            lines.append('                    <div class="callout warn">')
        lines.append(f"                    <h4>{html.escape(title)}</h4>")
        lines.append("                    <ul>")
        lines += [f"                        <li>{inline(item)}</li>" for item in items]
        lines.append("                    </ul>")
        if upgrade:
            lines.append("                    </div>")
    facts = [inline(release["facts"][k]) for k in ("Links", "Binaries") if k in release["facts"]]
    lines.append(f'                    <p class="release-facts">{" · ".join(facts)}</p>')
    lines += ["                </div>", "            </details>"]
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <RELEASE.md> <pgview.html>", file=sys.stderr)
        return 1
    try:
        with open(sys.argv[1], encoding="utf-8") as fh:
            releases = parse(fh.read())
        with open(sys.argv[2], encoding="utf-8", newline="") as fh:
            page = fh.read()
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    start, end = page.find(BEGIN), page.find(END)
    if not releases or start == -1 or end < start:
        print("ERROR: no releases found, or sentinel comments missing", file=sys.stderr)
        return 1
    cards = "\n".join(render_release(r, i == 0) for i, r in enumerate(releases))
    updated = f"{page[:start]}{BEGIN}\n{cards}\n{page[end:]}"
    if updated == page:
        print("No changes — already up-to-date.")
        return 0
    with open(sys.argv[2], "w", encoding="utf-8", newline="") as fh:
        fh.write(updated)
    print(f"Release list updated ({len(releases)} releases).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
