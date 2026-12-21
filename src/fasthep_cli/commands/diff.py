from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Annotated, Any

import typer
from hepflow.api import (
    DiffKind,
    DiffSection,
    PlanDiffEntry,
    PlanDiffError,
    PlanDiffReport,
    diff_plan_files,
    resolve_plan_input,
)


def _selected_sections(
    section: list[DiffSection], ignore: list[DiffSection]
) -> tuple[tuple[DiffSection, ...], tuple[DiffSection, ...]]:
    """Return ``(included, ignored)`` in public order, deduplicated."""
    included = set(section) or set(DiffSection)
    ignored = set(ignore)
    if not included - ignored:
        message = "no sections selected: --ignore removes every --section"
        raise typer.BadParameter(message)
    return (
        tuple(s for s in DiffSection if s in included),
        tuple(s for s in DiffSection if s in ignored),
    )


def _exit_code(report: PlanDiffReport, *, strict: bool) -> int:
    satisfied = report.equal if strict else report.semantically_equal
    return 0 if satisfied else 1


def _scope_line(
    section: list[DiffSection],
    ignore: list[DiffSection],
    included: tuple[DiffSection, ...],
    ignored: tuple[DiffSection, ...],
) -> str | None:
    """Name the narrowed scope; ``None`` when every section is compared."""
    if not section and not ignore:
        return None
    if section:
        names = [s.value for s in included if s not in ignored]
        return f"Scope: {', '.join(names)}"
    return f"Scope: all sections except {', '.join(s.value for s in ignored)}"


def _escape_controls(text: str) -> str:
    """Show control characters (except tab and newline) as escapes, so values cannot drive the terminal."""
    return "".join(
        c.encode("unicode_escape").decode("ascii")
        if c not in "\t\n" and unicodedata.category(c) == "Cc"
        else c
        for c in text
    )


def _summary(report: PlanDiffReport, *, strict: bool) -> str:
    if report.equal:
        return "Plans equal."
    counts = report.counts()["sections"]
    if not strict and report.semantically_equal:
        return (
            f"Plans equal except provenance ({counts[DiffSection.PROVENANCE.value]})."
        )
    parts = [f"{s.value}={counts[s.value]}" for s in DiffSection if counts[s.value]]
    return f"Plans differ: {', '.join(parts)}."


def _format_value(value: object) -> list[str]:
    """Lines for one value: JSON for scalars, indented blocks for text and structures."""
    if isinstance(value, str) and "\n" in value:
        return value.split("\n")
    if isinstance(value, dict | list):
        return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False).split(
            "\n"
        )
    return [json.dumps(value, ensure_ascii=False)]


def _label_suffix(display: dict[str, Any]) -> str:
    return "" if display["label"] == "relative" else f" ({display['label']})"


def _value_lines(
    label: str, value: object, display: dict[str, Any] | None
) -> list[str]:
    if display is not None:
        shown = json.dumps(display["value"], ensure_ascii=False)
        return [f"    {label}: {shown}{_label_suffix(display)}"]
    lines = _format_value(value)
    if len(lines) == 1:
        return [f"    {label}: {lines[0]}"]
    return [f"    {label}:", *(f"      {line}" for line in lines)]


def _moved_pair(entry: PlanDiffEntry) -> tuple[str, str]:
    """The paths a moved input went from and to: the first field whose display changed."""
    old_display, new_display = entry.old_display or {}, entry.new_display or {}
    for field in ("resolved", "declared"):
        old_shown, new_shown = old_display.get(field), new_display.get(field)
        if old_shown and new_shown and old_shown != new_shown:
            return (
                f"{old_shown['value']}{_label_suffix(old_shown)}",
                f"{new_shown['value']}{_label_suffix(new_shown)}",
            )
    old_row = entry.old if isinstance(entry.old, dict) else {}
    new_row = entry.new if isinstance(entry.new, dict) else {}
    key = "resolved" if "resolved" in old_row else "declared"
    return str(old_row.get(key, "")), str(new_row.get(key, ""))


def _entry_lines(entry: PlanDiffEntry) -> list[str]:
    head = f"  {entry.kind.value}  {entry.rendered_location}"
    if entry.fallback:
        head += " [fallback alignment]"
    lines = [head]
    if entry.kind is DiffKind.MOVED:
        old_path, new_path = _moved_pair(entry)
        return [*lines, f"    from: {old_path}", f"    to: {new_path}"]
    # Equal displays (a pure relocation) would print identical lines: show the raw values.
    old_display, new_display = entry.old_display, entry.new_display
    if old_display is not None and old_display == new_display:
        old_display = new_display = None
    if entry.old_present and entry.kind is not DiffKind.ADDED:
        lines += _value_lines("old", entry.old, old_display)
    if entry.new_present and entry.kind is not DiffKind.REMOVED:
        lines += _value_lines("new", entry.new, new_display)
    return lines


def _render_report(
    report: PlanDiffReport, *, strict: bool, scope_line: str | None = None
) -> str:
    lines = [_summary(report, strict=strict)]
    if scope_line:
        lines.append(scope_line)
    for section in DiffSection:
        entries = [e for e in report.entries if e.section is section]
        if not entries:
            continue
        lines.append(f"[{section.value}]")
        for entry in entries:
            lines.extend(_entry_lines(entry))
    return _escape_controls("\n".join(lines))


def _error_details(error: PlanDiffError) -> dict[str, Any]:
    path = getattr(error, "path", None)
    candidates = getattr(error, "candidates", None)
    return {
        "code": error.code,
        "message": str(error),
        "path": None if path is None else str(path),
        "candidates": (
            None
            if candidates is None
            else [{"name": name, "path": str(plan)} for name, plan in candidates]
        ),
    }


def _envelope(
    *,
    old: str,
    new: str,
    resolved: dict[str, str | None],
    included: tuple[DiffSection, ...],
    ignored: tuple[DiffSection, ...],
    strict: bool,
    exit_code: int,
    report: PlanDiffReport | None,
    error: PlanDiffError | None,
) -> dict[str, Any]:
    status = {0: "equal", 1: "different"}.get(exit_code, "error")
    return {
        "cli_schema_version": 1,
        "command": "diff",
        "inputs": {"old": old, "new": new},
        "resolved": resolved,
        "scope": {
            "include": [s.value for s in included],
            "ignore": [s.value for s in ignored],
        },
        "policy": "strict" if strict else "semantic",
        "status": status,
        "exit_code": exit_code,
        "report": None if report is None else report.to_dict(),
        "error": None if error is None else _error_details(error),
    }


def diff_command(
    old: Annotated[
        str,
        typer.Argument(
            metavar="OLD",
            help="Plan file, build directory or compile/ directory.",
        ),
    ],
    new: Annotated[
        str,
        typer.Argument(
            metavar="NEW",
            help="Plan file, build directory or compile/ directory.",
        ),
    ],
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Exit 1 for any difference, including provenance (default: ignore provenance).",
        ),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option(
            "--json", help="Print one versioned JSON document instead of text."
        ),
    ] = False,
    section: Annotated[
        list[DiffSection] | None,
        typer.Option("--section", help="Only compare this section; repeatable."),
    ] = None,
    ignore: Annotated[
        list[DiffSection] | None,
        typer.Option(
            "--ignore", help="Leave this section out (wins over --strict); repeatable."
        ),
    ] = None,
) -> None:
    """Compare two compiled plans and report what changed.

    Provenance (recorded origin and derivation history, such as moved files) is reported
    separately from the analysis: by default plans that differ only in provenance count as equal.
    OLD and NEW may be plan files, build directories or compile/ directories.

    Exit status: 0 equal under the selected sections and policy, 1 differences count under
    that policy, 2 invalid input, unreadable plan, ambiguous directory or comparison failure.

    The model (sections, matching, moves, schema) is documented in fasthep-flow:
    docs/reference/plan-diff.md.
    """
    included, ignored = _selected_sections(section or [], ignore or [])
    resolved: dict[str, str | None] = {"old": None, "new": None}

    def document(
        code: int, report: PlanDiffReport | None, error: PlanDiffError | None
    ) -> str:
        envelope = _envelope(
            old=old,
            new=new,
            resolved=resolved,
            included=included,
            ignored=ignored,
            strict=strict,
            exit_code=code,
            report=report,
            error=error,
        )
        return json.dumps(envelope, indent=2, sort_keys=True)

    try:
        old_plan = resolve_plan_input(Path(old))
        resolved["old"] = str(old_plan)
        new_plan = resolve_plan_input(Path(new))
        resolved["new"] = str(new_plan)
        report = diff_plan_files(old_plan, new_plan)
    except Exception as exc:
        error = (
            exc
            if isinstance(exc, PlanDiffError)
            else PlanDiffError(f"{type(exc).__name__}: {exc}")
        )
        if json_output:
            typer.echo(document(2, None, error))
        else:
            typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=2) from error
    if section or ignore:
        report = report.scoped(include=included, ignore=ignored)
    code = _exit_code(report, strict=strict)
    if json_output:
        typer.echo(document(code, report, None))
    else:
        scope_line = _scope_line(section or [], ignore or [], included, ignored)
        typer.echo(_render_report(report, strict=strict, scope_line=scope_line))
        for warning in report.warnings:
            typer.echo(_escape_controls(f"warning: {warning.message}"), err=True)
    if code:
        raise typer.Exit(code=code)
