"""Publish the staged site data to the `data` branch.

`site/data/` is already exactly what the page reads: one JSON per slice plus `index.json`.
This mirrors that directory onto its own branch, so nightly refreshes stay out of the main
history and a bad run can never leave the code tree half-written.

    python3 publish.py --dry-run      # show what would be published
    python3 publish.py                # commit to a temp repo and push to origin/data
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile

SOURCE = "site/data"
BRANCH = "data"


def summarize(index):
    return "publishing %d slice%s: %s" % (
        len(index["slices"]),
        "" if len(index["slices"]) == 1 else "s",
        ", ".join(
            "%s %s (%d teams)" % (s["sport"], s["season"], s["rated_teams"])
            for s in index["slices"]
        ),
    )


def origin_url(repo="."):
    result = subprocess.run(
        ["git", "-C", repo, "remote", "get-url", "origin"], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def publish(source_dir, destination, branch=BRANCH, remote_url=None):
    """Copy the staged tree into `destination` and force-push it as an orphan commit."""
    remote_url = remote_url or origin_url()
    os.makedirs(destination, exist_ok=True)
    for name in sorted(os.listdir(source_dir)):
        shutil.copyfile(os.path.join(source_dir, name), os.path.join(destination, name))

    def git(*args):
        subprocess.run(["git", "-C", destination] + list(args), check=True, capture_output=True)

    git("init", "-q")
    git("checkout", "-q", "-b", branch)
    git("add", "-A")
    git(
        "-c",
        "user.name=vhsl-power-point-helper",
        "-c",
        "user.email=noreply@github.com",
        "commit",
        "-q",
        "-m",
        "data: %s" % datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    git("remote", "add", "origin", remote_url)
    git("push", "-q", "--force", "origin", "HEAD:refs/heads/%s" % branch)
    return raw_url()


def raw_url(owner="jackson-guthrie", repo="vhsl-power-point-helper", branch=BRANCH):
    return "https://raw.githubusercontent.com/%s/%s/%s/index.json" % (owner, repo, branch)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", default=None, help="write the payload here instead of pushing")
    args = parser.parse_args(argv)

    index_path = os.path.join(SOURCE, "index.json")
    if not os.path.exists(index_path):
        print("nothing to publish: %s missing, run make all" % index_path, file=sys.stderr)
        return 1
    with open(index_path, encoding="utf-8") as fh:
        index = json.load(fh)

    # A force-push of an empty dataset would blank the site; a red run is the lesser evil.
    if not any(slice_["rated_teams"] for slice_ in index["slices"]):
        print("refusing to publish: every slice has zero rated teams", file=sys.stderr)
        return 1

    print(summarize(index))

    if args.dry_run or args.out:
        destination = args.out or tempfile.mkdtemp(prefix="vhsl-data-")
        os.makedirs(destination, exist_ok=True)
        for name in sorted(os.listdir(SOURCE)):
            shutil.copyfile(os.path.join(SOURCE, name), os.path.join(destination, name))
        print("dry run: wrote %s to %s" % (", ".join(sorted(os.listdir(destination))), destination))
        return 0

    destination = tempfile.mkdtemp(prefix="vhsl-data-")
    try:
        publish(SOURCE, destination)
    except subprocess.CalledProcessError as error:
        print(
            "publish failed: %s" % (error.stderr or b"").decode("utf-8", "replace").strip(),
            file=sys.stderr,
        )
        return 1
    finally:
        shutil.rmtree(destination, ignore_errors=True)
    print("pushed to %s" % raw_url())
    return 0


if __name__ == "__main__":
    sys.exit(main())
