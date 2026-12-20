# Xbox 360 PowerPC compiler research

Three LSC4 studies on MSVC **14.00.6251** (XDK 6274), conducted with Claude Opus 5.5 and reviewed with Codex.
The experiments used [c2scope 04ef8b4](https://github.com/NoahBPeterson/c2scope/tree/04ef8b4bcbb821753c21ec545b2f9759fc4bc1f9).
The [research kit](../../../research/6251/README.md) includes the analysis code, tests, synthetic fixtures and
measurements. The original project corpus, raw traces, toolchain and compiler tables remain local.

| Question | Main observation | Scope |
|---|---|---|
| [Where did a scheduled region land?](#scheduling-alignment) | 731 of 731 regions placed correctly in development, 979 of 991 on held-out functions | The prototype declined the other 12 placements |
| [Which register did the compiler choose?](#physical-register-choice) | 7,542 of 7,542 integer choices predicted given traced inputs | Replay still depends on compiler state |
| [Can a marker change code without emitting an instruction?](#compiler-markers) | A label changed only the instruction order in 24 of 400 generated bodies | Two other bodies changed more than order |

The three studies address different stages. A scheduler node can occupy an issue slot without producing a word.
Counting every node as an instruction can shift a region by one word. Comparing register names at that point
can make a placement error look like a register allocation problem. Verify placement before attributing the difference.

## Scheduling alignment

The development set consisted of 40 functions with the same instruction multiset but different order.
An independent check used the compiler's emission stream at `EncEmitFunc` to locate each region.
The prototype did not read that stream. It compared the issue sequence with consecutive object words using
opcodes, operand positions, registers, immediates, displacements and symbols. Repeated sequences required
a unique non-overlapping placement in whole-function trace order.

| Method | Correct placement | Wrong placement | No placement |
|---|---:|---:|---:|
| Historical `schedwant --asm-vs` fallback, 40 functions | 65 | 32 | 634 |
| Prototype, same 40 functions | 731 | 0 | 0 |
| Frozen prototype, 40 additional functions | 979 | 0 | 12 |

**Placement and instruction order are separate tests.** On the development set the verifier logs confirmed
683 unchanged regions and 33 reordered regions. The prototype declined to classify 15 regions where the
reference words were not a permutation within the region. Accepted reorderings covered all differing words
in 29 of the 40 functions. This measures diagnostic coverage, not the number of functions fixed.

The held-out run scored placement only. Seven missed regions involved `dcbt`, three involved function
addresses materialized with `lis` and `addi`, and two involved `bnelr`. The dependency check used register
edges and did not validate memory dependencies. Short, repeated regions can match the wrong location when
tested in isolation. Whole-function checks rejected those cases in the damaged-input controls.

### Practical implications

* The [6251 port notes](../port-x360-6251.md) describe the original x86 listing limitation. The fallback read
  zero PowerPC listing instructions and recognized just 3,822 of 12,593 register occurrences. Use a PowerPC
  listing parser and validate offsets against the emitter before trusting an alignment.
* Preserve the issue slots of non-emitting nodes but exclude them from emitted word counts. In this sample
  all 191 nodes with opcodes at or above `0x293` emitted nothing, while all 7,318 below it emitted a word.
  This boundary is specific to the tested build. Missing text alone is unreliable.
* Decline an order claim when the region is ambiguous, a moved relocation cannot be verified, or the
  reference contains a different set of instructions. Even with correct offsets, forcing an answer
  produced a claim on all 15 non-permutation regions.

## Physical register choice

**Version note.** Upstream [added Xbox register-choice events and PowerPC support to rasim](https://github.com/NoahBPeterson/c2scope/commit/2464bd548d54ebdd79e8e63c7de7e44e1ab7aa4d)
after the experimental baseline. The figures below describe the independent research model. They do not
benchmark the newer upstream implementation.

The old snapshots validated 26,346 priority terms and 3,322 allocation-order positions on 79 functions.
They evaluated **zero physical register choices**. Missing inputs and an x86-only register vocabulary
made the old zero-mismatch count inconclusive. Additional probes captured available registers, preferences
and neighbouring values. The experiment scored each choice and then replayed decisions using earlier model picks.

| Integer allocation measure | 79 register-only functions | 110 mixed functions |
|---|---:|---:|
| Correct choices given traced state | 3,207 / 3,207 | 4,335 / 4,335 |
| Cases where picking the first free register would fail | 512 | 547 |
| Correct choices using the model's previous picks | 3,156 / 3,156 | 4,323 / 4,323 |
| Excluded from replay because earlier picks were already present | 51 | 12 |
| Complete independent pick sequences within traced allocation order | 75 / 79 | 107 / 110 |

Scrambling recorded answers left the predictions unchanged. Instrumented and stock object code agreed
for all 189 functions. Replay still uses traced allocation order, neighbourhoods, benefits, deferrals and
splits. VMX was outside scope. The penalty for taking a neighbour's last available register never decided
a real choice in this sample.

Predicting our build's choices explained only **392 of 821 differing operands** in the register-only set.
Coverage was complete for 25 functions, partial for 30 and absent for 24. No equivalent attribution was
made for the mixed set because instruction positions differed. The model alone produced no new exact matches.

## Compiler markers

The [full synthetic probe catalog](markers.md) records 75 constructs at 47 insertion points across six
handwritten functions. A subset of 12 constructs was also tested in 400 generated bodies each.
Each comparison used the corresponding unmodified control. The instrumented and stock builds produced
identical object code in all 1,129 traced probes.

| Construct | Unchanged | Order only | Operands | Operations | Control flow |
|---|---:|---:|---:|---:|---:|
| Empty statement | 400 | 0 | 0 | 0 | 0 |
| One label | 374 | 24 | 1 | 1 | 0 |
| Two labels | 368 | 29 | 1 | 2 | 0 |
| `__annotation` | 97 | 178 | 120 | 4 | 1 |
| `_ReadWriteBarrier` | 121 | 79 | 20 | 167 | 13 |
| `_WriteBarrier` | 271 | 4 | 8 | 113 | 4 |

**A shared opcode does not imply a shared scheduling effect.** Labels and annotations both produced
`0x314`. A label could occupy an issue slot with no predecessor, while an annotation acted as a control
point with incoming and outgoing edges. The read and read/write barriers produced `0x2f5` nodes with memory
edges. The write-only barrier disappeared before final scheduling but still affected earlier optimization.

In separate paired compiler tests, removing an unused label resolved one two-word ordering difference.
Adding a label resolved another. Empty statements did not reproduce those effects. A scan of 2,789
single-label insertion sites across 40 drafts produced no improvement on the other 38. These experiments
establish a possible mechanism without identifying the original source.

## Validation and follow-up

The local study suites passed 14 alignment, 21 register-choice and 16 marker tests. The results are
build-specific. The next useful cross-check is to run the newer upstream register model on the same
corpus and compare both the evaluated counts and the errors. For scheduling, score placement and
order separately on fresh functions and retain explicit abstentions.
