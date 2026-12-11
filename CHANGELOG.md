# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). This project uses
calendar versioning (`YYYY.MM.N`) rather than semantic versioning.

Release sections are generated from the commit messages (`git-cliff`, rules in
[FAST-HEP/.github](https://github.com/FAST-HEP/.github/blob/main/docs/commit-convention.md)) when a
release is prepared. Do not edit them by hand, and do not add entries under `## [Unreleased]`: it
stays empty.

## [Unreleased]

## [2026.12.1] - 2026-12-11

### Added

- **Breaking**: **diff**: Choose sections and exit policy for fasthep diff (2026-11-05)
- **diff**: Print every difference grouped by section (2026-11-05)
- **diff**: Emit a versioned JSON envelope and typed errors (2026-11-05)
- **run**: List derived dataset partitions (2026-11-17)
- **run**: Select a dataset with --dataset in per-dataset mode (2026-11-18)
- **run**: Report a binding or plan conflict as an error and name the run roots of a per-dataset run (2026-11-23)

### Changed

- **logo**: Let each command decide whether the logo is printed (2026-11-05)

### Fixed

- **diff**: Report unreadable plans as exit 2 and show what a relocation changed (2026-11-05)
- **run**: Report partition listing errors (2026-11-17)
- **testing**: Give the test source spec the kind the spec contract requires (2026-12-03)
- **tools**: Do not print the logo before tools run --json (2026-11-05)

## [2026.11.1] - 2026-11-02

### Added

- `fasthep render graph <build dir>` renders `graph/graph.d2` of a compile output directory to
  `graph/graph.svg`. The compile step skips this for large graphs (fasthep-render), and its warning
  names this command.

## [2026.10.2] - 2026-10-27

### Changed

- Depends on `fasthep-flow`, `fasthep-curator`, `fasthep-render`, and `fasthep-toolbench[display,http]`
  at `>=2026.10.1` (previously unpinned, except `fasthep-render` which was not a direct dependency
  at all), and on `typer >=0.27.0` (previously unpinned); older `typer` releases call a
  `click.utils.get_binary_stream` API that now raises a `DeprecationWarning` under strict
  `filterwarnings = ["error"]` test suites.

## [2026.10.1] - 2026-10-26

### Added

- Progress display for distributed execution updates.

### Changed

- Now depends on `fasthep-toolbench[display,http]` explicitly, since Toolbench is making `rich`,
  `httpx` and `tabulate` optional extras rather than hard dependencies.

## [2026.08.2] - 2026-08-25

### Added

- Partition selection for runtime commands.
- Simple progress reporting during command execution.
