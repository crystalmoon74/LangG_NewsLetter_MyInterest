import json
import os
import re
from pathlib import Path

import httpx


class Velog:
    """Opt-in publisher for an account whose normal Velog editor has been verified."""

    def __init__(self, username, storage_state, selectors, ledger):
        if not re.fullmatch(r"[\w-]+", username, re.ASCII):
            raise ValueError("Velog 사용자 이름이 올바르지 않습니다.")
        self.username = username
        self.storage_state = storage_state
        self.selectors = selectors
        self.ledger = Path(ledger)

    @classmethod
    def from_environment(cls, ledger):
        names = ("VELOG_USERNAME", "VELOG_STORAGE_STATE", "VELOG_EDITOR_SELECTORS")
        if os.getenv("VELOG_ENABLE") != "1" or not all(os.getenv(name) for name in names):
            return None
        selectors = json.loads(os.environ["VELOG_EDITOR_SELECTORS"])
        required = {"account", "title", "markdown", "open_publish", "public", "slug", "confirm"}
        if not all(isinstance(selectors.get(key), str) and selectors[key] for key in required):
            raise ValueError("Velog 편집기 셀렉터 검증이 필요합니다.")
        return cls(os.environ["VELOG_USERNAME"], json.loads(os.environ["VELOG_STORAGE_STATE"]),
                   selectors, ledger)

    def claim(self, issue):
        # A Git ref is an atomic, persistent claim even when the runner disappears mid-publish.
        tag = f"newsletter-attempt/{self.username}/{issue}"
        repo, token, sha = (os.getenv(name) for name in ("GITHUB_REPOSITORY", "GITHUB_TOKEN", "GITHUB_SHA"))
        if os.getenv("GITHUB_ACTIONS") == "true":
            if not all((repo, token, sha)):
                return False
            with httpx.Client(timeout=15) as client:
                response = client.post(f"https://api.github.com/repos/{repo}/git/refs",
                                       headers={"Authorization": f"Bearer {token}"},
                                       json={"ref": f"refs/tags/{tag}", "sha": sha})
                return response.status_code == 201
        path = self.ledger / self.username / issue
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as marker:
                marker.write("publish_attempted\n")
        except FileExistsError:
            return False
        return True

    def __call__(self, issue, title, markdown):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            return "held", "velog_playwright_not_installed"

        slug = f"weekend-newsletter-{issue}"
        url = f"https://velog.io/@{self.username}/{slug}"
        marker = f"발행호 {issue}"
        claimed = False
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                public = browser.new_context()
                page = public.new_page()
                existing = page.goto(url, wait_until="domcontentloaded", timeout=20000)
                if existing and existing.ok:
                    if marker in page.locator("body").inner_text(timeout=10000):
                        return "already_published", url
                    return "held", "velog_slug_occupied_or_lookup_unconfirmed"
                if not existing or existing.status != 404:
                    return "held", "velog_lookup_unconfirmed"
                editor = browser.new_context(storage_state=self.storage_state, locale="ko-KR")
                draft = editor.new_page()
                draft.goto("https://velog.io/write", wait_until="domcontentloaded", timeout=20000)
                if not draft.url.startswith("https://velog.io/write"):
                    return "held", "velog_login_required"
                select = lambda name: draft.locator(self.selectors[name])
                select("title").fill(title, timeout=10000)
                select("markdown").fill(markdown, timeout=10000)
                select("open_publish").click(timeout=10000)
                account = select("account").inner_text(timeout=10000).strip().lstrip("@")
                if account != self.username:
                    return "held", "velog_account_mismatch"
                select("public").click(timeout=10000)
                select("slug").fill(slug, timeout=10000)
                if select("slug").input_value(timeout=10000) != slug:
                    return "held", "velog_slug_mismatch"
                claimed = self.claim(issue)
                if not claimed:
                    return "held", "velog_claim_unavailable_or_already_attempted"
                select("confirm").click(timeout=10000)
                for _ in range(3):
                    response = page.goto(url, wait_until="domcontentloaded", timeout=15000)
                    if response and response.ok and marker in page.locator("body").inner_text(timeout=10000):
                        return "published", url
                return "unknown", "velog_public_url_unconfirmed"
        except (Error, httpx.RequestError, OSError):
            if claimed:
                return "unknown", "velog_publish_result_unconfirmed"
            return "held", "velog_editor_preflight_failed"
