# self_lite.py — SELF-Lite v2 (live self-coding + persistence)
# Run: python self_lite.py demo.self

import re
from dataclasses import dataclass
from typing import Any, List, Dict, Optional, Tuple

TOKEN_SPEC = [
    ("NUMBER",   r"\d+(\.\d+)?"),
    ("STRING",   r'"([^"\\]|\\.)*"'),
    ("ARROW",    r"=>"),
    ("LE",       r"<="),
    ("GE",       r">="),
    ("EQ",       r"=="),
    ("NE",       r"!="),
    ("LT",       r"<"),
    ("GT",       r">"),
    ("ASSIGN",   r"="),
    ("PLUS",     r"\+"),
    ("MINUS",    r"-"),
    ("STAR",     r"\*"),
    ("SLASH",    r"/"),
    ("LPAREN",   r"\("),
    ("RPAREN",   r"\)"),
    ("COMMA",    r","),
    ("AT",       r"@"),
    ("NEWLINE",  r"\n"),
    ("SKIP",     r"[ \t\r]+"),
    ("IDENT",    r"[A-Za-z_][A-Za-z0-9_]*"),
    ("MISMATCH", r"."),
]
TOK_RE = re.compile("|".join(f"(?P<{n}>{p})" for n, p in TOKEN_SPEC))
KEYWORDS = {"fn", "if", "then", "else", "let", "true", "false"}

@dataclass
class Tok:
    typ: str
    val: str
    pos: int

def tokenize(src: str) -> List[Tok]:
    toks: List[Tok] = []
    for m in TOK_RE.finditer(src):
        typ = m.lastgroup
        val = m.group()
        pos = m.start()
        if typ in ("SKIP", "NEWLINE"):
            continue
        if typ == "IDENT" and val in KEYWORDS:
            typ = val.upper()
        if typ == "MISMATCH":
            raise SyntaxError(f"Unexpected char {val!r} at {pos}")
        toks.append(Tok(typ, val, pos))
    toks.append(Tok("EOF", "", len(src)))
    return toks

@dataclass class Node: ...
@dataclass class Num(Node): v: float
@dataclass class Str(Node): v: str
@dataclass class Bool(Node): v: bool
@dataclass class Var(Node): name: str
@dataclass class BinOp(Node): op: str; a: Node; b: Node
@dataclass class IfExpr(Node): cond: Node; t: Node; f: Node
@dataclass class LetExpr(Node): name: str; value: Node; body: Node
@dataclass class CallExpr(Node): fn: str; args: List[Node]
@dataclass class FnDef(Node): name: str; params: List[str]; body: Node
@dataclass class Program(Node): fns: List[FnDef]; exprs: List[Node]

class Parser:
    def __init__(self, toks: List[Tok]):
        self.toks = toks
        self.i = 0

    def cur(self) -> Tok:
        return self.toks[self.i]

    def match(self, *typs: str) -> bool:
        return self.cur().typ in typs

    def eat(self, typ: str) -> Tok:
        t = self.cur()
        if t.typ != typ:
            raise SyntaxError(f"Expected {typ}, got {t.typ} at {t.pos}")
        self.i += 1
        return t

    def parse_program(self) -> "Program":
        fns: List[FnDef] = []
        exprs: List[Node] = []
        while not self.match("EOF"):
            if self.match("FN"):
                fns.append(self.parse_fn_def())
            else:
                exprs.append(self.parse_expr())
        return Program(fns=fns, exprs=exprs)

    def parse_fn_def(self) -> FnDef:
        self.eat("FN")
        name = self.eat("IDENT").val
        self.eat("LPAREN")
        params: List[str] = []
        if not self.match("RPAREN"):
            params.append(self.eat("IDENT").val)
            while self.match("COMMA"):
                self.eat("COMMA")
                params.append(self.eat("IDENT").val)
        self.eat("RPAREN")
        self.eat("ARROW")
        body = self.parse_expr()
        return FnDef(name=name, params=params, body=body)

    def parse_expr(self) -> Node:
        if self.match("LET"):
            return self.parse_let()
        if self.match("IF"):
            return self.parse_if()
        return self.parse_cmp()

    def parse_let(self) -> Node:
        self.eat("LET")
        name = self.eat("IDENT").val
        self.eat("ASSIGN")
        value = self.parse_expr()
        body = self.parse_expr()
        return LetExpr(name=name, value=value, body=body)

    def parse_if(self) -> Node:
        self.eat("IF")
        cond = self.parse_expr()
        self.eat("THEN")
        t = self.parse_expr()
        self.eat("ELSE")
        f = self.parse_expr()
        return IfExpr(cond=cond, t=t, f=f)

    def parse_cmp(self) -> Node:
        n = self.parse_add()
        while self.match("LE", "GE", "LT", "GT", "EQ", "NE"):
            op = self.cur().typ
            self.i += 1
            r = self.parse_add()
            n = BinOp(op=op, a=n, b=r)
        return n

    def parse_add(self) -> Node:
        n = self.parse_mul()
        while self.match("PLUS", "MINUS"):
            op = self.cur().typ
            self.i += 1
            r = self.parse_mul()
            n = BinOp(op=op, a=n, b=r)
        return n

    def parse_mul(self) -> Node:
        n = self.parse_unary()
        while self.match("STAR", "SLASH"):
            op = self.cur().typ
            self.i += 1
            r = self.parse_unary()
            n = BinOp(op=op, a=n, b=r)
        return n

    def parse_unary(self) -> Node:
        if self.match("MINUS"):
            self.eat("MINUS")
            return BinOp(op="NEG", a=Num(0.0), b=self.parse_unary())
        return self.parse_primary()

    def parse_primary(self) -> Node:
        t = self.cur()
        if t.typ == "NUMBER":
            self.i += 1
            return Num(float(t.val))
        if t.typ == "STRING":
            self.i += 1
            s = bytes(t.val[1:-1], "utf-8").decode("unicode_escape")
            return Str(s)
        if t.typ == "TRUE":
            self.i += 1
            return Bool(True)
        if t.typ == "FALSE":
            self.i += 1
            return Bool(False)
        if t.typ == "IDENT":
            name = t.val
            self.i += 1
            if self.match("LPAREN"):
                self.eat("LPAREN")
                args: List[Node] = []
                if not self.match("RPAREN"):
                    args.append(self.parse_expr())
                    while self.match("COMMA"):
                        self.eat("COMMA")
                        args.append(self.parse_expr())
                self.eat("RPAREN")
                return CallExpr(fn=name, args=args)
            return Var(name)
        if t.typ == "LPAREN":
            self.eat("LPAREN")
            n = self.parse_expr()
            self.eat("RPAREN")
            return n
        raise SyntaxError(f"Unexpected token {t.typ} at {t.pos}")

def extract_at_blocks(src: str) -> Tuple[str, Dict[str, str]]:
    out: List[str] = []
    blocks: Dict[str, str] = {}
    i = 0
    n = 0
    while i < len(src):
        if i + 1 < len(src) and src[i] == "@" and src[i + 1] == "{":
            j = i + 2
            depth = 1
            start_inner = j
            while j < len(src) and depth > 0:
                if src[j] == "{":
                    depth += 1
                elif src[j] == "}":
                    depth -= 1
                    if depth == 0:
                        end_inner = j
                        break
                j += 1
            else:
                raise SyntaxError("Unclosed @{...} block")
            inner = src[start_inner:end_inner].strip()
            marker = f"__AT{n}__"
            blocks[marker] = inner
            out.append(f"\"{marker}\"")
            n += 1
            i = end_inner + 1
        else:
            out.append(src[i])
            i += 1
    return "".join(out), blocks

class Env:
    def __init__(self, parent: Optional["Env"] = None):
        self.parent = parent
        self.vars: Dict[str, Any] = {}

    def get(self, k: str) -> Any:
        if k in self.vars:
            return self.vars[k]
        if self.parent:
            return self.parent.get(k)
        raise NameError(f"Undefined name: {k}")

    def set(self, k: str, v: Any) -> None:
        self.vars[k] = v

class SelfRuntime:
    def __init__(self):
        self.global_env = Env()
        self.functions: Dict[str, FnDef] = {}
        self.at_blocks: Dict[str, str] = {}
        self.global_env.set("print", lambda *xs: print(*xs))
        self.global_env.set("call", self._builtin_call)
        self.global_env.set("forge", self._builtin_forge)
        self.global_env.set("persist", self._builtin_persist)
        self.global_env.set("load", self._builtin_load)

    def load_source(self, src: str) -> Program:
        src2, blocks = extract_at_blocks(src)
        self.at_blocks.update(blocks)
        prog = Parser(tokenize(src2)).parse_program()
        for fn in prog.fns:
            self.functions[fn.name] = fn
        return prog

    def run_program(self, prog: Program) -> Any:
        last = None
        for e in prog.exprs:
            last = self.eval(e, Env(self.global_env))
        return last

    def eval(self, n: Node, env: Env) -> Any:
        if isinstance(n, Num): return n.v
        if isinstance(n, Str): return n.v
        if isinstance(n, Bool): return n.v
        if isinstance(n, Var): return env.get(n.name)

        if isinstance(n, BinOp):
            a = self.eval(n.a, env)
            b = self.eval(n.b, env)
            return self._binop(n.op, a, b)

        if isinstance(n, IfExpr):
            c = self.eval(n.cond, env)
            return self.eval(n.t if c else n.f, env)

        if isinstance(n, LetExpr):
            v = self.eval(n.value, env)
            env2 = Env(env)
            env2.set(n.name, v)
            return self.eval(n.body, env2)

        if isinstance(n, CallExpr):
            if n.fn in ("print", "call", "forge", "persist", "load"):
                f = env.get(n.fn)
                args = [self.eval(a, env) for a in n.args]
                return f(*args)
            return self._call_user(n.fn, [self.eval(a, env) for a in n.args])

        raise TypeError(f"Unknown AST node: {n}")

    def _binop(self, op: str, a: Any, b: Any) -> Any:
        if op == "PLUS": return a + b
        if op == "MINUS": return a - b
        if op == "STAR": return a * b
        if op == "SLASH": return a / b
        if op == "NEG": return a - b
        if op == "LE": return a <= b
        if op == "GE": return a >= b
        if op == "LT": return a < b
        if op == "GT": return a > b
        if op == "EQ": return a == b
        if op == "NE": return a != b
        raise ValueError(f"Unknown operator: {op}")

    def _call_user(self, name: str, args: List[Any]) -> Any:
        if name not in self.functions:
            raise NameError(f"Undefined function: {name}")
        fn = self.functions[name]
        if len(args) != len(fn.params):
            raise TypeError(f"{name} expects {len(fn.params)} args, got {len(args)}")
        local = Env(self.global_env)
        for p, v in zip(fn.params, args):
            local.set(p, v)
        for b in ("print", "call", "forge", "persist", "load"):
            local.set(b, self.global_env.get(b))
        return self.eval(fn.body, local)

    def _builtin_call(self, fn_name: Any, *args: Any) -> Any:
        if not isinstance(fn_name, str):
            raise TypeError("call(name, ...) requires name as string")
        return self._call_user(fn_name, list(args))

    def _builtin_forge(self, name: Any, code_marker: Any) -> str:
        if not isinstance(name, str):
            raise TypeError("forge(name, code) requires name as string")
        if not isinstance(code_marker, str):
            raise TypeError("forge(name, code) requires code marker string from @{...}")
        if code_marker not in self.at_blocks:
            raise ValueError(f"Unknown code marker: {code_marker}")
        inner_src = self.at_blocks[code_marker]
        self.load_source(inner_src)
        if name not in self.functions:
            raise NameError(f"forge loaded code, but function '{name}' not defined inside it")
        return f"forged:{name}"

    def _builtin_persist(self, filename: Any, code_marker: Any) -> str:
        if not isinstance(filename, str):
            raise TypeError("persist(filename, code) filename must be string")
        if not isinstance(code_marker, str):
            raise TypeError("persist(filename, code) code must be marker string from @{...}")
        if code_marker not in self.at_blocks:
            raise ValueError(f"Unknown code marker: {code_marker}")
        inner_src = self.at_blocks[code_marker]
        with open(filename, "w", encoding="utf-8") as f:
            f.write(inner_src.strip() + "\n")
        return f"persisted:{filename}"

    def _builtin_load(self, filename: Any) -> str:
        if not isinstance(filename, str):
            raise TypeError("load(filename) filename must be string")
        with open(filename, "r", encoding="utf-8") as f:
            src = f.read()
        self.load_source(src)
        return f"loaded:{filename}"

def run_file(path: str) -> None:
    rt = SelfRuntime()
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    prog = rt.load_source(src)
    rt.run_program(prog)

if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        print("Usage: python self_lite.py program.self")
        raise SystemExit(2)
    run_file(sys.argv[1])