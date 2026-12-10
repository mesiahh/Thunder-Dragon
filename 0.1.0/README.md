# Thunder Dragon: Foundation Realm Prototype

This is the first working implementation of **Thunder Dragon (TD)**. It contains:

| Folder / file | What it is |
|---|---|
| `interpreter/td/` | The `td` interpreter for the **Foundation realm**, written in Python (lexer → parser → checker → tree-walking interpreter) |
| `vscode-extension/` | Source of the VS Code extension (syntax highlighting, Run with F5, live errors, quick fixes, hovers, snippets, Meditation Chamber) |
| `thunder-dragon-0.1.0.vsix` | The packaged extension, ready to install |
| `examples/` | Sample programs; `examples/mistakes/` shows the mentor error messages |
| `tests/test_td.py` | 48 automated tests (run with `python -m pytest tests`) |
| `pyproject.toml` | Lets you install the `td` command with pip |
| `build_extension.py` | Rebuilds the `.vsix` after you change the interpreter |

It implements **Proposal A's goals** inside TD's single syntax: the `foundation` realm, mentor diagnostics, realm errors for higher-realm features, the Meditation Chamber (an interactive prompt), `td explain`, `td keywords` and `td new`.

---

## 1. Setting up (Windows, macOS or Linux)

### Step 1: Install Python 3.8 or newer
Download it from <https://www.python.org/downloads/>. **On Windows, tick "Add Python to PATH"** in the installer.
Check it in a terminal:
```
python --version
```

### Step 2: Install the VS Code extension
1. Open VS Code.
2. Go to the **Extensions** view (Ctrl+Shift+X).
3. Click the **⋯** menu (top right of the Extensions panel) → **Install from VSIX...**
4. Choose `thunder-dragon-0.1.0.vsix`.

The extension already contains the interpreter, so nothing else is needed.

### Step 3: Write and run a program
1. Create a file called `hello.tdr` (or run **Thunder Dragon: New Foundation Program** from the Command Palette, Ctrl+Shift+P).
2. Type:
   ```
   realm foundation

   awaken {
       proclaim("Hello, World!")
   }
   ```
3. Press **F5** (or the ▶ button at the top right of the editor). The program runs in a terminal. Type any input there. When it ends, press Enter to close it, just like Dev-C++.

Errors are underlined while you type. Hover over an underline to see the **mentor** explanation; press **Ctrl+.** for quick fixes such as "Change 'seal' to 'flow'".

If VS Code says it cannot find Python, open Settings, search for `thunderDragon.pythonPath`, and enter the full path to `python.exe`.

### Optional: the `td` command in any terminal
From this folder:
```
pip install .
td run examples/hello.tdr
```
Without installing, you can also run `python -m td ...` with the `interpreter` folder on `PYTHONPATH`.

---

## 2. The `td` commands

| Command | What it does |
|---|---|
| `td run file.tdr` | Check the program, then run it |
| `td check file.tdr` | Report errors and warnings without running |
| `td meditate` | Open the **Meditation Chamber**: type statements and see results immediately |
| `td explain TD-E104` | Explain an error code in beginner terms |
| `td keywords` | List all keywords with their realm and conventional equivalent |
| `td new my_program` | Create a starter program `my_program.tdr` |

Exit codes: 0 = success, 1 = qi deviation (run-time error), 2 = compile errors.

---

## 3. What the Foundation realm supports

| Area | Supported |
|---|---|
| Structure | `realm foundation`, `awaken { }`, top-level `art` and `dao` |
| Values | `Int` (64-bit, overflow checked), `Real`, `Bool` (`yang`/`yin`), `Rune` (`'a'`), `Scroll` (text), `List<T>` |
| Bindings | `dao NAME: Type = ...`, `seal x = ...`, `flow x = ...`; assignment `=`, `+=`, `-=`, `*=`, `/=`, `%=` |
| Operators | `+ - * / % **`, `== != < > <= >=` (no chaining), `and or not`; `Int / Int` truncates like C |
| Text | Interpolation `"Total: {total}"`, `{{` `}}` for braces, escapes `\n \t \" \\` |
| Input/output | `proclaim(value)`, `inquire("prompt")`, `refine text into Int otherwise 0` |
| Control | `sense (...) { } otherwise sense (...) { } otherwise { }`, `cultivate (...) { }`, `circulate x through 1 to 10 by 2 { }`, `until`, `breakthrough`, `persist` |
| Arts | Typed parameters, defaults, named arguments, `-> Type`, `bestow`, single-expression `=>`, recursion |
| Methods | `Int`: `abs to_real to_scroll` · `Real`: `abs round floor ceil sqrt to_scroll` · `Scroll`: `size empty upper lower trim contains starts_with ends_with repeat split` · `List`: `size empty add insert remove_at contains index_of sum max min sort reverse clear join` · `Rune`: `upper lower is_digit is_letter to_scroll` |
| Checks | Static types, sealing, scopes, missing `bestow`, loop control, realm gates, naming warnings |
| Run time | Division by zero, index out of range, overflow and runaway recursion stop the program with a **qi deviation** |

Higher-realm features (clans, pills, `divine`, `Fate`, tribulations, and so on) are recognised and reported with **TD-R002**, which names the realm they belong to.

## 4. Error codes

`TD-S…` syntax · `TD-R…` realm · `TD-E…` static errors · `TD-W…` warnings · `TD-D…` run-time deviations. Run `td explain <code>` for any of them.

## 5. Differences from the full specification

- Only the Foundation realm is implemented; the other realms are planned in Section 10 of the specification.
- Memory is managed by Python's runtime. The Steward collector described in Section 5 is a design for a later, standalone runtime.
- A missing realm line is reported as an error (the specification's default realm, `profound_heaven`, is not implemented yet).
- `inquire` echoes piped input so that transcripts read naturally; in an interactive terminal it behaves normally.

## 6. Developing

```
python -m pytest tests          # run the 48 tests
python build_extension.py       # copy the interpreter into the extension and rebuild the .vsix (needs Node.js)
```
