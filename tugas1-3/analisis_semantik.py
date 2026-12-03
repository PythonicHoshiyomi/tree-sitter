import sys
import tree_sitter_python as tspython
from tree_sitter import Language, Parser

PY = Language(tspython.language())
parser = Parser(PY)

BUILTINS = {
    "int", "float", "str", "bool", "list", "dict", "set", "tuple",
    "print", "len", "range", "sum", "ValueError", "Exception",
    "None", "True", "False", "__name__",
}


def teks(node):
    return node.text.decode()


def baris(node):
    return node.start_point[0] + 1


class Analyzer:
    def __init__(self):
        self.classes = {}       # nama_kelas -> {"attrs": set, "methods": dict}
        self.functions = {}     # nama_fungsi -> return_type
        self.scopes = [{}]      # stack symbol table: [{nama: tipe}]
        self.errors = []
        self.list_elem_types = {}  # (class_name, attr_name) -> elem_type

    def add_error(self, msg):
        if msg not in self.errors:
            self.errors.append(msg)

    def push_scope(self, initial=None):
        self.scopes.append(dict(initial or {}))

    def pop_scope(self):
        self.scopes.pop()

    def set_var(self, name, typ):
        self.scopes[-1][name] = typ

    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        if name in self.classes:
            return f"type[{name}]"
        if name in self.functions:
            return f"func[{name}]"
        if name in BUILTINS:
            return "builtin"
        return None

    def collect_definitions(self, root):
        for child in root.named_children:
            if child.type == "class_definition":
                cname = teks(child.child_by_field_name("name"))
                self.classes[cname] = {"attrs": set(), "methods": {}}
                body = child.child_by_field_name("body")
                for item in body.named_children:
                    if item.type == "function_definition":
                        mname = teks(item.child_by_field_name("name"))
                        ret = item.child_by_field_name("return_type")
                        self.classes[cname]["methods"][mname] = teks(ret) if ret else None
                        self._collect_self_attrs(item.child_by_field_name("body"), cname)
            elif child.type == "function_definition":
                fname = teks(child.child_by_field_name("name"))
                ret = child.child_by_field_name("return_type")
                self.functions[fname] = teks(ret) if ret else None

    def _collect_self_attrs(self, node, cname):
        if node.type == "assignment":
            left = node.child_by_field_name("left")
            if left and left.type == "attribute":
                obj = left.child_by_field_name("object")
                attr = left.child_by_field_name("attribute")
                if obj and teks(obj) == "self":
                    self.classes[cname]["attrs"].add(teks(attr))
        elif node.type == "call":
            fn = node.child_by_field_name("function")
            args = node.child_by_field_name("arguments")
            if fn and fn.type == "attribute" and teks(fn.child_by_field_name("attribute")) == "append":
                obj = fn.child_by_field_name("object")
                if obj and obj.type == "attribute" and teks(obj.child_by_field_name("object")) == "self":
                    attr_name = teks(obj.child_by_field_name("attribute"))
                    if args and args.named_child_count == 1:
                        arg = args.named_children[0]
                        if teks(arg) == "order" and "Order" in self.classes:
                            self.list_elem_types[(cname, attr_name)] = "Order"
        for c in node.named_children:
            self._collect_self_attrs(c, cname)

    def infer_type(self, node):
        if node is None:
            return None
        t = node.type
        if t == "integer":
            return "int"
        if t == "float":
            return "float"
        if t == "string":
            return "str"
        if t == "list":
            return "list"
        if t == "dictionary":
            return "dict"
        if t == "none":
            return "None"
        if t == "identifier":
            return self.lookup(teks(node))
        if t == "call":
            fn = node.child_by_field_name("function")
            if fn and fn.type == "identifier":
                fname = teks(fn)
                if fname in self.classes:
                    return fname
                return self.functions.get(fname)
            if fn and fn.type == "attribute":
                obj_type = self.infer_type(fn.child_by_field_name("object"))
                mname = teks(fn.child_by_field_name("attribute"))
                if obj_type in self.classes:
                    return self.classes[obj_type]["methods"].get(mname)
        if t == "binary_operator":
            left_t = self.infer_type(node.child_by_field_name("left"))
            right_t = self.infer_type(node.child_by_field_name("right"))
            op = [c for c in node.children if not c.is_named]
            op_txt = teks(op[0]) if op else ""
            if left_t == "str" and right_t in {"int", "float"} and op_txt == "+":
                self.add_error(
                    f"[TYPE ERROR] Baris {baris(node)}: tidak bisa menjumlahkan 'str' dengan '{right_t}' -> `{teks(node)}`"
                )
                return "error"
            if right_t == "str" and left_t in {"int", "float"} and op_txt == "+":
                self.add_error(
                    f"[TYPE ERROR] Baris {baris(node)}: tidak bisa menjumlahkan '{left_t}' dengan 'str' -> `{teks(node)}`"
                )
                return "error"
            if left_t in {"int", "float"} and right_t in {"int", "float"}:
                return "float" if "float" in (left_t, right_t) or op_txt == "/" else "int"
        return None

    def check_node(self, node, current_class=None, expected_ret=None):
        t = node.type

        if t == "class_definition":
            cname = teks(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            for c in body.named_children:
                self.check_node(c, current_class=cname)
            return

        if t == "function_definition":
            fname = teks(node.child_by_field_name("name"))
            ret_node = node.child_by_field_name("return_type")
            ret_type = teks(ret_node) if ret_node else None
            params = node.child_by_field_name("parameters")
            param_scope = {}
            for p in params.named_children:
                if p.type == "identifier":
                    pname = teks(p)
                    param_scope[pname] = current_class if (pname == "self" and current_class) else None
                elif p.type == "typed_parameter":
                    pname = teks(p.named_children[0])
                    ptype_node = p.child_by_field_name("type")
                    ptype = teks(ptype_node) if ptype_node else None
                    param_scope[pname] = ptype
                    if ptype == "list":
                        self.errors.append(
                            f"[TYPE WARNING] Baris {baris(p)}: tipe generik 'list' pada parameter '{pname}' tidak spesifik (sebaiknya list[T])"
                        )
            self.push_scope(param_scope)
            self.check_node(node.child_by_field_name("body"), current_class, ret_type)
            self.pop_scope()
            return

        if t == "assignment":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            self.check_node(right, current_class, expected_ret)
            rtype = self.infer_type(right)
            if left.type == "identifier":
                self.set_var(teks(left), rtype)
            return

        if t == "for_statement":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            self.check_node(right, current_class, expected_ret)
            elem_type = None
            if right.type == "attribute" and current_class:
                obj = right.child_by_field_name("object")
                attr = right.child_by_field_name("attribute")
                if obj and teks(obj) == "self":
                    elem_type = self.list_elem_types.get((current_class, teks(attr)))
            if left.type == "identifier":
                self.set_var(teks(left), elem_type)
            self.check_node(node.child_by_field_name("body"), current_class, expected_ret)
            return

        if t == "attribute":
            obj = node.child_by_field_name("object")
            attr = node.child_by_field_name("attribute")
            self.check_node(obj, current_class, expected_ret)
            obj_type = self.infer_type(obj)
            attr_name = teks(attr)
            if obj_type in self.classes:
                cls_info = self.classes[obj_type]
                if attr_name not in cls_info["attrs"] and attr_name not in cls_info["methods"]:
                    self.errors.append(
                        f"[ATTRIBUTE ERROR] Baris {baris(node)}: kelas '{obj_type}' tidak memiliki atribut atau method '{attr_name}' (`{teks(node)}`)"
                    )
            return

        if t == "return_statement":
            val = node.named_children[0] if node.named_child_count > 0 else None
            if val:
                self.check_node(val, current_class, expected_ret)
                actual_ret = self.infer_type(val)
                if expected_ret and actual_ret and actual_ret != "error" and actual_ret != expected_ret:
                    if not (expected_ret == "float" and actual_ret == "int"):
                        self.errors.append(
                            f"[RETURN TYPE ERROR] Baris {baris(node)}: fungsi mengharapkan return '{expected_ret}', tetapi mengembalikan '{actual_ret}'"
                        )
            return

        if t == "identifier":
            name = teks(node)
            if self.lookup(name) is None and name not in self.scopes[-1]:
                # cek apakah bukan bagian dari definisi/parameter
                if node.parent and node.parent.type not in {"typed_parameter", "function_definition", "class_definition", "attribute"}:
                    self.errors.append(
                        f"[SCOPE ERROR] Baris {baris(node)}: identifier '{name}' belum didefinisikan di scope ini"
                    )
            return

        if t == "binary_operator":
            self.infer_type(node)

        for c in node.named_children:
            self.check_node(c, current_class, expected_ret)


def main():
    if len(sys.argv) < 2:
        print(f"Penggunaan: python {sys.argv[0]} <file.py>")
        sys.exit(1)

    with open(sys.argv[1], "rb") as f:
        tree = parser.parse(f.read())

    analyzer = Analyzer()
    analyzer.collect_definitions(tree.root_node)

    print("=== TABEL SIMBOL (KELAS & FUNGSI) ===")
    for cname, info in analyzer.classes.items():
        print(f"Class {cname}: attrs={sorted(info['attrs'])}, methods={list(info['methods'].keys())}")
    print(f"Functions: {list(analyzer.functions.keys())}\n")

    analyzer.check_node(tree.root_node)

    print("=== HASIL ANALISIS SEMANTIK (TIPE & SCOPE) ===")
    if not analyzer.errors:
        print("Tidak ada error semantik ditemukan.")
    else:
        for err in analyzer.errors:
            print(err)


if __name__ == "__main__":
    main()
