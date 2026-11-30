
import json
import os
import time
import urllib.request
import urllib.error

from pathlib import Path
from datetime import datetime, timezone

USERNAME = "Dippp10-ally"
API = "https://api.github.com"

TOKEN = os.getenv("FOLLOW_TOKEN")

MAX_USERS_PER_RUN = 100
TOTAL_PARTS = 13
PROGRESS_PATH = Path("approved_following_progress.json")
HISTORY_PATH = Path("following_history.json")
REPORT_PATH = Path("follow_report.md")

HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "User-Agent": "improved-spork-tracker",
    "X-GitHub-Api-Version": "2022-11-28",
}

if not TOKEN:
    raise SystemExit("FOLLOW_TOKEN is missing.")


def api_request(url, method="GET"):
    request = urllib.request.Request(
        url,
        headers=HEADERS,
        method=method
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.status == 204:
                return None
            data = response.read()
            return json.loads(data.decode("utf-8")) if data else None

    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"GitHub API error {error.code}: {body}"
        ) from error


def load_json(path, default):
    if not path.exists():
        return default

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        raise RuntimeError(f"Invalid or unreadable JSON file: {path}")


def save_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(data, indent=2) + "\n",
        encoding="utf-8"
    )
    temp.replace(path)


def load_approved_users():
    users = []
    seen = set()

    for part in range(1, TOTAL_PARTS + 1):
        path = Path(f"approved_users_part_{part}.txt")

        if not path.is_file():
            raise RuntimeError(f"Missing approved file: {path}")

        for line in path.read_text(encoding="utf-8").splitlines():
            login = line.strip()

            if not login or login.startswith("#"):
                continue

            if login.lower() not in seen:
                seen.add(login.lower())
                users.append(login)

    return users


def get_existing_following():
    existing = set()
    page = 1

    while True:
        url = (
            f"{API}/users/{USERNAME}/following"
            f"?per_page=100&page={page}"
        )

        batch = api_request(url)

        if not isinstance(batch, list):
            raise RuntimeError("Unexpected following API response.")

        for user in batch:
            login = user.get("login")
            if login:
                existing.add(login.lower())

        print(f"Following page {page}: {len(batch)} accounts")

        if len(batch) < 100:
            break

        page += 1

    return existing


def follow_user(login):
    url = f"{API}/user/following/{login}"

    request = urllib.request.Request(
        url,
        headers=HEADERS,
        method="PUT"
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status == 204, "Follow request accepted"

    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        return False, f"HTTP {error.code}: {body}"

    except (urllib.error.URLError, TimeoutError) as error:
        return False, f"Network error: {error}"


def main():
    now = datetime.now(timezone.utc).isoformat()

    progress = load_json(PROGRESS_PATH, {
        "next_index": 0,
        "attempted": []
    })

    approved = load_approved_users()
    existing = get_existing_following()

    attempted = set(progress.get("attempted", []))
    start = int(progress.get("next_index", 0))

    successful = []
    skipped = []
    failed = []

    processed = 0
    index = start

    print("APPROVED USER FOLLOWING")
    print(f"Approved accounts: {len(approved)}")
    print(f"Already following: {len(existing)}")
    print(f"Starting index: {start}")

    while index < len(approved) and processed < MAX_USERS_PER_RUN:
        login = approved[index]
        index += 1

        if login.lower() == USERNAME.lower():
            skipped.append(login)
            continue

        if login.lower() in existing:
            skipped.append(login)
            continue

        if login.lower() in attempted:
            skipped.append(login)
            continue

        ok, message = follow_user(login)
        processed += 1

        if ok:
            successful.append(login)
            existing.add(login.lower())
            attempted.add(login.lower())
            print(f"FOLLOWED: {login}")
        else:
            failed.append((login, message))
            print(f"FAILED: {login}: {message}")

        time.sleep(1)

    # Reset the candidate index after one complete pass.
    complete = index >= len(approved)
    if complete:
        index = 0
        attempted.clear()

    save_json(PROGRESS_PATH, {
        "next_index": index,
        "attempted": sorted(attempted),
        "updated_at": now
    })

    # Verify the actual Following list after processing.
    final_following = get_existing_following()

    history = load_json(HISTORY_PATH, [])
    if not isinstance(history, list):
        history = []

    history.append({
        "timestamp": now,
        "following_count": len(final_following),
        "successful_this_run": len(successful)
    })

    save_json(HISTORY_PATH, history[-365:])

    report = [
        "# GitHub Following Report",
        "",
        f"Account: {USERNAME}",
        f"Date UTC: {now}",
        f"Following count: {len(final_following)}",
        f"Successful follows this run: {len(successful)}",
        f"Skipped: {len(skipped)}",
        f"Failed: {len(failed)}",
        f"Next candidate index: {index}",
        "",
        "## Successful follows",
        *[f"- {u}" for u in successful],
        "",
        "## Skipped",
        *[f"- {u}" for u in skipped],
        "",
        "## Failed",
        *[f"- {u}: {reason}" for u, reason in failed]
    ]

    REPORT_PATH.write_text(
        "\n".join(report) + "\n",
        encoding="utf-8"
    )

    print("\nFOLLOWING RUN COMPLETED")
    print(f"Successful: {len(successful)}")
    print(f"Skipped: {len(skipped)}")
    print(f"Failed: {len(failed)}")
    print(f"Actual Following count: {len(final_following)}")


if __name__ == "__main__":
    main()
