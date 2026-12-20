"""Shared helpers of the marker probes: compile a synthetic source (stock or traced), read its code, read the trace.

Local only. The compile cache and remote tracing are off, and every temporary file goes to marker-probes/_tmp.
c2scope's tools are imported read-only (run python with -B, or its tools/__pycache__ would be written).
"""
import collections, copy, os, re, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
C2 = Path(os.environ.get('C2SCOPE_ROOT', HERE.parents[2])).resolve()
VC = C2 / 'work/toolchain/c2-14.00.6251-xbox360/VC'
CL = VC / 'Bin/cl.exe'
TMP = HERE / '_tmp'
TMP.mkdir(exist_ok=True)

sys.dont_write_bytecode = True
for k in [k for k in os.environ if k.startswith(('C2TRACE_', 'C2FORCE', 'C2FEED')) or k in ('CL', '_CL_')]:
    del os.environ[k]                                        # nothing from the caller's shell may change a compile
os.environ.update(CCACHE='0', C2TRACE_REMOTE='0', C2_BUILD='6251', PYTHONDONTWRITEBYTECODE='1',
                  TEMP=str(TMP), TMP=str(TMP), INCLUDE=str(VC / 'INCLUDE/xbox'))
tempfile.tempdir = str(TMP)
sys.path.insert(0, str(C2 / 'tools'))
import capstone                                               # noqa: E402

BASE_FLAGS = ('/TP', '/O2')
_cs = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64 | capstone.CS_MODE_BIG_ENDIAN)

# ---------------------------------------------------------------- compiling
def workdir():
    return Path(tempfile.mkdtemp(prefix='m_', dir=TMP))


def stock(text, flags=(), keep=None):
    """Compile `text` with the unpatched cl. -> (COFF bytes | None, compiler output)"""
    d = Path(keep) if keep else workdir()
    d.mkdir(parents=True, exist_ok=True)
    try:
        (d / 'probe.cpp').write_text(text, newline='\n')
        p = subprocess.run([str(CL), '/nologo', '/c', *BASE_FLAGS, *flags, '/Fo' + str(d / 'probe.obj'), 'probe.cpp'],
                           cwd=d, capture_output=True, text=True, errors='replace', timeout=300)
        return (None if p.returncode else (d / 'probe.obj').read_bytes()), (p.stdout + p.stderr).strip()
    finally:
        if not keep:
            shutil.rmtree(d, ignore_errors=True)


def symbols(obj):
    """[(name, value, section, storage class)] of a COFF object."""
    _, _, _, off, n, _, _ = struct.unpack_from('<HHIIIHH', obj)
    strs, out, k = off + 18 * n, [], 0
    while k < n:
        raw, val, sec, _, cls, aux = struct.unpack_from('<8sIhHBB', obj, off + 18 * k)
        name = raw.rstrip(b'\0') if raw[:4] != bytes(4) else obj[strs + struct.unpack_from('<I', raw, 4)[0]:].split(b'\0')[0]
        out.append((name.decode('latin-1'), val, sec, cls))
        k += 1 + aux
    return out


def code(obj, func='probe'):
    """(words, {word index: relocation type}) of `func`, from its symbol to the next function or the section's end."""
    syms = symbols(obj)
    val, sec = next((v, s) for n, v, s, c in syms if s > 0 and c in (2, 3) and (n == func or n.startswith('?%s@' % func)))
    end = min([v for n, v, s, c in syms if s == sec and v > val and c == 2] or [None], key=lambda x: x or 0)
    opt = struct.unpack_from('<H', obj, 16)[0]
    h = 20 + opt + 40 * (sec - 1)
    size, off, rel = struct.unpack_from('<III', obj, h + 16)
    end = size if end is None else end
    words = struct.unpack_from('>%dI' % ((end - val) // 4), obj, off + val)
    relocs = {}
    for i in range(struct.unpack_from('<H', obj, h + 32)[0]):
        va, _, typ = struct.unpack_from('<IIH', obj, rel + 10 * i)
        if typ & 0xff != 0x12 and val <= va < end:
            relocs[(va - val) // 4] = typ & 0xff
    return words, relocs


def disasm(words, relocs=None):
    out = []
    for i, w in enumerate(words):
        ins = next(_cs.disasm(struct.pack('>I', w), 4 * i), None)
        s = ('%s %s' % (ins.mnemonic, ins.op_str)).strip() if ins else '.long 0x%08x' % w
        out.append(s + ('  ; reloc %x' % relocs[i] if relocs and i in relocs else ''))
    return out


# ---------------------------------------------------------------- classifying a change
def is_branch(w):
    """b, bc, bclr, bcctr; calls (LK set) are not block ends and are handled with the plain instructions"""
    op = w >> 26
    return not w & 1 and (op in (16, 18) or op == 19 and w >> 1 & 0x3ff in (16, 528))


def flow(words):
    """The control-flow shape: (block number, kind with condition, target block) of every branch. Independent of
    instruction order inside blocks and of block lengths."""
    n, cuts, br = len(words), {0}, []
    for i, w in enumerate(words):
        if is_branch(w):
            op, t = w >> 26, None
            if op == 16:
                t = i + (((w & 0xfffc) ^ 0x8000) - 0x8000) // 4
            elif op == 18:
                t = i + (((w & 0x3fffffc) ^ 0x2000000) - 0x2000000) // 4
            cuts |= {i + 1} | ({t} if t is not None and 0 <= t < n else set())
            br.append((i, w & 0xffe00000 if op in (16, 19) else op, t))
    starts = sorted(c for c in cuts if c < n)
    block = lambda i: sum(1 for c in starts if c <= i) - 1
    return tuple((block(i), k, block(t) if t is not None and 0 <= t < n else t) for i, k, t in br), starts


def plain(w):
    """The word without a branch displacement (it moves with the length of other blocks)"""
    op = w >> 26
    return w & 0xffff0003 if op == 16 else w & 0xfc000003 if op == 18 else w


def classify(a, b):
    """What changed from code a to code b (each (words, relocs)). Ordered from no change to the largest:
      same         identical words and relocations
      order        every basic block holds the same instructions, in another order; the same control flow
      order-cross  the same instructions in all and the same control flow, but some moved to another block
      operands     the same control flow and mnemonics; registers, offsets or constants differ
      ops          the same control flow, other instructions (added, removed or replaced)
      flow         another control-flow shape"""
    if a == b:
        return 'same'
    (wa, ra), (wb, rb) = a, b
    (fa, sa), (fb, sb) = flow(wa), flow(wb)
    if fa != fb or len(sa) != len(sb):
        return 'flow'
    item = lambda w, r: [(plain(x), r.get(i)) for i, x in enumerate(w)]
    ia, ib, C = item(wa, ra), item(wb, rb), collections.Counter
    if C(ia) == C(ib):
        cut = lambda x, s: [C(x[p:q]) for p, q in zip(s, s[1:] + [len(x)])]
        return 'order' if cut(ia, sa) == cut(ib, sb) else 'order-cross'
    mn = lambda w: C(x.split()[0] for x in disasm(w))
    return 'operands' if mn(wa) == mn(wb) else 'ops'


# ---------------------------------------------------------------- tracing
# c2scope's names for the passes (tools/c2builds/14.00.6251-xbox360.json), in the order they run. Globregs is left out:
# cl stops with C1001 when the extended dump is taken at its entry.
PASSES = ['dop2_PreLowerGlobalOpts', 'dop2_Codegen', 'dop2_PostLowerPreRegAllocGlobalOpts', 'FgEarlyTailDup',
          'Color', 'dop2_CodegenUpdate', 'dop2_PostCodegenFlowOpts', 'dop2_PreEncode', 'dop2_FinalFlowOpts', 'FgCodeMotion',
          'dop2_CodegenFinish', 'MscClean', 'dop2_EncodeAndRelated', 'EncEmitFunc']
SPEC = '=g10922df0>0>0>4$,g10922df0>0>8>0>0x1c%+'          # function name; the tuple stream, non-instructions included
NODE_OPS = {0x2f5: 'SIDEEFFECT', 0x2f8: 'op2f8', 0x305: 'op305', 0x314: 'USERLABEL'}


def trace(text, func='probe', flags=(), keep=None, extra=()):
    """-> dict(passes=[(pass, [IL lines])], funcs=c2sched.parse(..), obj=traced object bytes, extra=[(k, values)])"""
    import c2trace, c2sched
    NS = len(c2sched.HOOKS)
    d = Path(keep) if keep else workdir()
    d.mkdir(parents=True, exist_ok=True)
    try:
        (d / 'probe.cpp').write_text(text, newline='\n')
        hooks = list(c2sched.HOOKS) + ['@%s@4%s' % (p, SPEC) for p in PASSES] + list(extra)
        _, _, rc, out, log = c2trace.run_trace(str(d / 'probe.cpp'), hooks, [*BASE_FLAGS, *flags], keep=str(d), quiet=True,
                                               func=func)
        if rc:
            raise RuntimeError('cl %d\n%s' % (rc, out))
        obj = (d / 'probe.obj').read_bytes()
    finally:
        if not keep:
            shutil.rmtree(d, ignore_errors=True)
    passes, ex, cur, sched, on = [], [], None, [], True
    for ln in log.splitlines():
        if ln.startswith('T '):
            if cur is not None:
                cur.append(ln[2:])
        elif ln[:2] in ('E ', 'X '):
            head, _, rest = ln.partition('|')
            k, cur = int(head.split()[3]), None
            on = k < NS
            if ln[0] == 'E' and NS <= k < NS + len(PASSES):
                cur = []
                passes.append((PASSES[k - NS], cur))
            elif ln[0] == 'E' and k >= NS + len(PASSES):
                ex.append((k - NS - len(PASSES), c2trace._split(rest)))
        if on or ln.startswith('#'):
            sched.append(ln)
    return dict(passes=passes, funcs=c2sched.parse('\n'.join(sched), func), obj=obj, extra=ex)


def opcode(line):
    """(kind letter, tuple, opcode text) of an IL line"""
    f = line.split()
    op = next((x for x in f[2:] if re.match(r'op[0-9a-f]{3}\b|[A-Za-z]', x)), '')
    return f[0], f[1] if len(f) > 1 else '', op


def regions(tr, run=-1):
    """The regions of one Schedule run (schedwant.Region); run 0 is before register allocation, -1 the last"""
    name, pre, post, regs = tr['funcs'][run]
    import c2sched, schedwant as W
    txt = c2sched.instr_text(pre)
    return [W.Region(r, txt) for r in regs]


def order(reg):
    return [reg.N[t]['lex'] for t in reg.order]


def replay(reg, drop=()):
    """The Xenon model's issue order (tuples), optionally with the nodes `drop` taken out of the DAG. The model reads two
    values from the trace that still count a dropped node: the height of a node without successors (1 in an untouched
    region) and the earliest cycle of a node without predecessors (0). Both are reset for the nodes that only had
    dropped neighbours. Edges that the compiler left out because the dropped node implied them are NOT put back."""
    r = copy.copy(reg)
    r.N = {t: dict(n) for t, n in reg.N.items() if t not in drop}
    edges = [e for e in reg.edges if e[0] not in drop and e[1] not in drop]
    if drop:
        has_succ, has_pred = {e[0] for e in edges}, {e[1] for e in edges if e[0] in r.N}
        for a, b, *_ in reg.edges:
            if b in drop and a in r.N and a not in has_succ:
                r.N[a]['ht'] = 1
                import schedwant as W
                r.N[a]['prio'] = W._prio(1, 0, r.N[a]['fl'])
                r.N[a]['ns'] = 0
            if a in drop and b in r.N and b not in has_pred:
                r.N[b]['est'] = 0
    return list(r.replay(edges)[0])


def lead_words(obj, func='probe'):
    """Data words in front of the function's entry in its own section (a function with SEH has two)"""
    return next(v for n, v, s, c in symbols(obj) if s > 0 and c == 2 and n.startswith('?%s@' % func)) // 4
