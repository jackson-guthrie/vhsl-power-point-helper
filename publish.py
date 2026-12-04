"""Publish generated data to the `data` branch.

The code tree stays source only: ratings and games live on their own branch, which CI
force-updates on every run and the site reads over HTTPS. That keeps nightly refreshes
out of the main history, and means a bad run can never leave the code tree half-written.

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

FILES = [
    ("data/ratings/2024-25/baseball/6B.json", "ratings.json"),
    ("data/games/2024-25/baseball.ndjson", "games.ndjson"),
]
BRANCH = "data"


def summarize(ratings_path):
    with open(ratings_path, encoding="utf-8") as fh:
        ratings = json.load(fh)
    return "rated %d of %d %s teams from %d games (as of %s)" % (
        ratings["rated_teams"],
        ratings["member_teams"],
        ratings["region"],
        ratings["games_counted"],
        ratings["as_of"],
    )


def origin_url(repo="."):
    result = subprocess.run(
        ["git", "-C", repo, "remote", "get-url", "origin"], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def publish(source_files, destination, branch=BRANCH, remote_url=None):
    """Write the payload into `destination` and force-push it as an orphan commit."""
    remote_url = remote_url or origin_url()
    os.makedirs(destination, exist_ok=True)
    for path, name in source_files:
        shutil.copyfile(path, os.path.join(destination, name))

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
    return "https://raw.githubusercontent.com/%s/%s/%s/ratings.json" % (owner, repo, branch)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", default=None, help="write the payload here instead of pushing")
    args = parser.parse_args(argv)

    missing = [path for path, _ in FILES if not os.path.exists(path)]
    if missing:
        print("nothing to publish: %s" % ", ".join(missing), file=sys.stderr)
        return 1

    print(summarize(FILES[0][0]))

    if args.dry_run or args.out:
        destination = args.out or tempfile.mkdtemp(prefix="vhsl-data-")
        for path, name in FILES:
            shutil.copyfile(path, os.path.join(destination, name))
        print("dry run: wrote %s to %s" % (", ".join(name for _, name in FILES), destination))
        print("site reads %s" % raw_url())
        return 0

    destination = tempfile.mkdtemp(prefix="vhsl-data-")
    try:
        publish(FILES, destination)
    except subprocess.CalledProcessError as error:
        print("publish failed: %s" % (error.stderr or b"").decode("utf-8", "replace").strip(),
              file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(destination, ignore_errors=True)
    print("pushed to %s" % raw_url())
    return 0


if __name__ == "__main__":
    sys.exit(main())
