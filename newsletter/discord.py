"""Send the archived web-card PNGs to the configured Discord webhook."""
import argparse
from contextlib import ExitStack
from datetime import date
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

from dotenv import load_dotenv
import httpx


def image_names(message):
    names = {item.get("filename") for item in message.get("attachments", [])}
    for embed in message.get("embeds", []):
        url = embed.get("image", {}).get("url")
        if url:
            parsed = urlsplit(url)
            names.add(parsed.netloc if parsed.scheme == "attachment" else parsed.path.rsplit("/", 1)[-1])
    return names


def claim_issue(client, issue):
    repo = os.environ["GITHUB_REPOSITORY"]
    auth = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"}
    response = client.post(
        f"https://api.github.com/repos/{repo}/git/refs",
        headers=auth,
        json={"ref": f"refs/tags/newsletter-discord/{issue}", "sha": os.environ["GITHUB_SHA"]},
    )
    if response.status_code == 422:
        ref = client.get(f"https://api.github.com/repos/{repo}/git/ref/tags/newsletter-discord/{issue}",
                         headers=auth)
        if ref.status_code == 200:
            print(f"{issue}: Discord delivery already claimed")
            return False
    if response.status_code != 201:
        raise RuntimeError(f"GitHub delivery claim failed (HTTP {response.status_code})")
    return True


def webhook_payload(issue, public_url):
    if not issue["cards"] or len(issue["cards"]) > 5:
        raise ValueError("An edition must contain one to five verified cards.")
    attachments, embeds = [], []
    for index, card in enumerate(issue["cards"]):
        name = card["file"]
        if not re.fullmatch(r"card-[1-5]\.png", name):
            raise ValueError("Invalid card filename.")
        attachments.append({"id": index, "filename": name, "description": card["title"]})
        embeds.append({"title": card["title"], "url": f"{public_url}#work-{index + 1}",
                       "image": {"url": f"attachment://{name}"}, "color": 0xA1373B})
    heading = issue.get("heading")
    headline = "이번 주말 뉴스레터"
    introduction = ""
    if heading:
        headline = re.sub(r"([\\`*_~|<>\[\]])", r"\\\1", " ".join(heading["title"].split()))
        intro = re.sub(r"([\\`*_~|<>\[\]])", r"\\\1", " ".join(heading["introduction"].split()))
        introduction = f"{intro}\n"
    return {
        "username": "SuJung Moon",
        "content": (f"**{issue['title']} | {headline}**\n{introduction}"
                    f"영화 {issue['movies']}편 · 서울 뮤지컬 {issue['musicals']}편\n"
                    f"*published by SuJung Moon*\n[뉴스레터 전체 보기](<{public_url}>)"),
        "allowed_mentions": {"parse": []},
        "attachments": attachments, "embeds": embeds,
    }


def post_issue(issue_dir, public_url, webhook, *, claim=True):
    issue = json.loads((issue_dir / "issue.json").read_text(encoding="utf-8"))
    issue_id = date.fromisoformat(issue["issue"]).isoformat()
    webhook_url = httpx.URL(webhook)
    if (
        webhook_url.scheme != "https" or webhook_url.host not in {"discord.com", "discordapp.com"}
        or not re.fullmatch(r"/api(?:/v\d+)?/webhooks/\d+/[\w.-]+", webhook_url.path)
        or webhook_url.username or webhook_url.password
    ):
        raise ValueError("DISCORD_WEBHOOK_URL must contain an official Discord webhook URL.")
    thread = webhook_url.params.get("thread_id")
    params = {"wait": "true"}
    if thread and thread.isdigit():
        params["thread_id"] = thread
    body = webhook_payload(issue, public_url)
    with httpx.Client(timeout=20) as client, ExitStack() as stack:
        for attempt in range(6):
            result = client.get(public_url)
            if result.is_success and issue["title"] in result.text:
                break
            if attempt < 5:
                time.sleep(4)
        else:
            raise RuntimeError("The edition is not visible on GitHub Pages yet.")
        files = []
        for entry in body["attachments"]:
            name = entry["filename"]
            index = entry["id"]
            path = issue_dir / name
            if not 0 < path.stat().st_size < 8_000_000:
                raise ValueError("Card file is missing or exceeds the upload budget.")
            files.append((f"files[{index}]", (name, stack.enter_context(path.open("rb")), "image/png")))
        try:
            target = client.get(webhook_url.copy_with(query=None))
        except httpx.RequestError:
            raise RuntimeError("Discord webhook is unreachable.") from None
        if not target.is_success:
            raise RuntimeError(f"Discord credential check failed (HTTP {target.status_code}).")
        guild = target.json().get("guild_id", "@me")
        if claim and not claim_issue(client, issue_id):
            return
        try:
            result = client.post(webhook_url.copy_with(query=None), params=params,
                                 data={"payload_json": json.dumps(body, ensure_ascii=False)}, files=files)
        except httpx.RequestError:
            raise RuntimeError("Discord delivery could not be confirmed. Inspect the channel before retrying.") from None
        if not result.is_success:
            raise RuntimeError(f"Discord delivery failed (HTTP {result.status_code}).")
        message = result.json()
        message_id = message.get("id")
        if not message_id:
            raise RuntimeError("Discord did not return a message ID.")
        print(f"Discord message: https://discord.com/channels/{guild}/{message['channel_id']}/{message_id}")
        expected = {entry["filename"] for entry in body["attachments"]}
        if not expected <= image_names(message):
            message_url = webhook_url.copy_with(path=f"{webhook_url.path}/messages/{message_id}", query=None)
            thread_params = {"thread_id": thread} if thread and thread.isdigit() else {}
            try:
                receipt = client.get(message_url, params=thread_params)
            except httpx.RequestError:
                raise RuntimeError("Could not confirm the card images. The message was already created.") from None
            if not receipt.is_success or not expected <= image_names(receipt.json()):
                raise RuntimeError("Could not confirm every card image. The message was already created.")
        print(f"Confirmed card images: {len(expected)}")


def main():
    load_dotenv(".env", override=False, interpolate=False)
    parser = argparse.ArgumentParser()
    parser.add_argument("issue", type=date.fromisoformat)
    parser.add_argument("--page-base", required=True)
    parser.add_argument("--docs", type=Path, default=Path("docs"))
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    issue = args.issue.isoformat()
    edition = args.docs / "editions" / issue
    public_url = f"{args.page_base.rstrip('/')}/editions/{issue}/"
    if args.preview:
        metadata = json.loads((edition / "issue.json").read_text(encoding="utf-8"))
        body = webhook_payload(metadata, public_url)
        for item in body["attachments"]:
            if not (edition / item["filename"]).is_file():
                raise SystemExit("A preview card is missing.")
        args.preview.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Discord preview: {len(body['attachments'])} cards, webhook calls: 0.")
        return
    webhook = os.getenv("DISCORD_WEBHOOK_URL")
    if not webhook:
        raise SystemExit("DISCORD_WEBHOOK_URL is required to publish cards.")
    post_issue(edition, public_url, webhook)


if __name__ == "__main__":
    main()
