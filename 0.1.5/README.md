# Thunder Dragon: the full language

This is a working implementation of **Thunder Dragon (TD)** with all four open realms of the specification: `foundation`, `qi_gathering`, `bone_tempering` and `profound_heaven`. It contains:

| Folder / file | What it is |
|---|---|
| `interpreter/td/` | The `td` interpreter, written in Python (lexer → parser → static checker → tree-walking interpreter, plus the tribulation runner) |
| `vscode-extension/` | Source of the VS Code extension (syntax highlighting, Run with F5, Tribulate with F7, live errors, quick fixes, hovers, snippets, Meditation Chamber) |
| `thunder-dragon-0.2.0.vsix` | The packaged extension, ready to install |
| `examples/` | Foundation programs; `examples/mistakes/` shows the mentor error messages |
| `examples/realms/` | The specification's sample programs (`storehouse.tdr`, `vault.tdr`, `furnace.tdr`) and `showcase.tdr`, which absorbs the domain in `sect/ranks.tdr` |
| `tests/` | 87 automated tests (run with `python -m pytest tests`) |
| `pyproject.toml` | Lets you install the `td` command with pip |
| `build_extension.py` | Rebuilds the `.vsix` after you change the interpreter |

---

## 1. Setting up (Windows, macOS or Linux)

### Step 1: Install Python 3.8 or newer
Download it from <https://www.python.org/downloads/>. **On Windows, tick "Add Python to PATH"** in the installer. Check it in a terminal:
```
python --version
```

### Step 2: Install the VS Code extension
1. Open VS Code and go to the **Extensions** view (Ctrl+Shift+X).
2. Click the **⋯** menu (top right of the Extensions panel) → **Install from VSIX...**
3. Choose `thunder-dragon-0.2.0.vsix`. If version 0.1.0 is installed, this replaces it.

The extension already contains the interpreter, so nothing else is needed.

### Step 3: Write and run a program
1. Open a folder, then open `examples/realms/storehouse.tdr` (or create your own `.tdr` file).
2. Press **F5**. The program runs in a terminal; type the input there. When it ends, press Enter to close it, like Dev-C++.
3. Open `examples/realms/furnace.tdr` and press **F7** to run its tribulations.

Errors are underlined while you type. Press **Ctrl+.** on an underline for quick fixes and "Explain TD-xxxx".

If VS Code cannot find Python, open Settings, search for `thunderDragon.pythonPath`, and enter the full path to `python.exe`.

### Optional: the `td` command in any terminal
```
pip install .
td run examples/realms/vault.tdr
```
Without installing, run `python -m td ...` with the `interpreter` folder on `PYTHONPATH`.

---

## 2. The `td` commands

| Command | What it does |
|---|---|
| `td run file.tdr [args...]` | Check the program, then run it (`cosmos.args` holds the extra arguments) |
| `td tribulate file.tdr [--seed N] [--only "name"]` | Run the file's tribulations: boundary strikes first, then 100 random strikes per tribulation |
| `td check file.tdr` | Report errors and warnings without running |
| `td meditate [--realm foundation]` | Open the **Meditation Chamber**: type statements and see results immediately |
| `td explain TD-E117` | Explain an error code |
| `td keywords [--realm qi_gathering]` | List keywords with their realm and conventional equivalent |
| `td new my_program` | Create a starter program `my_program.tdr` |

Exit codes: 0 = success, 1 = qi deviation (run-time error) or a fallen tribulation, 2 = compile errors.

---

## 3. What each realm adds

A file chooses its realm on the first line (`realm foundation`). With no realm line, the file uses `profound_heaven`, so every feature is available. `nine_heavens` is reserved and reports "This realm has not yet opened."

| Realm | Adds |
|---|---|
| **foundation** | `awaken`, `dao`/`seal`/`flow`, Int Real Bool Rune Scroll and `List<T>`, `proclaim`/`inquire`, `sense`/`otherwise`, `cultivate`, `circulate ... through`, `breakthrough`/`persist`, arts with defaults and named arguments, `refine text into Int otherwise 0`. Mentor lines explain every error. |
| **qi_gathering** | `Fate<T, E>`, `Boon`/`Bane`, `Flaw`, `seize`, `otherwise` as a fallback for any Fate or optional, `divine` pattern matching (literals, ranges, variants, `wu`, `_`, bindings) with exhaustiveness checks, `grade` (enums with or without payloads), `Ledger<K, V>`, `Set<T>`, `Array<T>`, tuples, optionals `T?` with `wu` and `?.`, `deviate`, `seclude` (automatic release), `domain`/`absorb` (user domains and `std.math`, `std.random`, `std.time`, `std.files`) |
| **bone_tempering** | `clan` with `seal`/`flow` fields, `origin` (or the default origin), `forge`, `self`, access levels `outer`/`inner`/`secret`, `ancestral` (static) fields and arts, `descends`, `surpass`, `ancestor`, `formless` clans and arts, `scripture`/`comprehends`, generic clans and arts with scripture bounds |
| **profound_heaven** | `pill` refinement types proven at compile time by constant evaluation and interval analysis, or checked with `refine`; contracts (`oath`, `vow` with `outcome` and `former(...)`, clan `heart`); `tribulation ... for` with `withstand`; the flow arrow `~>`; art values and anonymous arts (`art (n: Int) => n * 2`) with `filter`, `map`, `any`, `all`, `count` |

**Proven or refined, never assumed.** A value enters a pill type only when the checker proves the rule (for example, `Quantity + Batch` is at least 1) or when `refine` checks it at run time and gives a `Fate`.

---

## 4. Error codes

`TD-S…` syntax · `TD-R…` realm · `TD-E…` static errors · `TD-W…` warnings · `TD-D…` run-time deviations (D207 oath, D208 vow, D209 heart broken). Run `td explain <code>` for any of them.

## 5. Differences from the full specification

- Memory is managed by Python's runtime. The Steward collector described in the specification is a design for a later, standalone runtime.
- Interval analysis covers literals, `dao` constants, pill bounds, `+ - * / %` and `.abs()`. It does not narrow types from `sense` conditions, so a value checked with `sense (n >= 0)` still needs `refine` to become a pill.
- Pills over `Scroll`, `Rune` and `Bool`, and pills whose rules use more than simple comparisons of `it`, are checked with `refine` (literal constants are still proven by evaluating the rule).
- Tribulations stop at the first strike that falls and report it; `--seed` changes the random strikes.
- `inquire` echoes piped input so that transcripts read naturally. If the input ends and the program keeps asking, it stops with TD-D211 instead of looping forever.

## 6. Developing

```
python -m pytest tests          # run the tests
python build_extension.py       # copy the interpreter into the extension and rebuild the .vsix (needs Node.js)
```
