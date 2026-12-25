# Thunder Dragon for VS Code

Language support for **Thunder Dragon (TD)**, a cultivation-themed teaching language. The extension bundles the complete Thunder Dragon interpreter, so you only need Python 3.8 or newer.

## Features

- **Syntax highlighting** for `.tdr` files.
- **Run with F5** (or the ▶ button in the editor title). The program runs in a terminal where you can type input; the terminal waits for Enter when the program ends, like Dev-C++.
- **Run tribulations with F7**: runs every `tribulation` in the file with boundary-first generated inputs and prints the report.
- **Live error checking** as you type. In the foundation realm each error also has a *mentor* line that explains it in beginner terms.
- **Quick fixes**: change `seal` to `flow`, remove a semicolon, or explain any error code.
- **Hovers** on keywords show the conventional equivalent (for example, `sense` is like `if`) and the realm that unlocks it.
- **Snippets**: `realm`, `sense`, `cultivate`, `circulate`, `art`, `divine`, `fate`, `grade`, `clan`, `descends`, `forge`, `pill`, `tribulation`, `oath`, `seclude` and more (type the prefix and press Tab).
- **Meditation Chamber**: an interactive prompt (Command Palette → *Thunder Dragon: Open Meditation Chamber*).

## Realms

| Realm | Unlocks |
|---|---|
| `foundation` | variables, input/output, sense, cultivate, circulate, arts, lists, `refine ... otherwise` |
| `qi_gathering` | Fate, Boon/Bane, seize, divine, grade, Ledger, Set, Array, tuples, domains, seclude, deviate |
| `bone_tempering` | clans, forge, inheritance (descends, surpass, ancestor), formless, scriptures, access levels, generics |
| `profound_heaven` | pills, contracts (oath, vow, heart), tribulations, the flow arrow `~>`, art values |

A file with no `realm` line uses `profound_heaven`, so every feature is available. `nine_heavens` is reserved.

## Commands

| Command | Key |
|---|---|
| Thunder Dragon: Run Program | F5 or Ctrl+F5 |
| Thunder Dragon: Run Tribulations | F7 |
| Thunder Dragon: Check Program for Errors | F6 |
| Thunder Dragon: Open Meditation Chamber | — |
| Thunder Dragon: New Program | — |
| Thunder Dragon: Show Keyword Reference | — |

## Settings

- `thunderDragon.pythonPath`: path to Python if it is not detected automatically.
- `thunderDragon.checkWhileTyping`: check while typing (default on).
- `thunderDragon.pauseAfterRun`: keep the run terminal open until Enter (default on).
- `thunderDragon.useBundledInterpreter`: turn off to use a `td` command installed with pip.
