"""Static files without collectstatic: every address carries the file's time.

A browser may keep a file that comes without a lifetime for hours. An edited script with the old
style sheet then breaks the page. The Docker build does the same with a hash in the name.
"""

from pathlib import Path

from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import StaticFilesStorage


class DatedStaticFilesStorage(StaticFilesStorage):
    def url(self, name):
        address, path = super().url(name), finders.find(name) if name else None
        return f"{address}?v={int(Path(path).stat().st_mtime)}" if path and Path(path).is_file() else address
