# Development Guide

## Project Overview

This repository contains a single-player game and its solvers for Creative Experiment, a third-year undergraduate course.
Players rotate wiring tiles to restore power to city facilities and maximize their cumulative score within a fixed number of turns.
The competition Python API lets teams compare solver strategies on the same boards.

## Architecture and Directory Layout

| Directory | Role |
| --- | --- |
| `src/game_solver/` | Public Python API, official game engine, competition tooling, and player interfaces |
| `cpp/` | C++ and pybind11 native extension |
| `solvers/` | Solver files that participants pass to the CLI |
| `docs/` | Assignment requirements, architecture, course handouts, and submission documents |
| `kit/` | Reference implementation provided by the instructors. Keep it until the project's competition infrastructure is ready |

The repository root is the uv project. Participant solvers and the competition CLI use the game's Python API directly. See the [architecture overview](docs/architecture.md).

## Setup and Commands

Use Python 3.13 and uv. Building the native extension requires a C++23 compiler. C++ checks require Make, clang-format, and clang-tidy. Pyright uses Node.js 24. See the [CI/CD workflow](.github/workflows/ci-cd.yaml) for tool versions.

Run these commands from the repository root.

```bash
bash scripts/ci.sh         # Set up, build, and check the project
bash scripts/ci.sh setup   # Install development dependencies and generate the C++ compilation database
bash scripts/ci.sh build   # Build the native extension
bash scripts/ci.sh test    # Run tests after setup and build
```

## Development Conventions

- **Dependencies and responsibilities.** Define game rules, state transitions, and scoring in `src/game_solver/`. Keep competition results independent of animation and network timing.
- **Public API.** Keep the public interface between the game and solvers in Python. Update the relevant specifications when game rules or public APIs change. After changing signatures exposed through pybind11, regenerate the type stubs with `bash scripts/generate-stub.sh`.
- **Code.** Follow the naming and style conventions of the code you edit. Declare types at public API and package boundaries. Keep changes focused on the task. Use comments to explain decisions or assumptions that are hard to infer from the code.
- **Package configuration.** Manage dependencies and build settings in the package that uses them. Update the corresponding lockfile when dependencies change. Define CI checks in `scripts/ci.sh`.
- **Verification.** After changing code or configuration, run `bash scripts/ci.sh`. For game and competition changes, verify reproducibility with the same seed and move sequence, solver interchangeability, and scoring as applicable. Report any checks you skipped and why.
- **Course requirements.** Make sure the team can explain its game design choices and each solver's strategy in its own words.

## References

- [Assignment requirements](docs/requirements.md) and [course handout supplements](docs/handouts/supplements.md) record the assignment constraints and instructor clarifications.
- The [architecture overview](docs/architecture.md) describes the project structure.
- The [draft game design](docs/design/game_design_draft.md) describes the rules and example solver strategies.
- See the [root README](README.md) for player and solver instructions.
