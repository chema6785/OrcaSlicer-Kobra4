"""Weekly look at what the fork depends on (run by .github/workflows/kobra4_upstream_watch.yml).

- OrcaSlicer/OrcaSlicer: newest release and the nightly build (the `nightly-builds` release gets new files from
  every nightly), plus how many commits main got in the last week;
- JeyciHouses1986/OrcaSlicer-Kobra4 (the fork this one comes from): new commits and releases;
- OrcaSlicer PR 17532: its state.

What it saw last time is kept in the body of an issue ("Vigilancia del fork"); when something changed it adds a
comment there (GitHub then notifies chema6785) and, with the secret KOBRA4_NTFY_TOPIC, sends an ntfy notice too.
A fork starts with issues off (GitHub answers 410): then the state lives only in STATE_FILE, which the workflow keeps
as an artifact between runs, and the news go to the run summary and ntfy.
Standard library only; GITHUB_TOKEN and GITHUB_REPOSITORY come from Actions."""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
ORCA, JEYCI, PR = "OrcaSlicer/OrcaSlicer", "JeyciHouses1986/OrcaSlicer-Kobra4", 17532
ISSUE_TITLE = "Vigilancia del fork (OrcaSlicer, Jeyci, PR 17532)"
MARK = "<!-- kobra4-watch-state:"


def gh(path: str, token: str = "", method: str = "GET", body=None):
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "kobra4-watch",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read() or b"null")


def collect(get) -> dict:
    """The current state, with get(path) → JSON."""
    week_ago = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 7 * 86400))
    releases = [r for r in get(f"/repos/{ORCA}/releases?per_page=15") or [] if not r.get("draft")]
    stable = next((r for r in releases if not r.get("prerelease") and r.get("tag_name") != "nightly-builds"), {})
    nightly = next((r for r in releases if r.get("tag_name") == "nightly-builds"), {})
    orca_commits = get(f"/repos/{ORCA}/commits?sha=main&since={week_ago}&per_page=100") or []
    jeyci_commits = get(f"/repos/{JEYCI}/commits?per_page=10") or []
    jeyci_releases = get(f"/repos/{JEYCI}/releases?per_page=5") or []
    pr = get(f"/repos/{ORCA}/pulls/{PR}") or {}
    return {
        "orca_release": stable.get("tag_name", ""), "orca_release_date": (stable.get("published_at") or "")[:10],
        "orca_nightly": max([a.get("updated_at") or "" for a in nightly.get("assets") or []] +
                            [nightly.get("published_at") or ""])[:10],
        "orca_week_commits": len(orca_commits),
        "jeyci_head": (jeyci_commits[0].get("sha") or "")[:7] if jeyci_commits else "",
        "jeyci_new": [f"{c['sha'][:7]} {c['commit']['message'].splitlines()[0][:90]}" for c in jeyci_commits[:10]],
        "jeyci_release": jeyci_releases[0].get("tag_name", "") if jeyci_releases else "",
        "pr_state": "fusionado" if pr.get("merged_at") else (pr.get("state") or "?"),
        "pr_title": pr.get("title") or "", "pr_updated": (pr.get("updated_at") or "")[:10],
    }


def report(old: dict, new: dict) -> tuple:
    """(Markdown lines of what changed, changed?). The first run (old empty) reports everything once."""
    lines = []
    if new["orca_release"] != old.get("orca_release"):
        lines.append(f"- 🆕 **OrcaSlicer {new['orca_release']}** publicada ({new['orca_release_date']}). Plan: probar el "
                     "fork con ella y llevar los cambios (`orca-upstream-fixes`).")
    if new["orca_nightly"] and new["orca_nightly"] != old.get("orca_nightly"):
        lines.append(f"- 🌙 Nightly de OrcaSlicer del {new['orca_nightly']}; {new['orca_week_commits']} commits en main "
                     "la última semana.")
    if new["jeyci_head"] and new["jeyci_head"] != old.get("jeyci_head"):
        seen = old.get("jeyci_head") or ""
        fresh = []
        for c in new["jeyci_new"]:
            if seen and c.startswith(seen):
                break
            fresh.append(c)
        lines.append(f"- 🔧 **JeyciHouses1986/OrcaSlicer-Kobra4** tiene commits nuevos:")
        lines.extend(f"  - `{c}`" for c in fresh[:10])
    if new["jeyci_release"] and new["jeyci_release"] != old.get("jeyci_release"):
        lines.append(f"- 📦 Release nueva de Jeyci: **{new['jeyci_release']}**.")
    if (new["pr_state"], new["pr_updated"]) != (old.get("pr_state"), old.get("pr_updated")):
        lines.append(f"- 🔀 PR {PR} de OrcaSlicer ({new['pr_title']}): **{new['pr_state']}**, actualizada el "
                     f"{new['pr_updated']}.")
    return lines, bool(lines)


def state_of(body: str) -> dict:
    m = re.search(re.escape(MARK) + r"(.*?)-->", body or "", re.S)
    try:
        return json.loads(m.group(1)) if m else {}
    except ValueError:
        return {}


def body_for(state: dict) -> str:
    return ("Issue que mantiene `.github/workflows/kobra4_upstream_watch.yml` cada lunes: cada cambio en OrcaSlicer, "
            f"en el fork de JeyciHouses1986 o en la PR {PR} se añade aquí como comentario.\n\n"
            "Plan de mantenimiento: `tools/kobra4_server/CLAUDE.md` → *Mantener el fork*.\n\n"
            f"{MARK}{json.dumps(state)}-->")


def read_state(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def main():
    token, repo = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    state_file = os.environ.get("STATE_FILE", "")
    new = collect(lambda path: gh(path, token))
    issues = gh(f"/repos/{repo}/issues?state=open&per_page=100&creator=github-actions%5Bbot%5D", token) or []
    issue = next((i for i in issues if i.get("title") == ISSUE_TITLE), None)
    old = state_of(issue["body"]) if issue else read_state(state_file) if state_file else {}
    lines, changed = report(old, new)
    print("\n".join(lines) or "Sin novedades")
    if state_file:
        os.makedirs(os.path.dirname(state_file) or ".", exist_ok=True)
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(new, f)
    if changed and os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## Novedades de la semana\n\n" + "\n".join(lines) + "\n")
    if not issue:
        try:
            issue = gh(f"/repos/{repo}/issues", token, "POST", {"title": ISSUE_TITLE, "body": body_for(new)})
        except urllib.error.HTTPError as e:
            if e.code != 410:  # 410: issues are off (listing still answers, empty)
                raise
            print("Issues desactivados en el repositorio: el estado se guarda como artefacto", file=sys.stderr)
    else:
        gh(f"/repos/{repo}/issues/{issue['number']}", token, "PATCH", {"body": body_for(new)})
    if changed:
        if issue:
            gh(f"/repos/{repo}/issues/{issue['number']}/comments", token, "POST",
               {"body": "**Novedades de la semana**\n\n" + "\n".join(lines)})
        topic = os.environ.get("NTFY_TOPIC", "")
        if topic:
            text = "Novedades del fork: " + "; ".join(re.sub(r"[*`]", "", l.strip("- ")) for l in lines
                                                       if l.startswith("- "))
            req = urllib.request.Request(f"https://ntfy.sh/{urllib.parse.quote(topic)}?" + urllib.parse.urlencode(
                {"title": "Kobra 4 · mantenimiento", "click": (issue or {}).get("html_url") or
                 f"https://github.com/{repo}/actions/workflows/kobra4_upstream_watch.yml"}), data=text.encode("utf-8"))
            try:
                urllib.request.urlopen(req, timeout=20).read()
            except OSError as e:
                print(f"ntfy: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
