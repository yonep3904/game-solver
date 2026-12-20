# Agent Guide

## Project Overview

This repository contains a single-player wiring puzzle and its solvers for Creative Experiment 2026, a third-year undergraduate course. Players rotate wiring tiles to restore power to city facilities and maximize their cumulative score within a fixed number of turns. The competition uses a Python API so teams can compare solver strategies on the same boards.

## Choose Documentation by Role

The repository is used by competition participants, game creators and competition organizers, and instructors. Follow the documentation relevant to the task and the user's role.

### Competition Participants

For developing, testing, and submitting a solver, use these documents:

- [Rulebook](docs/player/rulebook.md) — game rules, scoring, competition regulations, and submission instructions.
- [Python API](docs/player/python-api.md) — public types, engine methods, and examples of solver implementation.
- [Commands](docs/player/commands.md) — GUI play, solver visualization, and local matches.

Use [solvers/template.py](solvers/template.py) as the starting point for a solver. The `solvers/` directory is provided for participant solver development. Use the public Python API and follow the competition regulations. The coding conventions for game creators apply when maintaining the game or competition infrastructure.

### Game Creators and Competition Organizers

Before modifying the game's implementation, read the relevant documents:

| Task | Documentation |
| --- | --- |
| Assignment constraints, deliverables, and evaluation | [Assignment requirements](docs/requirements.md) |
| Repository structure and component responsibilities | [Architecture](docs/architecture.md) |
| Coding, native extensions, and verification | [Coding conventions](docs/development/coding-conventions.md) |
| Game rules and scoring | [Game design](docs/design/game.md), [Rulebook](docs/player/rulebook.md) |
| Competition, time limits, ranking, and operations | [Competition design](docs/design/competition.md), [Rulebook](docs/player/rulebook.md) |
| Public Python API | [Python API](docs/player/python-api.md) |
| Board generation | [Board generation design](docs/design/board-generation.md) |
| Built-in solver strategies | [Solver design](docs/design/solvers.md) |
| GUI and solver visualization | [GUI design](docs/design/gui.md) |
| Browser version | [Web design](docs/design/web.md), [Web development guide](web/AGENTS.md), [Web README](web/README.md) |
| Introduction video | [Video requirements](docs/design/video.md), [Video README](video/README.md) |

Follow the coding conventions for changes to code and configuration. Maintain consistency between the official implementation, public specifications, and design documents. Update the relevant documentation when behavior or APIs change.

Board generation and built-in solver strategies are still being refined. Use the current implementation and design documents when making changes, and base performance claims on measured results.

### Instructors and Evaluators

- [README](README.md) — project overview and how to run the game and solvers.
- [Assignment requirements](docs/requirements.md) — summary of the assignment, deliverables, and evaluation criteria.
- [Design documents](docs/design/) — game design, strategy hypotheses, solver implementations, and validation.
- [Submission documents](docs/submission/) — materials prepared for submission.
- [Course handouts and clarifications](docs/handouts/) — original requirements and instructor clarifications.

## Development Environment and Commands

These instructions apply when maintaining the game and competition infrastructure.

The repository root is the uv project. Use Python 3.13 and uv. Building the native extension requires a C++23 compiler. C++ checks require Make, clang-format, and clang-tidy. Pyright uses Node.js 24.

Run these commands from the repository root.

```bash
bash scripts/ci.sh         # Set up, build, and check the project
bash scripts/ci.sh setup   # Install development dependencies and generate the C++ compilation database
bash scripts/ci.sh build   # Build the native extension
bash scripts/ci.sh test    # Run tests after setup and build
```

Run `bash scripts/generate-stub.sh` after changing signatures exposed through pybind11.

The browser version is a separate Node.js and pnpm project. Run `bash web/scripts/ci.sh` to check Web changes. Follow [web/AGENTS.md](web/AGENTS.md) for instructions specific to that project.

The introduction video is a separate Remotion, React, TypeScript, and pnpm project in `video/`. Video components are in `video/src/`, static assets in `video/public/`, and development scripts in `video/scripts/`. Run `bash video/scripts/ci.sh` to check video changes. To install the Remotion agent skills locally, run `pnpm -C video run skills:install`.

See the [CI/CD workflow](.github/workflows/ci-cd.yaml) for tool versions and the checks used in continuous integration.

## Verification

After modifying game code or configuration, run the appropriate CI script. For game and competition changes, verify seed reproducibility, solver interchangeability, state transitions, and scoring as applicable. For native acceleration, compare the behavior with the existing Python implementation. Record which checks ran and the reason for any skipped checks.

## AI-assisted Development

The course permits the use of generative AI. Game creators must be able to explain their design choices, how the game creates differences in score between strategies, and why their solvers perform well in their own words.

When developing or reviewing a design, help the team understand the algorithms, assumptions, and measured results. Document important design decisions and evaluate hypotheses using actual game situations and match results.

Refer to the [assignment requirements](docs/requirements.md) and [instructor clarifications](docs/handouts/supplements.md) for course-specific constraints.
