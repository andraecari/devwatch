"""Entry point used by Claude Code hooks and the scheduler, so nothing needs pip installing.

    python3 /path/to/devwatch/collector/devwatch.py hook < payload.json
"""

from devwatch_collector.cli import main

if __name__ == "__main__":
    main()
