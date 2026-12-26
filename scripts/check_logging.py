"""Reject sensitive interpolation in the pinned SideSign authentication file."""
import re
import sys
from pathlib import Path


def check(source):
    allowed = {"statusCode", "errorCode", "encryptedToken.count", "app", "ttlDesc",
               "expiryDesc", "actionName", "HTTPStatusCodes.ok"}
    for num, line in enumerate(source.splitlines(), 1):
        if re.search(r"\b(?:print|debugLog|verboseLog)\(", line):
            if not re.fullmatch(r'\s*debugLog\("\[SideSign\] .*"\)', line):
                raise ValueError(f"unreviewed authentication log at line {num}")
            for field in re.findall(r"\\\(([^)]*)\)", line):
                if field not in allowed:
                    raise ValueError(f"unreviewed interpolation at line {num}")


if __name__ == "__main__":
    check(Path(sys.argv[1]).read_text())
