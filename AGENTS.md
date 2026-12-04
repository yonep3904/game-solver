# Development Guide

## Project Overview

This repository contains a single-player game and its solvers for Creative Experiment, a third-year undergraduate course.
Players rotate wiring tiles to restore power to city facilities and maximize their cumulative score within a fixed number of turns.
The competition Python API lets teams compare solver strategies on the same boards.
The browser demo uses the same game engine and adds power-flow animations and controls for desktop and mobile play.

## Architecture and Directory Layout

| Directory | Role |
| --- | --- |
| `game/` | Standalone competition package. The public Python API and internal implementation live in `src/game_solver/`, C++ and pybind11 code in `cpp/`, and solver files that participants pass to the CLI in `solvers/` |
| `server/` | FastAPI server exposing the game's Python API over HTTP/JSON. In development, it uses `../game` as a local dependency |
| `web/` | React, TypeScript, and Vite browser GUI that uses the HTTP API |
| `docs/` | Assignment requirements, architecture, course handouts, and submission documents |
| `kit/` | Reference implementation provided by the instructors. Keep it until the project's competition infrastructure is ready |

Dependencies flow from `web` to `server` to `game`. Participant solvers and the competition CLI use the game's Python API directly. See the [architecture overview](docs/architecture.md).

## Setup and Commands

Use Python 3.13 and uv. Building the native extension requires a C++23 compiler. C++ checks require Make, clang-format, and clang-tidy. Pyright and the frontend use Node.js 24, and frontend dependencies are managed with pnpm 11. See the [CI workflow](.github/workflows/ci.yaml) for tool versions.

Run these commands from the repository root.

```bash
bash scripts/ci.sh                   # Set up and check all packages
bash scripts/ci.sh game              # Set up and check game
bash scripts/ci.sh server typecheck  # Type-check server after setup
bash scripts/ci.sh web format        # Check formatting in web after setup
pnpm -C web dev                      # Start the frontend after installing dependencies
```

For setup alone, run `bash scripts/ci.sh <package> setup`. The `game` setup generates the C++ compilation database. Run `bash scripts/ci.sh game build` to build the native extension. Each package's `scripts/ci.sh` lists its available checks.

## Development Conventions

- **Dependencies and responsibilities.** Keep `game/` independently distributable and runnable. Define game rules, state transitions, and scoring in `game/`. Use `server/` for the HTTP interface and `web/` for interaction and presentation. Keep competition results independent of animation and network timing.
- **Public API.** Keep the public interface between the game and solvers in Python. Update the relevant specifications when game rules or public APIs change. After changing signatures exposed through pybind11, regenerate the type stubs with `bash game/scripts/generate-stub.sh`.
- **Code.** Follow the naming and style conventions of the code you edit. Declare types at public API and package boundaries. Keep changes focused on the task. Use comments to explain decisions or assumptions that are hard to infer from the code.
- **Package configuration.** Manage dependencies and build settings in the package that uses them. Update the corresponding lockfile when dependencies change. Define CI checks in the package's CI script.
- **Verification.** After changing code or configuration, run `bash scripts/ci.sh <package>` for the affected package. Check downstream packages when public APIs or dependencies change. For game and competition changes, verify reproducibility with the same seed and move sequence, solver interchangeability, and scoring as applicable. Report any checks you skipped and why.
- **Course requirements.** Make sure the team can explain its game design choices and each solver's strategy in its own words.

## References

- [Assignment requirements](docs/requirements.md) and [course handout supplements](docs/handouts/supplements.md) record the assignment constraints and instructor clarifications.
- The [architecture overview](docs/architecture.md) and [implementation design notes](docs/design/implementation-notes.md) describe the project structure and implementation options. Revisit technical details as prototypes and measurements inform the design.
- The [draft game design](game/docs/game_design_draft.md) describes the rules and example solver strategies.
- See the [game](game/README.md), [server](server/README.md), and [web](web/README.md) READMEs for package-specific guidance.
