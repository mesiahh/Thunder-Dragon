<div align="center">

# ⚡ THUNDER DRAGON ⚡
### THE DAO OF REFINED COMPUTATION

**A proposed general-purpose · statically typed · multi-paradigm programming language**

<img src="assets/thunder-dragon-banner.gif" alt="Thunder Dragon — animated project banner" width="100%">

*“When uncertainty gathers like storm clouds, let every value face refinement; when promises are spoken, let them answer to the heavens.”*

**Refinement before Trust · Precision before Power · Mastery through Tribulation**

[Language Specification](docs/ThunderDragon-Specification.md) · [The Nine Mysteries](#ii--the-nine-mysteries) · [Code Showcase](#v--witness-the-heavenly-arts--thunder-dragon-transcension) · [Roadmap](#viii--the-path-to-ascension)

</div>

---

## I — The Heavenly Edict

> *A language is not made mighty by the commands it permits, but by the guarantees it seeks to uphold.*

**Thunder Dragon (TD)** is a proposed general-purpose, statically typed, multi-paradigm programming language. Its design explores a programming model in which refinement types, contracts, and boundary-focused testing are central ideas rather than afterthoughts.

Its cultivation-inspired vocabulary gives familiar programming concepts a shared identity:

- Values are refined before they are trusted.
- Preconditions and postconditions make expectations explicit.
- Invariants preserve the integrity of objects.
- Progressive language realms introduce concepts in deliberate stages.

Beneath the mythology is a recognizable language design: imperative execution, object-oriented structure, functional capabilities, and a type system intended to express stronger guarantees.

<details>
<summary><strong>At a glance — the design in brief</strong></summary>

| Attribute | Design |
|:---|:---|
| Name | Thunder Dragon (TD) |
| Category | Proposed general-purpose programming language |
| Typing | Statically typed |
| Paradigms | Imperative / procedural, object-oriented, functional, refinement and contracts |
| Design emphasis | Refinement, explicit contracts, boundary testing |
| Current state | Language specification; compiler and runtime not yet implemented |

</details>

## II — The Nine Mysteries

*Nine arts. Nine expressions of one principle: make the guarantees of a program visible.*

| The Heavenly Art | Technical counterpart | What it is designed to express |
|:---|:---|:---|
| 💊 **Pills** | Refinement Types | Types constrained by declared conditions, so values can be required to satisfy predicates. |
| ⚡ **Tribulations** | Automatic Boundary Testing | Generated test cases that challenge refinement rules, especially around their boundaries. |
| 📜 **Oaths** | Preconditions | Conditions that must hold before an operation proceeds. |
| 🤝 **Vows** | Postconditions | Conditions that a function promises to establish upon completion. |
| ❤️ **Hearts** | Class Invariants | Rules intended to preserve the valid internal state of an object. |
| 🌌 **Realms** | Progressive Language Levels | Staged learning levels that introduce capabilities progressively. |
| 🏯 **Clans** | Classes and Objects | Structures for encapsulation, inheritance, and polymorphism. |
| 🔮 **Divine** | Pattern Matching | Structured matching across possible values, with an emphasis on exhaustiveness. |
| 🐉 **The Steward** | Proposed Generational Garbage Collection | A designed automatic memory-management system intended to reclaim memory by generations. |

<sub>These are elements of the language design. Their presence in the specification does not imply that they have been implemented.</sub>

## III — The Four Great Dao

Thunder Dragon brings together four complementary programming paradigms. Each offers a different way to organize computation.

| Discipline | Programming paradigm | Design role |
|:---:|:---|:---|
| I | **Imperative / Procedural** | The foundation: statements, control flow, and functions. |
| II | **Object-Oriented** | The structure: classes, objects, encapsulation, inheritance, and polymorphism. |
| III | **Functional** | The expression: functional techniques as part of a multi-paradigm language. |
| IV | **Refinement and Contracts** | The guarantees: constrained values and explicit correctness conditions. |

The intent is not to force every problem into one style. It is to let a programmer choose the discipline suited to the task while keeping correctness concerns in view.

## IV — The Nine Heavens

*No disciple begins at the summit. Each realm establishes the foundation for the next.*

Thunder Dragon's proposed learning progression is divided into four Realms:

| Realm | Teachings introduced | Intended milestone |
|:---|:---|:---|
| **01 · Foundation** | Variables, input/output, conditions, loops, and functions | Write and understand fundamental programs. |
| **02 · Bone Tempering** | Clans, objects, inheritance, and polymorphism | Build programs with stronger structural organization. |
| **03 · Profound Heaven** | Functional programming, Pills, and contracts | Explore refinement and deeper correctness concepts. |
| **04 · Nine Heavens** | Proposed advanced language capabilities | Progress toward more sophisticated language concepts. |

The name *Nine Heavens* is the highest stage in the proposed progression; the current roadmap describes four named learning realms.

---

# V — Witness the Heavenly Arts — Thunder Dragon Transcension

*“Let the code bear witness. Two languages may express the same intention through different forms.”*

The following examples present the proposed Thunder Dragon syntax beside equivalent C code. The output is **expected output derived from the examples**, not the result of compiling or executing Thunder Dragon. No Thunder Dragon compiler or runtime is currently implemented.

## 1. The First Awakening — Hello World

<table>
<tr>
<th align="left">⚡ Thunder Dragon (proposed syntax)</th>
<th align="left">⚙️ C</th>
</tr>
<tr>
<td valign="top">

```text
realm foundation

awaken {
    proclaim("The dragon awakens.")
}
```

</td>
<td valign="top">

```c
#include <stdio.h>

int main(void) {
    printf("The dragon awakens.\n");
    return 0;
}
```

</td>
</tr>
</table>

**Expected output**

```text
The dragon awakens.
```

## 2. Immutable and Mutable Essence

The example illustrates three proposed binding forms: `dao`, `seal`, and `flow`.

<table>
<tr>
<th align="left">⚡ Thunder Dragon (proposed syntax)</th>
<th align="left">⚙️ C</th>
</tr>
<tr>
<td valign="top">

```text
dao MAX_DISCIPLES: Int = 100

seal sect_name = "Azure Peak"

flow disciples = 12

disciples += 3

proclaim("Sect: {sect_name}")
proclaim("Disciples: {disciples}")
```

</td>
<td valign="top">

```c
#include <stdio.h>

#define MAX_DISCIPLES 100

int main(void) {
    const char *sect_name = "Azure Peak";
    int disciples = 12;

    disciples += 3;

    printf("Sect: %s\n", sect_name);
    printf("Disciples: %d\n", disciples);
    return 0;
}
```

</td>
</tr>
</table>

**Expected output**

```text
Sect: Azure Peak
Disciples: 15
```

## 3. Divine Judgment — Conditional Statements

<table>
<tr>
<th align="left">⚡ Thunder Dragon (proposed syntax)</th>
<th align="left">⚙️ C</th>
</tr>
<tr>
<td valign="top">

```text
seal purity = 87

sense (purity >= 90) {
    proclaim("Heaven grade")
} otherwise sense (purity >= 60) {
    proclaim("Earth grade")
} otherwise {
    proclaim("Mortal grade")
}
```

</td>
<td valign="top">

```c
#include <stdio.h>

int main(void) {
    int purity = 87;

    if (purity >= 90) {
        printf("Heaven grade\n");
    } else if (purity >= 60) {
        printf("Earth grade\n");
    } else {
        printf("Mortal grade\n");
    }

    return 0;
}
```

</td>
</tr>
</table>

**Expected output**

```text
Earth grade
```

## 4. Circulation — Loops

<table>
<tr>
<th align="left">⚡ Thunder Dragon (proposed syntax)</th>
<th align="left">⚙️ C</th>
</tr>
<tr>
<td valign="top">

```text
flow qi = 3

cultivate (qi > 0) {
    proclaim("Circulating... {qi} left")
    qi -= 1
}
```

</td>
<td valign="top">

```c
#include <stdio.h>

int main(void) {
    int qi = 3;

    while (qi > 0) {
        printf("Circulating... %d left\n", qi);
        qi -= 1;
    }

    return 0;
}
```

</td>
</tr>
</table>

**Expected output**

```text
Circulating... 3 left
Circulating... 2 left
Circulating... 1 left
```

## 5. Refinement — Pills

A Pill represents the design's refinement-type concept: a value is associated with a declared condition that it must satisfy. The specification defines the intended refinement rules.

The README does not reproduce a Pill code sample because its exact syntax should be taken directly from the language specification rather than improvised here.

[Read the specification for the complete Pill syntax and refinement rules](docs/ThunderDragon-Specification.md).

> **Reading the examples correctly:** The Thunder Dragon snippets are demonstrations of proposed syntax. Their expected outputs illustrate the intended behavior; they are not verified compiler results.

## VI — The Heavenly Tribulation

*“A promise untested is a gate left unguarded.”*

Thunder Dragon's design connects refinement and contracts with automatic scrutiny:

- **Pills** define conditions that values must satisfy.
- **Tribulations** are intended to generate tests that challenge refinement rules, particularly at boundary values.
- **Oaths** express preconditions that must hold before an operation.
- **Vows** express postconditions that must hold after an operation.
- **Hearts** express invariants intended to preserve object validity.

Together, these ideas describe a language in which correctness conditions are part of the design vocabulary.

They remain proposed language features. The automatic testing and enforcement mechanisms have not yet been implemented.

## VII — The Four Pillars

<div align="center">

*Four creators. Four charges. One undertaking.*

<table>
<tr>
<th align="center">FIRST PILLAR</th>
<th align="center">SECOND PILLAR</th>
<th align="center">THIRD PILLAR</th>
<th align="center">FOURTH PILLAR</th>
</tr>
<tr>
<td align="center" width="25%"><img src="assets/members/member1.gif" alt="First Pillar portrait" width="150"></td>
<td align="center" width="25%"><img src="assets/members/member2.gif" alt="Second Pillar portrait" width="150"></td>
<td align="center" width="25%"><img src="assets/members/member3.gif" alt="Third Pillar portrait" width="150"></td>
<td align="center" width="25%"><img src="assets/members/member4.gif" alt="Fourth Pillar portrait" width="150"></td>
</tr>
<tr>
<td align="center"><strong>Name</strong></td>
<td align="center"><strong>Name</strong></td>
<td align="center"><strong>Name</strong></td>
<td align="center"><strong>Name</strong></td>
</tr>
<tr>
<td align="center">Grand Architect</td>
<td align="center">Keeper of the Scriptures</td>
<td align="center">Refiner of the Arts</td>
<td align="center">Guardian of the Foundation</td>
</tr>
</table>

*Four Pillars, one Dao. Their work is the foundation upon which Thunder Dragon is being designed.*

</div>

## VIII — The Sacred Scriptures

*The complete design belongs in the specification; this README is its threshold.*

The Thunder Dragon specification is organized into twelve principal chapters and four appendices:

| Chapter | Subject |
|:---|:---|
| I | Language Identity |
| II | Paradigm |
| III | Syntax Design |
| IV | Data Types |
| V | Memory Management |
| VI | Unique Features |
| VII | Sample Programs |
| VIII | Technical Justification |
| IX | Rubric Compliance Audit |
| X | Implementation Roadmap |
| XI | Future Studies |
| XII | References |

**Appendices**

- **A — Quick Reference**
- **B — Formal Grammar (EBNF)**
- **C — Realm Feature Matrix**
- **D — Inspiration Notes**

<div align="center">

### 📖 ENTER THE SACRED SCRIPTURES

[**Read the Complete Thunder Dragon Language Specification →**](docs/ThunderDragon-Specification.md)

</div>

## IX — The Path to Ascension

*“The dragon is not summoned by declaration. It must be forged, stage by stage.”*

Thunder Dragon is currently a proposed language specification. Its compiler and runtime have not yet been implemented.

### Proposed implementation path

| Stage | Work |
|:---:|:---|
| I | **Lexical Analysis** — recognize symbols and reserved keywords. |
| II | **Syntax Analysis** — construct the Abstract Syntax Tree. |
| III | **Semantic Analysis** — examine declarations, scopes, and language rules. |
| IV | **Type Checking** — verify type compatibility. |
| V | **Refinement Engine** — enforce Pill conditions and contracts. |
| VI | **Execution Engine** — interpret or execute validated programs. |
| VII | **The Steward** — implement the proposed generational garbage collector. |
| VIII | **Tribulation Engine** — implement automated boundary testing. |

### Specification status

- [x] Language identity and design philosophy documented
- [x] Programming paradigms specified
- [x] Syntax and keywords specified
- [x] Data type system designed
- [x] Memory-management model designed
- [x] Unique features specified
- [x] Sample program designs prepared
- [x] Technical justification documented
- [x] Implementation roadmap proposed
- [ ] Lexer implementation
- [ ] Parser implementation
- [ ] Semantic analyzer
- [ ] Compiler or interpreter
- [ ] Runtime environment
- [ ] Automated Tribulation testing

The checked items above describe specification and design work, not completed software components.

## X — The Dragon's Covenant

Thunder Dragon is guided by three principles:

### Refinement before Trust

A value should not be trusted merely because it has entered a program. Its required conditions should be made explicit.

### Precision before Power

A language should provide expressive tools while also describing the conditions under which those tools may be used correctly.

### Mastery through Tribulation

Promises deserve examination. Boundaries deserve attention. A design becomes stronger when its assumptions are challenged.

---

<div align="center">

# ⚡ THE DRAGON SHALL AWAKEN ⚡

*“Let the heavens bear witness. Let the thunder descend. From the ashes of uncertainty, a new Dao shall be forged.”*

**THUNDER DRAGON PROGRAMMING LANGUAGE**

*Forged through Refinement · Governed by Precision · Designed for Mastery*

</div>

---

<sub><strong>Project Disclaimer:</strong> Thunder Dragon is currently a proposed programming language specification developed as an academic project. Its syntax, semantics, compiler architecture, and runtime behavior are design proposals and have not yet been implemented or benchmarked. Code examples in this README are illustrative and their outputs are expected, not verified execution results.</sub>
