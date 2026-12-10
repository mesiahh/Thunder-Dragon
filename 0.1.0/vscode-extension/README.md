# Thunder Dragon for VS Code

Language support for **Thunder Dragon (TD)**, a cultivation-themed teaching language. This extension includes the **Foundation realm interpreter**, so you only need Python 3.8 or newer.

## Features

- **Syntax highlighting** for `.tdr` files.
- **Run with F5** (or the ▶ button in the editor title). The program runs in a terminal where you can type input; the terminal waits for Enter when the program ends, like Dev-C++.
- **Live error checking** as you type, with a *mentor* line that explains each error in beginner terms.
- **Quick fixes**: change `seal` to `flow`, remove a semicolon, add the realm line, or explain any error code.
- **Hovers** on keywords show the conventional equivalent (for example, `sense` is like `if`) and the keyword's realm.
- **Snippets**: type `realm`, `sense`, `senseo`, `cultivate`, `circulate`, `art`, `refine` and press Tab.
- **Meditation Chamber**: an interactive prompt (Command Palette → *Thunder Dragon: Open Meditation Chamber*).

## Commands

| Command | Key |
|---|---|
| Thunder Dragon: Run Program | F5 or Ctrl+F5 |
| Thunder Dragon: Check Program for Errors | F6 |
| Thunder Dragon: Open Meditation Chamber | — |
| Thunder Dragon: New Foundation Program | — |
| Thunder Dragon: Show Keyword Reference | — |

## Settings

- `thunderDragon.pythonPath`: path to Python if it is not detected automatically.
- `thunderDragon.checkWhileTyping`: check while typing (default on).
- `thunderDragon.pauseAfterRun`: keep the run terminal open until Enter (default on).
- `thunderDragon.useBundledInterpreter`: turn off to use a `td` command installed with pip.

## Scope

This prototype implements the **Foundation realm** of the Thunder Dragon specification. Features from higher realms (clans, pills, tribulations and so on) are recognised and reported with a realm error.
