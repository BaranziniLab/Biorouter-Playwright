"""Entry point: exec into Microsoft's official @playwright/mcp server via npx."""
import os
import shutil
import sys


NPX_PACKAGE = "@playwright/mcp@latest"


def main() -> None:
    npx = shutil.which("npx")
    if not npx:
        sys.stderr.write(
            "playwrightagent: 'npx' not found on PATH. Install Node.js "
            "(https://nodejs.org) and retry.\n"
        )
        sys.exit(1)

    args = [npx, "-y", NPX_PACKAGE, *sys.argv[1:]]
    os.execvp(npx, args)


if __name__ == "__main__":
    main()
