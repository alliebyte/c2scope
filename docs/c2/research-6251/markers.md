# Synthetic compiler marker catalog

[Back to the three-study overview](README.md#compiler-markers)

Each cell counts outcomes against a matched control. `same` means identical code, `order` means a permutation within a block, and `order-cross` means movement across blocks. `operands` preserves mnemonics and control flow, `ops` changes the operations, and `flow` changes the branch structure. Extra tuples record the first and last observed pass at one sample position. The snippets are excerpts from synthetic inputs.

The handwritten column covers 47 slots per construct (3,525 comparisons). The generated column covers one slot per body for 12 constructs (4,800 comparisons). A dash means the construct was omitted from that run. Extra tuples refer to slot 2 of the object probe.

| Group | Construct | Text | Handwritten slots | Generated | Extra tuples |
|---|---|---|---|---|---|
| control | empty | `;` | same 47 | same 400 | none |
| control | braces | `{ }` | same 47 | - | none |
| control | void0 | `(void)0;` | same 47 | same 400 | none |
| control | typedef | `typedef int only_a_type;` | same 47 | - | none |
| control | line | `#line 500` | same 47 | - | none |
| label | label | `mark: ;` | same 41 order 6 | same 374 order 24 operands 1 ops 1 | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label2 | `mark: ; mark2: ;` | same 40 order 6 flow 1 | same 368 order 29 operands 1 ops 2 | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label3 | `mark: ; mark2: ; mark3: ;` | same 40 order 6 flow 1 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label_goto | `goto mark; mark: ;` | same 41 order 6 | same 374 order 24 operands 1 ops 1 | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label_if0 | `if (0) goto mark; mark: ;` | same 41 order 6 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label_ifx | `if (x) goto mark; mark: ;` | same 41 order 6 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label_dead_arm | `if (0) { mark: ; }` | same 41 order 6 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label_scope | `{ mark: ; }` | same 41 order 6 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label_dowhile0 | `do { if (0) goto mark; } while (0); mark: ;` | same 40 order 6 flow 1 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label_inlined | `in_l();` | same 41 order 6 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| label | label_inl_ret | `in_r(x);` | same 41 order 6 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| barrier | barrier_rw | `_ReadWriteBarrier();` | same 19 order 15 operands 2 flow 11 | same 121 order 79 operands 20 ops 167 flow 13 | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-MscClean |
| barrier | barrier_r | `_ReadBarrier();` | same 19 order 15 operands 2 flow 11 | - | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-MscClean |
| barrier | barrier_w | `_WriteBarrier();` | same 47 | same 271 order 4 operands 8 ops 113 flow 4 | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-PreEncode |
| barrier | barrier_rw2 | `_ReadWriteBarrier(); _ReadWriteBarrier();` | same 17 order 17 operands 2 flow 11 | - | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-MscClean |
| barrier | pnew_empty | `new ((void*)(p + 20)) E;` | same 47 | - | none |
| barrier | pnew_empty_init | `new ((void*)(p + 20)) E();` | flow 47 | - | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-MscClean; label PreLowerGlobalOpts-EncEmitFunc |
| barrier | pnew_plain | `new ((void*)(p + 20)) E;` | same 47 | - | none |
| barrier | pnew_plain_init | `new ((void*)(p + 20)) E();` | flow 47 | - | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-MscClean; label PreLowerGlobalOpts-EncEmitFunc |
| hint | assume_1 | `__assume(1);` | same 47 | - | 0x302 PreLowerGlobalOpts-PreLowerGlobalOpts |
| hint | assume_x | `__assume(x != 77);` | same 47 | same 367 operands 14 ops 19 | 0x302 PreLowerGlobalOpts-PreLowerGlobalOpts |
| hint | assume_range | `__assume(y > 0);` | same 47 | - | 0x302 PreLowerGlobalOpts-PreLowerGlobalOpts |
| hint | noop | `__noop;` | same 47 | - | none |
| hint | noop_args | `__noop(x, y);` | same 47 | - | none |
| hint | annotation | `__annotation(L"mark");` | same 11 order 25 operands 7 flow 4 | same 97 order 178 operands 120 ops 4 flow 1 | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| hint | asm_empty | `__asm { }` | ops 15 flow 32 | - | 0x2f5 CodegenUpdate-PreEncode; 0x30d Codegen-EncEmitFunc; 0x30e Codegen-EncEmitFunc; label Codegen-PostCodegenFlowOpts |
| hint | asm_label | `__asm { mark: }` | ops 15 flow 32 | - | 0x2ea Codegen-Codegen; 0x2f5 CodegenUpdate-PreEncode; 0x30d Codegen-EncEmitFunc; 0x30e Codegen-EncEmitFunc; label Codegen-PostCodegenFlowOpts; mark CodegenUpdate-CodegenUpdate |
| dead | use_x | `(void)x;` | same 47 | same 400 | none |
| dead | self_assign | `x = x;` | same 47 | - | none |
| dead | plus0 | `x += 0;` | same 47 | - | none |
| dead | dead_local | `{ int dead = x; }` | same 47 | - | none |
| dead | dead_expr | `x * y + 3;` | same 47 | - | none |
| dead | dead_load | `(void)*p;` | same 47 | - | none |
| dead | dead_cast | `(void)(float)x;` | same 47 | - | none |
| dead | undo | `x ^= 5; x ^= 5;` | same 47 | - | none |
| dead | memset0 | `memset(p, 0, 0);` | same 40 ops 7 | - | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-PreEncode |
| dead | memcpy0 | `memcpy(p, p + 4, 0);` | same 40 ops 7 | - | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-PreEncode |
| dead | alloca0 | `_alloca(0);` | same 47 | - | 0x2e8 PreLowerGlobalOpts-PreLowerGlobalOpts |
| dead | volatile_local | `{ volatile int unused_v; }` | same 47 | - | none |
| dead | empty_copy | `{ Z a, b; a = b; }` | same 47 | - | none |
| dead | dead_fabs | `fabs((double)x);` | same 47 | - | none |
| flow | do_once | `do { } while (0);` | same 47 | - | none |
| flow | if1 | `if (1) { }` | same 47 | same 400 | none |
| flow | ifx_empty | `if (x) { }` | same 47 | - | none |
| flow | ifx_else_empty | `if (x) { } else { }` | same 47 | - | none |
| flow | switch_empty | `switch (x) { }` | same 47 | - | none |
| flow | switch_default | `switch (x) { default: ; }` | same 47 | - | none |
| flow | switch_cases | `switch (x) { case 1: case 2: break; }` | same 47 | - | none |
| flow | switch_const | `switch (3) { case 3: ; }` | same 47 | - | none |
| flow | while_break | `while (1) { break; }` | same 47 | - | none |
| flow | for_never | `for (; 0;) { }` | same 47 | - | none |
| flow | for_once | `for (int k = 0; k < 1; ++k) { }` | same 47 | - | label PreLowerGlobalOpts-PreLowerGlobalOpts |
| flow | and_empty | `if (x && y) { }` | same 47 | - | none |
| inline | inl_empty | `in_e();` | same 47 | same 400 | none |
| inline | inl_arg | `in_a(x);` | same 47 | - | none |
| inline | inl_ret | `in_i(x);` | same 47 | - | none |
| inline | inl_early | `in_c(x);` | same 47 | - | none |
| inline | empty_object | `{ O o; }` | same 47 | - | none |
| inline | pure_call | `pure(x);` | same 47 | - | none |
| eh | try_empty | `try { } catch (...) { }` | same 47 | - | label PreLowerGlobalOpts-PreLowerGlobalOpts |
| eh | seh_empty | `__try { } __except (1) { }` | flow 47 | - | 15 kinds, see trace.json |
| eh | seh_finally | `__try { } __finally { }` | flow 47 | - | 11 kinds, see trace.json |
| eh | empty_object_eh | `{ O o; }` | same 47 | - | none |
| eh | try_label | `__try { mark: ; } __except (1) { }` | same 47 | - | 0x314 PreLowerGlobalOpts-EncEmitFunc |
| emits | nop | `__asm { nop }` | ops 15 flow 32 | - | 0x276? CodegenUpdate-EncEmitFunc; 0x2ea Codegen-Codegen; 0x2f5 CodegenUpdate-PreEncode; 0x30d Codegen-EncEmitFunc; 0x30e Codegen-EncEmitFunc; label Codegen-PostCodegenFlowOpts |
| emits | emit_nop | `__emit(0x60000000);` | ops 38 flow 9 | - | 0x28e PostLowerPreRegAllocGlobalOpts-EncEmitFunc; 0x2e8 PreLowerGlobalOpts-Codegen |
| emits | emit_lwsync | `__emit(0x7c2004ac);` | ops 38 flow 9 | - | 0x28e PostLowerPreRegAllocGlobalOpts-EncEmitFunc; 0x2e8 PreLowerGlobalOpts-Codegen |
| emits | dcbt | `__dcbt(0, p);` | ops 34 flow 13 | - | 0x2e8 PreLowerGlobalOpts-Codegen; 0x2f5 PostLowerPreRegAllocGlobalOpts-PreEncode; 0x3f PostLowerPreRegAllocGlobalOpts-EncEmitFunc |
| emits | volatile_load | `*(volatile int*)p;` | ops 34 flow 13 | - | 0x2f5 Codegen-PreEncode |
| emits | debugbreak | `__debugbreak();` | ops 38 flow 9 | - | 0x28e PostLowerPreRegAllocGlobalOpts-EncEmitFunc; 0x2e8 PreLowerGlobalOpts-Codegen |

The `__asm` rows skip most optimiser passes, so their listed tuples and their code differ for that reason.
