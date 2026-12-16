from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, cast

import typer
from fasthep_carpenter.branch_report import (
    EnrichedReport,
    branch_report,
    report_to_dict,
)
from fasthep_toolbench.display.console import DisplayFormats, display
from fasthep_toolbench.jsonio import strict_json_text
from hepflow.workflow_fields import StageFields

FINDING_ORDER = ("missing", "unused", "passed_through", "derived", "unknown")


def branches_command(
    workflows: Annotated[
        list[Path],
        typer.Argument(
            exists=True,
            dir_okay=False,
            help="The producer workflow (for example the skim), then its consumers.",
        ),
    ],
    file: Annotated[
        str | None,
        typer.Option(
            "--file", help="Representative input file; default: the producer's first."
        ),
    ] = None,
    sets: Annotated[
        bool,
        typer.Option(
            "--sets", help="Also list the branches read and written per stage."
        ),
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print the report as JSON.")
    ] = False,
    display_format: Annotated[
        DisplayFormats,
        typer.Option("--display", "-d", help="Table format (not with --json)."),
    ] = DisplayFormats.TABLE,
) -> None:
    """List the ROOT branches per stage and check consumers against the producer.

    The first workflow writes files, the others read them. Nothing is run: the workflows are compiled
    and compared, and the schema and sizes come from one input file. Exit code 1 when a consumer
    requires a branch the producer does not write.
    """
    if len(workflows) < 2:
        msg = "give the producer workflow and at least one consumer"
        raise typer.BadParameter(msg)
    try:
        enriched = branch_report(workflows[0], workflows[1:], file=file)
    except (ValueError, KeyError) as exc:
        # UnmatchedHandoffError, an invalid workflow, an unreadable file or a missing tree.
        typer.echo(f"error: {exc.args[0] if exc.args else exc}", err=True)
        raise typer.Exit(2) from exc
    if json_output:
        typer.echo(
            strict_json_text(report_to_dict(enriched), who="branch report", indent=2)
        )
    else:
        _print_tables(enriched, display_format, sets=sets)
    if any(f.kind == "missing" for f in enriched.report.findings):
        raise typer.Exit(1)


def _print_tables(
    enriched: EnrichedReport, display_format: DisplayFormats, *, sets: bool
) -> None:
    report = enriched.report
    typer.echo(
        f"Input {enriched.input_file} (tree {enriched.tree}): {len(enriched.schema)} branches, "
        f"{len(enriched.available)} neither read nor written"
    )
    stages = [report.producer, *report.consumers]
    summary = [row for stage in stages for row in _stage_summary(stage)]
    display(
        cast(Any, summary),
        "Branches per stage",
        ["Workflow", "Reads", "Writes"],
        display_format,
    )
    if sets:
        for stage in stages:
            display(
                cast(Any, _stage_rows(stage)),
                f"Branch sets: {stage.workflow}",
                ["Direction", "Branch"],
                display_format,
            )
    for kind in FINDING_ORDER:
        rows = [
            (
                f.field,
                f.producer_output or "",
                f.consumer or "",
                f.source or "",
                f.detail or "",
            )
            for f in report.findings
            if f.kind == kind
        ]
        if rows:
            display(
                cast(Any, rows),
                f"{kind} ({len(rows)})",
                ["Branch", "Producer output", "Consumer", "Source", "Detail"],
                display_format,
            )
    typer.echo(_storage_line(enriched))


def _stage_summary(stage: StageFields) -> list[tuple[str, int, int]]:
    reads = sum(len(s.required) + len(s.wildcards) for s in stage.sources)
    writes = sum(len(w.produced) + len(w.unknown) for w in stage.writers)
    return [(stage.workflow, reads, writes)]


def _stage_rows(stage: StageFields) -> list[tuple[str, str]]:
    rows = [
        ("reads", name)
        for s in stage.sources
        for name in sorted(s.required | s.wildcards)
    ]
    rows += [
        ("writes", n) for w in stage.writers for n in sorted(w.produced | w.unknown)
    ]
    return rows


def _storage_line(enriched: EnrichedReport) -> str:
    megabytes = enriched.unused_bytes / 1e6
    line = f"Unused branches take {megabytes:.2f} MB (compressed) in the input file"
    if enriched.unmeasured_unused:
        line += f"; not measurable: {', '.join(enriched.unmeasured_unused)}"
    return line
