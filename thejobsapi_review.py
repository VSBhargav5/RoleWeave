"""Select one US posting for a local RoleWeave review. No profile access."""
import argparse
import getpass
import json
from pathlib import Path
import warnings
from urllib.parse import urlencode

from jsearch_session import reject_echo
from network_io import json_object, request_bytes
from roleweave import MARKETS, review, text
from source_links import source_link

HOST = "api.thejobsapi.com"


def search(title, account):
    params = {"title": text(title.strip(), "title"), "limit": 10}
    endpoint = "/v1/demo/jobs"
    if account:
        endpoint = "/v1/jobs"
        params.update(country="US", description="text")
    path = endpoint + "?" + urlencode(params)
    print("Account (uses credits)" if account else "Free US sample", HOST + path)
    if input("Send this one request? [y/N] ").strip().lower() != "y":
        return None
    key = None
    if account:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("The Jobs API key (one request): ")
        if not key or key in title:
            raise ValueError("Enter a key separately from the search terms")
    raw = request_bytes(HOST, path, key=key)
    if account:
        reject_echo(raw, key)
    data = json_object(raw)
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Expected a list of jobs")
    if not account and isinstance(data.get("sample"), dict):
        size = data["sample"].get("size")
        if type(size) is int:
            print(f"Searching a shared sample of {size} US jobs")
    options = []
    for job in data["jobs"]:
        if not isinstance(job, dict) or job.get("country") != "US":
            continue
        try:
            label = [text(job.get(k), k) for k in ("title", "organization")]
            link = source_link(job.get("url"))
            posting = text(job.get("description_text"), "posting")
        except ValueError:
            continue
        options.append(posting)
        print(len(options), *map(ascii, [*label, link]))
    return options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("title")
    parser.add_argument("output", type=Path)
    parser.add_argument("--market", choices=sorted(MARKETS), required=True)
    parser.add_argument("--account", action="store_true", help="Use account credits instead of the free sample")
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Choose a new file in an existing directory")
    options = search(args.title, args.account)
    if options is None:
        return
    if not options:
        print("No usable US postings on this page.")
        return
    selected = input("Posting number to save (Enter to cancel): ").strip()
    if not selected:
        return
    if selected not in map(str, range(1, len(options) + 1)):
        raise ValueError("Choose a listed posting number")
    data = {"market": args.market, "posting": options[int(selected) - 1], "facts": [], "requirements": []}
    review(data)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, getpass.GetPassWarning):
        raise SystemExit("Use an interactive terminal with hidden password input") from None
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None
