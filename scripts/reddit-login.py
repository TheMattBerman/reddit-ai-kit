#!/usr/bin/env python3
"""One-time Reddit login for the Playwright posting adapter.

Opens a real (visible) Chromium using a persistent profile directory, navigates
to the Reddit login page, and waits for YOU to log in by hand. Your session is
saved into the profile dir so the autopilot can reuse it. You type your own
credentials; this script never sees them.

Usage:
  pip install playwright && playwright install chromium
  export KIT_REDDIT_PROFILE_DIR="$HOME/.config/reddit-ai-kit/profile"   # optional
  python3 scripts/reddit-login.py
"""
import os
import sys
from pathlib import Path


def main():
    profile = os.environ.get("KIT_REDDIT_PROFILE_DIR") or str(
        Path.home() / ".config" / "reddit-ai-kit" / "profile")
    Path(profile).mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError:
        print("Playwright is not installed. Run:\n"
              "  pip install playwright && playwright install chromium\n"
              "then re-run this script.", file=sys.stderr)
        return 2

    print(f"Profile dir: {profile}")
    print("A browser window will open. Log into your real Reddit account, then")
    print("come back here and press Enter to save the session.\n")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(profile, headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.reddit.com/login")
        try:
            input("Press Enter here once you are logged in... ")
        except EOFError:
            print("\nNo interactive input available. Run this in your own terminal "
                  "(not through an automated tool), so you can log in and press Enter.",
                  file=sys.stderr)
            ctx.close()
            return 2
        # best-effort check: look for a logged-in signal
        try:
            page.goto("https://www.reddit.com/", wait_until="domcontentloaded", timeout=15000)
            html = page.content().lower()
            looks_in = ("logout" in html or "my profile" in html or "/user/" in html
                        or "expand user menu" in html)
            print("Session saved." + ("" if looks_in else
                  " (Could not confirm a logged-in signal. If posting fails, "
                  "re-run and make sure you are actually logged in.)"))
        except Exception:
            print("Session saved (login state not verified).")
        ctx.close()
    print(f"\nDone. The autopilot will use KIT_REDDIT_PROFILE_DIR={profile}")
    print("Keep that env var set when you run the posting steps.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
