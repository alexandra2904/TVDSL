from __future__ import annotations

import struct

MAJOR = 52

ACC_PUBLIC, ACC_STATIC, ACC_FINAL, ACC_SUPER = 0x0001, 0x0008, 0x0010, 0x0020

V_INT = ("I",)


def v_obj(internal_name: str):
    return ("L", internal_name)


class ConstPool:
    def __init__(self):
        self.entries = []          
        self.index = {}
        self.count = 1

    def _add(self, key, data: bytes) -> int:
        if key in self.index:
            return self.index[key]
        idx = self.count
        self.entries.append(data)
        self.index[key] = idx
        self.count += 1
        return idx

    def utf8(self, s: str) -> int:
        b = s.encode("utf-8")      
        return self._add(("u", s), b"\x01" + struct.pack(">H", len(b)) + b)

    def integer(self, v: int) -> int:
        return self._add(("i", v), b"\x03" + struct.pack(">i", v))

    def cls(self, name: str) -> int:
        return self._add(("c", name), b"\x07" + struct.pack(">H", self.utf8(name)))

    def string(self, s: str) -> int:
        return self._add(("s", s), b"\x08" + struct.pack(">H", self.utf8(s)))

    def name_and_type(self, name: str, desc: str) -> int:
        return self._add(("nt", name, desc),
                         b"\x0c" + struct.pack(">HH", self.utf8(name), self.utf8(desc)))

    def _ref(self, tag: int, owner: str, name: str, desc: str) -> int:
        return self._add((tag, owner, name, desc),
                         bytes([tag]) + struct.pack(">HH", self.cls(owner), self.name_and_type(name, desc)))

    def field(self, owner, name, desc):
        return self._ref(9, owner, name, desc)

    def method(self, owner, name, desc):
        return self._ref(10, owner, name, desc)

    def to_bytes(self) -> bytes:
        return struct.pack(">H", self.count) + b"".join(self.entries)


def _stack_effect_desc(desc: str):
    args, ret = desc[1:].split(")")
    n, i = 0, 0
    while i < len(args):
        c = args[i]
        if c == "L":
            i = args.index(";", i)
        elif c == "[":
            while args[i] == "[":
                i += 1
            if args[i] == "L":
                i = args.index(";", i)
        n += 1
        i += 1
    return n, 0 if ret == "V" else 1


class Label:
    def __init__(self, name=""):
        self.name = name
        self.offset = None


class Code:

    def __init__(self, cp: ConstPool, locals_types: list):
        self.cp = cp
        self.locals_types = locals_types       
        self.buf = bytearray()
        self.fixups = []                       
        self.frames = []                       
        self.depth = 0
        self.max_depth = 0

    def _adj(self, delta):
        self.depth += delta
        self.max_depth = max(self.max_depth, self.depth)

    def op(self, byte, delta=0):
        self.buf.append(byte)
        self._adj(delta)

    def op_u1(self, byte, arg, delta=0):
        self.buf += bytes([byte, arg & 0xFF])
        self._adj(delta)

    def op_u2(self, byte, arg, delta=0):
        self.buf += bytes([byte]) + struct.pack(">H", arg)
        self._adj(delta)

    def push_int(self, v: int):
        if -1 <= v <= 5:
            self.op(0x03 + v, 1)                       
        elif -128 <= v <= 127:
            self.op_u1(0x10, v, 1)                     
        elif -32768 <= v <= 32767:
            self.buf += bytes([0x11]) + struct.pack(">h", v)   
            self._adj(1)
        else:
            idx = self.cp.integer(v)
            if idx < 256:
                self.op_u1(0x12, idx, 1)               
            else:
                self.op_u2(0x13, idx, 1)               

    def push_string(self, s: str):
        idx = self.cp.string(s)
        if idx < 256:
            self.op_u1(0x12, idx, 1)
        else:
            self.op_u2(0x13, idx, 1)

    def _local(self, short_base, long_op, slot, delta):
        if slot <= 3:
            self.op(short_base + slot, delta)
        elif slot < 256:
            self.op_u1(long_op, slot, delta)
        else:
            self.buf += bytes([0xC4, long_op]) + struct.pack(">H", slot)    
            self._adj(delta)

    def iload(self, slot):  self._local(0x1A, 0x15, slot, 1)
    def aload(self, slot):  self._local(0x2A, 0x19, slot, 1)
    def istore(self, slot): self._local(0x3B, 0x36, slot, -1)
    def astore(self, slot): self._local(0x4B, 0x3A, slot, -1)

    def simple(self, name):
        table = {
            "iadd": (0x60, -1), "isub": (0x64, -1), "imul": (0x68, -1), "idiv": (0x6C, -1),
            "ineg": (0x74, 0), "dup": (0x59, 1), "pop": (0x57, -1), "iaload": (0x2E, -1),
            "iastore": (0x4F, -3), "ireturn": (0xAC, -1), "areturn": (0xB0, -1),
            "athrow": (0xBF, -1), "return": (0xB1, 0), "arraylength": (0xBE, 0),
        }
        byte, delta = table[name]
        self.op(byte, delta)
        if name in ("ireturn", "areturn", "athrow", "return"):
            self.depth = 0

    def newarray_int(self):
        self.op_u1(0xBC, 10, 0)                        

    def new(self, cls):
        self.op_u2(0xBB, self.cp.cls(cls), 1)

    def getfield(self, owner, name, desc):
        self.op_u2(0xB4, self.cp.field(owner, name, desc), 0)

    def putfield(self, owner, name, desc):
        self.op_u2(0xB5, self.cp.field(owner, name, desc), -2)

    def _invoke(self, byte, owner, name, desc, has_this):
        n, r = _stack_effect_desc(desc)
        self.op_u2(byte, self.cp.method(owner, name, desc), -(n + (1 if has_this else 0)) + r)

    def invokestatic(self, owner, name, desc):  self._invoke(0xB8, owner, name, desc, False)
    def invokevirtual(self, owner, name, desc): self._invoke(0xB6, owner, name, desc, True)
    def invokespecial(self, owner, name, desc): self._invoke(0xB7, owner, name, desc, True)

    def jump(self, byte, label: Label, delta):
        pos = len(self.buf)
        self.buf.append(byte)
        self.buf += b"\x00\x00"
        self.fixups.append((pos + 1, pos, label))
        self._adj(delta)

    def goto(self, label):       self.jump(0xA7, label, 0); self.depth = 0
    def ifeq(self, label):       self.jump(0x99, label, -1)
    def ifne(self, label):       self.jump(0x9A, label, -1)
    def if_icmp(self, cond, label):
        code = {"==": 0x9F, "!=": 0xA0, "<": 0xA1, ">=": 0xA2, ">": 0xA3, "<=": 0xA4}[cond]
        self.jump(code, label, -2)

    def place(self, label: Label, stack=()):
        label.offset = len(self.buf)
        if not self.frames or self.frames[-1][0] != label.offset:
            self.frames.append((label.offset, list(stack)))
        self.depth = len(stack)
        self._adj(0)

    def finish(self) -> bytes:
        for at, base, label in self.fixups:
            rel = label.offset - base
            if not -32768 <= rel <= 32767:
                raise ValueError("метод слишком велик для 16-битных смещений переходов")
            self.buf[at:at + 2] = struct.pack(">h", rel)
        return bytes(self.buf)


def _vt(cp: ConstPool, t) -> bytes:
    if t == V_INT:
        return b"\x01"
    return b"\x07" + struct.pack(">H", cp.cls(t[1]))


def code_attribute(cp: ConstPool, code: Code) -> bytes:
    raw = code.finish()
    out = bytearray()
    out += struct.pack(">HH", code.max_depth + 1, len(code.locals_types))
    out += struct.pack(">I", len(raw)) + raw
    out += struct.pack(">H", 0)                              
    attrs = []
    if code.frames:
        smt = bytearray(struct.pack(">H", len(code.frames)))
        prev = -1
        for off, stack in code.frames:
            delta = off - prev - 1
            prev = off
            smt += bytes([255]) + struct.pack(">HH", delta, len(code.locals_types))
            for t in code.locals_types:
                smt += _vt(cp, t)
            smt += struct.pack(">H", len(stack))
            for t in stack:
                smt += _vt(cp, t)
        attrs.append((cp.utf8("StackMapTable"), bytes(smt)))
    out += struct.pack(">H", len(attrs))
    for name_idx, data in attrs:
        out += struct.pack(">HI", name_idx, len(data)) + data
    return bytes(out)


class ClassFile:
    def __init__(self, name: str, access=ACC_PUBLIC | ACC_FINAL | ACC_SUPER, super_name="java/lang/Object"):
        self.name = name
        self.access = access
        self.super_name = super_name
        self.cp = ConstPool()
        self.fields = []
        self.methods = []

    def add_field(self, access, name, desc):
        self.fields.append((access, name, desc))

    def add_method(self, access, name, desc, code: Code):
        self.methods.append((access, name, desc, code))

    def to_bytes(self) -> bytes:
        cp = self.cp
        this_idx, super_idx = cp.cls(self.name), cp.cls(self.super_name)
        body = bytearray()
        body += struct.pack(">HHH", self.access, this_idx, super_idx)
        body += struct.pack(">H", 0)                                     
        body += struct.pack(">H", len(self.fields))
        for access, name, desc in self.fields:
            body += struct.pack(">HHHH", access, cp.utf8(name), cp.utf8(desc), 0)
        body += struct.pack(">H", len(self.methods))
        for access, name, desc, code in self.methods:
            attr = code_attribute(cp, code)
            body += struct.pack(">HHHH", access, cp.utf8(name), cp.utf8(desc), 1)
            body += struct.pack(">HI", cp.utf8("Code"), len(attr)) + attr
        body += struct.pack(">H", 0)                                     
        return b"\xca\xfe\xba\xbe" + struct.pack(">HH", 0, MAJOR) + cp.to_bytes() + bytes(body)
