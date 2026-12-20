# PowerPC research kit for 14.00.6251

Read the [three-study report](../../docs/c2/research-6251/README.md) for the experimental design and limits.
This directory contains standalone research tools. It does not change the normal c2scope commands.

## Run the public tests

From the root of this fork, use Python 3.11 and the dependencies pinned by the repository.
The first two suites use the Python standard library. The third uses Capstone.

~~~sh
uv sync --locked
uv run --no-sync python -B -m unittest discover -s research/6251/alignment -v
uv run --no-sync python -B -m unittest discover -s research/6251/registers -v
uv run --no-sync python -B -m unittest discover -s research/6251/markers -v
~~~

Expect 42 passing tests and two skips without the XDK. The two additional tests compile and retrace
synthetic examples when the local 6251 toolchain is configured. These public suites differ from the
original study suites. They use synthetic examples in place of private inputs and omit workstation checks.

## Scheduling alignment

Start with the [two-instruction example](alignment/test_alignment.py). It places a non-emitting
marker between two operations, reverses the reference order, then checks what happens when a dependency
prevents the swap. The benchmark also tests repeated code, damaged traces and accidental matches.

* [aligner.py](alignment/aligner.py) parses listings, COFF objects and scheduling regions. Pass
  `text_regions(report)` and `listing(text, func)` to `place` for a text-only comparison.
  For numeric traces, supply your own opcode names in `alignment/opnames.json` as a JSON object
  mapping hexadecimal strings to mnemonic names. Unknown machine opcodes cause abstention.
  No compiler table is distributed.
* [truth.py](alignment/truth.py) checks placement independently using a caller-supplied emission
  stream. [benchmark.py](alignment/benchmark.py) compares those placements and verifier rows
  with the aligner's output. Rows are triples of difference flag, emitted text and reference text.
* [Development](alignment/benchmark.txt), [held-out](alignment/heldout.txt) and
  [historical baseline](alignment/upstream.txt) counts include rejected cases and errors.
  The full 80-function benchmark requires the original inputs. The synthetic tests exercise
  the comparison logic without reproducing those corpus counts.

## Physical register choice

~~~sh
uv run --no-sync python -B research/6251/registers/evaluate.py
~~~

[The model](registers/choose6251.py) predicts the next choice and replays sequences using its own
previous picks. The [18 fixtures](registers/fixtures) come from [two synthetic sources](registers/probes)
compiled at two optimization levels. They contain decision records and observed register sets.
Compiler object identities have been renumbered within each record. The original object bytes, symbol
tables, addresses and raw intermediate-language dumps are omitted.

The fixture run evaluates 230 integer choices and 30 floating-point choices. Of the integer choices,
174 qualify for replay without previously assigned registers in the starting state. Compare the output
with the fixtures section of [aggregate.json](registers/aggregate.json). The register and mixed sections
are historical aggregate measurements on the separate project corpus.

## Synthetic marker experiments

~~~sh
uv run --no-sync python -B research/6251/markers/catalog.py
~~~

This rebuilds a local Markdown table from the [results](markers/results). The
[published catalog](../../docs/c2/research-6251/markers.md) includes a guide to the columns.

| Data | Rows | Meaning |
|---|---:|---|
| [scan](markers/results/scan.json) | 3,525 | 75 constructs at 47 handwritten insertion sites |
| [random](markers/results/random.json) | 4,800 | 12 constructs in 400 generated bodies |
| [flags](markers/results/flags.json) | 1,692 | Four controls or probes at 47 sites under nine flag sets |
| [trace](markers/results/trace.json) | 301 | Selected handwritten cases, summarized by pass and schedule |
| [random_trace](markers/results/random_trace.json) | 828 | Generated cases whose output changed |

The `words` fields in the comparison data are instruction counts. The trace summaries describe
synthetic probes only. A generated host such as `g17` identifies seed 17 in [survey.py](markers/survey.py).

### Optional local recompilation

Use a configured 6251 installation following the [port notes](../../docs/c2/port-x360-6251.md).
Set `C2SCOPE_ROOT` to a separate configured c2scope checkout if necessary. The original experiment
used revision `04ef8b4`. The scripts disable remote compilation and compiler caching. Start with
one comparison before running the full sweep.

~~~sh
uv run --no-sync python -B research/6251/markers/survey.py show object 2 label
~~~

The following commands **overwrite the five local result files**. Use a disposable checkout for reruns.

~~~sh
uv run --no-sync python -B research/6251/markers/survey.py scan
uv run --no-sync python -B research/6251/markers/survey.py trace
uv run --no-sync python -B research/6251/markers/survey.py random
uv run --no-sync python -B research/6251/markers/survey.py flags
~~~

The [inventory summary](inventory-summary.json) gives the initial distribution of 722 drafts.
Its categories describe observed differences. They do not establish which compiler pass caused them.
