from __future__ import annotations

from ir import IRProgram, IRFunction, INT, INT_ARR, is_const
from regalloc import analyze
from jvm_classfile import ClassFile, Code, Label, V_INT, v_obj, ACC_PUBLIC, ACC_STATIC, ACC_FINAL, ACC_SUPER

ARR = "ImmutableIntArray"
ARR_DESC = "L" + ARR + ";"
FAIL_EXC = "java/lang/IllegalStateException"


def desc_of(ty: str) -> str:
    return ARR_DESC if ty == INT_ARR else "I"


def vtype_of(ty: str):
    return v_obj(ARR) if ty == INT_ARR else V_INT


class ReturnShape:

    def __init__(self, cls_name: str, fn: IRFunction, record_returns: bool):
        self.fn = fn
        n = len(fn.returns)
        if n == 1:
            self.kind = "single"
            self.desc = desc_of(fn.returns[0][1])
        elif record_returns or any(t == INT_ARR for _, t in fn.returns):
            self.kind = "record"
            self.record = f"{cls_name}${fn.name}Result"
            self.desc = f"L{self.record};"
        else:
            self.kind = "tuple"
            self.desc = "[I"


def method_desc(fn: IRFunction, shape: ReturnShape) -> str:
    return "(" + "".join(desc_of(t) for _, t in fn.params) + ")" + shape.desc


def gen_record_class(shape: ReturnShape) -> bytes:
    cf = ClassFile(shape.record)
    for name, ty in shape.fn.returns:
        cf.add_field(ACC_PUBLIC | ACC_FINAL, name, desc_of(ty))
    ctor_desc = "(" + "".join(desc_of(t) for _, t in shape.fn.returns) + ")V"
    locals_types = [v_obj(shape.record)] + [vtype_of(t) for _, t in shape.fn.returns]
    c = Code(cf.cp, locals_types)
    c.aload(0)
    c.invokespecial("java/lang/Object", "<init>", "()V")
    slot = 1
    for name, ty in shape.fn.returns:
        c.aload(0)
        (c.aload if ty == INT_ARR else c.iload)(slot)
        c.putfield(shape.record, name, desc_of(ty))
        slot += 1
    c.simple("return")
    cf.add_method(ACC_PUBLIC, "<init>", ctor_desc, c)
    return cf.to_bytes()


class FunctionEmitter:
    def __init__(self, cf: ClassFile, cls_name: str, fn: IRFunction, shapes: dict, program: IRProgram):
        self.cf, self.cls, self.fn, self.shapes, self.program = cf, cls_name, fn, shapes, program
        self.types = fn.var_types()
        self.slot = {}
        self.vtypes = []
        for name, ty in fn.params + fn.returns + fn.locals:
            self._alloc(name, ty)
        _, colors, _ = analyze(fn)
        color_slot = {}
        for t in sorted(colors, key=lambda x: (colors[x], int(x[2:]))):
            c = colors[t]
            if c not in color_slot:
                color_slot[c] = len(self.vtypes)
                self.vtypes.append(vtype_of(self.types[t]))
            self.slot[t] = color_slot[c]
        self.code = Code(cf.cp, self.vtypes)
        self.labels = {b.label: Label(b.label) for b in fn.blocks}

    def _alloc(self, name, ty):
        self.slot[name] = len(self.vtypes)
        self.vtypes.append(vtype_of(ty))

    def load(self, x):
        if is_const(x):
            self.code.push_int(x)
        elif self.types[x] == INT_ARR:
            self.code.aload(self.slot[x])
        else:
            self.code.iload(self.slot[x])

    def store(self, name):
        (self.code.astore if self.types[name] == INT_ARR else self.code.istore)(self.slot[name])

    def push_bool(self, emit_branch_to_true):
        c = self.code
        t, e = Label(), Label()
        emit_branch_to_true(t)
        c.push_int(0)
        c.goto(e)
        c.place(t, [])
        c.push_int(1)
        c.place(e, [V_INT])

    def emit(self):
        c = self.code
        fixed = len(self.fn.params)
        for slot in range(fixed, len(self.vtypes)):
            if self.vtypes[slot] == V_INT:
                c.push_int(0)
                c.istore(slot)
            else:
                c.push_int(0)
                c.newarray_int()
                c.invokestatic(ARR, "of", "([I)" + ARR_DESC)
                c.astore(slot)
        blocks = self.fn.blocks
        for k, block in enumerate(blocks):
            c.place(self.labels[block.label], [])
            nxt = blocks[k + 1].label if k + 1 < len(blocks) else None
            for ins in block.instrs:
                self.instr(ins, nxt)
        shape = self.shapes[self.fn.name]
        self.cf.add_method(ACC_PUBLIC | ACC_STATIC, self.fn.name, method_desc(self.fn, shape), c)

    def instr(self, ins, nxt):
        c, op = self.code, ins.op
        if op == "mov":
            self.load(ins.args[0]); self.store(ins.dsts[0])
        elif op == "copy":
            self.load(ins.args[0]); self.store(ins.dsts[0])            
        elif op == "bin":
            self.binop(ins)
        elif op == "neg":
            self.load(ins.args[0]); c.simple("ineg"); self.store(ins.dsts[0])
        elif op == "not":
            self.load(ins.args[0])
            self.push_bool_from_stack_zero()
            self.store(ins.dsts[0])
        elif op == "aload":
            self.load(ins.args[0]); self.load(ins.args[1])
            c.invokevirtual(ARR, "get", "(I)I")
            self.store(ins.dsts[0])
        elif op == "astore":                                           
            self.load(ins.args[0]); self.load(ins.args[1]); self.load(ins.args[2])
            c.invokevirtual(ARR, "with", "(II)" + ARR_DESC)
            self.store(ins.dsts[0])
        elif op == "len":
            self.load(ins.args[0])
            c.invokevirtual(ARR, "length", "()I")
            self.store(ins.dsts[0])
        elif op == "call":
            self.call(ins)
        elif op == "jump":
            if ins.targets[0] != nxt:
                c.goto(self.labels[ins.targets[0]])
        elif op == "br":
            self.load(ins.args[0])
            t, f = ins.targets
            if t == nxt:
                c.ifeq(self.labels[f])
            elif f == nxt:
                c.ifne(self.labels[t])
            else:
                c.ifne(self.labels[t]); c.goto(self.labels[f])
        elif op == "ret":
            self.ret(ins)
        elif op == "fail":
            c.new(FAIL_EXC); c.simple("dup")
            c.push_string(ins.callee)
            c.invokespecial(FAIL_EXC, "<init>", "(Ljava/lang/String;)V")
            c.simple("athrow")
        else:
            raise ValueError(f"jvmgen: неизвестная операция IR {op!r}")

    def push_bool_from_stack_zero(self):
        self.push_bool(lambda lab: self.code.ifeq(lab))

    def binop(self, ins):
        c, o = self.code, ins.operator
        self.load(ins.args[0]); self.load(ins.args[1])
        arith = {"+": "iadd", "-": "isub", "*": "imul", "/": "idiv"}
        if o in arith:
            c.simple(arith[o])
        else:
            self.push_bool(lambda lab: c.if_icmp(o, lab))
        self.store(ins.dsts[0])

    def call(self, ins):
        c = self.code
        callee = self.program.get(ins.callee)
        shape = self.shapes[callee.name]
        for a in ins.args:
            self.load(a)
        c.invokestatic(self.cls, callee.name, method_desc(callee, shape))
        if shape.kind == "single":
            self.store(ins.dsts[0])
            return
        for k, (d, (rname, rty)) in enumerate(zip(ins.dsts, callee.returns)):
            c.simple("dup")
            if shape.kind == "tuple":
                c.push_int(k); c.simple("iaload")
            else:
                c.getfield(shape.record, rname, desc_of(rty))
            self.store(d)
        c.simple("pop")

    def ret(self, ins):
        c = self.code
        shape = self.shapes[self.fn.name]
        args = ins.args
        if shape.kind == "single":
            self.load(args[0])
            c.simple("areturn" if self.fn.returns[0][1] == INT_ARR else "ireturn")
        elif shape.kind == "tuple":
            c.push_int(len(args)); c.newarray_int()
            for k, a in enumerate(args):
                c.simple("dup"); c.push_int(k); self.load(a); c.simple("iastore")
            c.simple("areturn")
        else:
            c.new(shape.record); c.simple("dup")
            for a in args:
                self.load(a)
            ctor = "(" + "".join(desc_of(t) for _, t in self.fn.returns) + ")V"
            c.invokespecial(shape.record, "<init>", ctor)
            c.simple("areturn")


def generate_classes(program: IRProgram, class_name: str, record_returns: bool = False) -> dict:
    shapes = {fn.name: ReturnShape(class_name, fn, record_returns) for fn in program.functions}
    cf = ClassFile(class_name)
    for fn in program.functions:
        FunctionEmitter(cf, class_name, fn, shapes, program).emit()
    files = {class_name + ".class": cf.to_bytes()}
    for fn in program.functions:
        sh = shapes[fn.name]
        if sh.kind == "record":
            files[sh.record + ".class"] = gen_record_class(sh)
    return files
