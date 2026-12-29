"""Browser tests. A page with the calculator in 3D can take a while on a slow machine, so they wait longer than the usual 5 seconds."""

from contextlib import suppress

with suppress(ImportError):  # the unit tests run without Playwright
    from playwright.sync_api import expect

    expect.set_options(timeout=20_000)
