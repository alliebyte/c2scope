"""The synthetic sources: host functions with numbered statement slots, and the constructs put in them.

Everything here is original test code; nothing is taken from a game or from a decompilation draft.
A host defines `int probe(int x, int y, int* p)`; @0@, @1@ .. are its statement slots. One probe = one host, one slot,
one construct. The other slots stay empty.
"""
import re

PRE = '''struct R { int a, b; void* q; int c, d; float f, g; };
extern int src(int);
extern void sink(void*, int);
extern void note(int);
extern int gi, gj;
'''

HOSTS = {
    # a local object filled in and passed on: one long region between two calls
    'object': '''int probe(int x, int y, int* p)
{
    R r;
    int z = src(y);
    @0@
    r.a = 4;
    @1@
    r.b = z;
    @2@
    r.c = z;
    @3@
    r.q = &r.c;
    @4@
    r.d = x;
    @5@
    sink(&r, y);
    @6@
    return z + x;
}
''',
    # loads, arithmetic and stores through one pointer, no call: a leaf function of one block
    'leaf': '''int probe(int x, int y, int* p)
{
    @0@
    int a = p[0] + x;
    @1@
    int b = p[1] * y;
    @2@
    p[4] = a;
    @3@
    p[5] = b ^ a;
    @4@
    int c = p[2] - p[3];
    @5@
    p[6] = c;
    @6@
    return a + b + c;
}
''',
    # integer and floating-point work side by side: three functional units
    'mixed': '''int probe(int x, int y, int* p)
{
    float* f = (float*)(p + 8);
    @0@
    float u = f[0] * f[1];
    @1@
    p[0] = x + y;
    @2@
    float v = f[2] + u;
    @3@
    p[1] = x << 3;
    @4@
    f[3] = v;
    @5@
    f[4] = u - v;
    @6@
    p[2] = y - x;
    @7@
    return p[3];
}
''',
    # an if/else with both arms storing, then a common end
    'diamond': '''int probe(int x, int y, int* p)
{
    int t = p[0];
    @0@
    if (x > y) {
        @1@
        p[1] = t + x;
        @2@
        p[2] = y;
        @3@
    } else {
        @4@
        p[3] = t - y;
        @5@
        p[4] = x;
        @6@
    }
    @7@
    p[5] = t;
    @8@
    return t + x;
}
''',
    # two failure blocks with the same tail: the tail merge has something to do
    'tails': '''int probe(int x, int y, int* p)
{
    if (src(x) < 0) {
        @0@
        p[0] = y;
        @1@
        p[1] = -4;
        @2@
        note(7);
        @3@
        return -1;
    }
    p[6] = x;
    @4@
    if (src(y) < 0) {
        @5@
        p[0] = y;
        @6@
        p[1] = -4;
        @7@
        note(7);
        @8@
        return -1;
    }
    @9@
    return x + y;
}
''',
    # a counted loop
    'loop': '''int probe(int x, int y, int* p)
{
    int s = 0;
    @0@
    for (int i = 0; i < x; ++i) {
        @1@
        int v = p[i];
        @2@
        s += v * y;
        @3@
        p[i] = v + s;
        @4@
    }
    @5@
    return s;
}
''',
}

# name: (group, declarations before the function, the construct, extra flags)
#   group: control   nothing should be left of it
#          label     a source label
#          barrier   a compiler-only memory barrier
#          hint      an optimiser hint
#          dead      a computation or statement with no effect
#          flow      control flow that folds away
#          inline    a call that is inlined to nothing
#          eh        exception-handling scaffolding
#          emits     known to produce code: the positive controls of the "does it emit" test
RWB = 'extern "C" void _ReadWriteBarrier(void);\n#pragma intrinsic(_ReadWriteBarrier)\n'
RB = RWB.replace('_ReadWriteBarrier', '_ReadBarrier')
WB = RWB.replace('_ReadWriteBarrier', '_WriteBarrier')
PNEW = 'inline void* operator new(unsigned int, void* w) throw() { return w; }\nstruct E {};\n'
EH = ('/EHsc',)
CONSTRUCTS = {
    'empty':            ('control', '', ';', ()),
    'braces':           ('control', '', '{ }', ()),
    'void0':            ('control', '', '(void)0;', ()),
    'typedef':          ('control', '', 'typedef int only_a_type;', ()),
    'line':             ('control', '', '\n#line 500\n', ()),

    'label':            ('label', '', 'mark: ;', ()),
    'label2':           ('label', '', 'mark: ; mark2: ;', ()),
    'label3':           ('label', '', 'mark: ; mark2: ; mark3: ;', ()),
    'label_goto':       ('label', '', 'goto mark; mark: ;', ()),
    'label_if0':        ('label', '', 'if (0) goto mark; mark: ;', ()),
    'label_ifx':        ('label', '', 'if (x) goto mark; mark: ;', ()),
    'label_dead_arm':   ('label', '', 'if (0) { mark: ; }', ()),
    'label_scope':      ('label', '', '{ mark: ; }', ()),
    'label_dowhile0':   ('label', '', 'do { if (0) goto mark; } while (0); mark: ;', ()),
    'label_inlined':    ('label', '__forceinline void in_l() { mark: ; }\n', 'in_l();', ()),
    'label_inl_ret':    ('label', '__forceinline void in_r(int k) { if (k) goto out; out: ; }\n', 'in_r(x);', ()),

    'barrier_rw':       ('barrier', RWB, '_ReadWriteBarrier();', ()),
    'barrier_r':        ('barrier', RB, '_ReadBarrier();', ()),
    'barrier_w':        ('barrier', WB, '_WriteBarrier();', ()),
    'barrier_rw2':      ('barrier', RWB, '_ReadWriteBarrier(); _ReadWriteBarrier();', ()),
    'pnew_empty':       ('barrier', PNEW, 'new ((void*)(p + 20)) E;', ()),
    'pnew_empty_init':  ('barrier', PNEW, 'new ((void*)(p + 20)) E();', ()),

    'pnew_plain':       ('barrier', PNEW.replace(' throw()', ''), 'new ((void*)(p + 20)) E;', ()),
    'pnew_plain_init':  ('barrier', PNEW.replace(' throw()', ''), 'new ((void*)(p + 20)) E();', ()),

    'assume_1':         ('hint', '', '__assume(1);', ()),
    'assume_x':         ('hint', '', '__assume(x != 77);', ()),
    'assume_range':     ('hint', '', '__assume(y > 0);', ()),
    'noop':             ('hint', '', '__noop;', ()),
    'noop_args':        ('hint', '', '__noop(x, y);', ()),
    'annotation':       ('hint', 'extern "C" void __annotation(const wchar_t*, ...);\n#pragma intrinsic(__annotation)\n',
                         '__annotation(L"mark");', ()),
    'asm_empty':        ('hint', '', '__asm { }', ()),
    'asm_label':        ('hint', '', '__asm { mark: }', ()),

    'use_x':            ('dead', '', '(void)x;', ()),
    'self_assign':      ('dead', '', 'x = x;', ()),
    'plus0':            ('dead', '', 'x += 0;', ()),
    'dead_local':       ('dead', '', '{ int dead = x; }', ()),
    'dead_expr':        ('dead', '', 'x * y + 3;', ()),
    'dead_load':        ('dead', '', '(void)*p;', ()),
    'dead_cast':        ('dead', '', '(void)(float)x;', ()),
    'undo':             ('dead', '', 'x ^= 5; x ^= 5;', ()),
    'memset0':          ('dead', 'extern "C" void* memset(void*, int, unsigned int);\n#pragma intrinsic(memset)\n',
                         'memset(p, 0, 0);', ()),
    'memcpy0':          ('dead', 'extern "C" void* memcpy(void*, const void*, unsigned int);\n#pragma intrinsic(memcpy)\n',
                         'memcpy(p, p + 4, 0);', ()),
    'alloca0':          ('dead', 'extern "C" void* _alloca(unsigned int);\n', '_alloca(0);', ()),
    'volatile_local':   ('dead', '', '{ volatile int unused_v; }', ()),

    'empty_copy':       ('dead', 'struct Z { };\n', '{ Z a, b; a = b; }', ()),
    'dead_fabs':        ('dead', 'extern "C" double fabs(double);\n#pragma intrinsic(fabs)\n', 'fabs((double)x);', ()),

    'do_once':          ('flow', '', 'do { } while (0);', ()),
    'if1':              ('flow', '', 'if (1) { }', ()),
    'ifx_empty':        ('flow', '', 'if (x) { }', ()),
    'ifx_else_empty':   ('flow', '', 'if (x) { } else { }', ()),
    'switch_empty':     ('flow', '', 'switch (x) { }', ()),
    'switch_default':   ('flow', '', 'switch (x) { default: ; }', ()),
    'switch_cases':     ('flow', '', 'switch (x) { case 1: case 2: break; }', ()),
    'switch_const':     ('flow', '', 'switch (3) { case 3: ; }', ()),
    'while_break':      ('flow', '', 'while (1) { break; }', ()),
    'for_never':        ('flow', '', 'for (; 0;) { }', ()),
    'for_once':         ('flow', '', 'for (int k = 0; k < 1; ++k) { }', ()),
    'and_empty':        ('flow', '', 'if (x && y) { }', ()),

    'inl_empty':        ('inline', '__forceinline void in_e() { }\n', 'in_e();', ()),
    'inl_arg':          ('inline', '__forceinline void in_a(int k) { }\n', 'in_a(x);', ()),
    'inl_ret':          ('inline', '__forceinline int in_i(int k) { return k; }\n', 'in_i(x);', ()),
    'inl_early':        ('inline', '__forceinline void in_c(int k) { if (k) return; }\n', 'in_c(x);', ()),
    'empty_object':     ('inline', 'struct O { O() { } ~O() { } };\n', '{ O o; }', ()),
    'pure_call':        ('inline', 'static __declspec(noinline) int pure(int k) { return k * 3; }\n', 'pure(x);', ()),

    'try_empty':        ('eh', '', 'try { } catch (...) { }', EH),
    'seh_empty':        ('eh', '', '__try { } __except (1) { }', ()),
    'seh_finally':      ('eh', '', '__try { } __finally { }', ()),
    'empty_object_eh':  ('eh', 'struct O { O() { } ~O() { } };\n', '{ O o; }', EH),

    'try_label':        ('eh', '', '__try { mark: ; } __except (1) { }', ()),

    'nop':              ('emits', '', '__asm { nop }', ()),
    'emit_nop':         ('emits', 'extern "C" void __emit(const unsigned int);\n#pragma intrinsic(__emit)\n',
                         '__emit(0x60000000);', ()),
    'emit_lwsync':      ('emits', 'extern "C" void __emit(const unsigned int);\n#pragma intrinsic(__emit)\n',
                         '__emit(0x7c2004ac);', ()),
    'dcbt':             ('emits', 'extern "C" void __dcbt(int, const void*);\n#pragma intrinsic(__dcbt)\n', '__dcbt(0, p);', ()),
    'volatile_load':    ('emits', '', '*(volatile int*)p;', ()),
    'debugbreak':       ('emits', 'extern "C" void __debugbreak(void);\n#pragma intrinsic(__debugbreak)\n',
                         '__debugbreak();', ()),
}


# The matched control is `;` with the same declarations, except where the construct is a marker inside a larger frame.
CONTROL_TEXT = {'try_label': '__try { ; } __except (1) { }'}


def slots(host):
    return len(re.findall(r'@\d+@', HOSTS[host]))


def source(host, slot=None, construct='empty', decl=None):
    """The file for one probe. slot None: every slot empty (no statement at all). `decl`: take the declarations of this
    construct instead of the inserted one's: an `empty` with another construct's declarations is that one's control."""
    _, pre, text, _ = CONSTRUCTS[construct]
    if decl is not None:
        pre, text = CONSTRUCTS[decl][1], CONTROL_TEXT.get(decl, text)
    body = re.sub(r' *@(\d+)@\n', lambda m: '    ' + text + '\n' if slot is not None and int(m[1]) == slot else '', HOSTS[host])
    return PRE + pre + body
