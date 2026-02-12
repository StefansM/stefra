import os

import click

from stefra.cli.correlations import correlations
from stefra.cli.import_cmd import import_cmd
from stefra.cli.rides import rides
from stefra.cli.segments import segments
from stefra.cli.similar import similar
from stefra.cli.summary import calendar_cmd, heatmap_cmd, summary


def terminal_width() -> int | None:
    try:
        return os.get_terminal_size()[0]
    except OSError:
        return None


@click.group()
def main() -> None:
    """Stefra - Strava data viewer and analyzer."""
    pass


main.add_command(import_cmd, "import")
main.add_command(rides)
main.add_command(similar)
main.add_command(segments)
main.add_command(summary)
main.add_command(correlations)
main.add_command(calendar_cmd, "calendar")
main.add_command(heatmap_cmd, "heatmap")
