import argparse
import sys
from typing import Any, Dict, List, Tuple, Optional

import lark
import xml.etree.ElementTree as ET

grammar = r"""
start: statement*

statement: "var" NAME value

?value: number
      | array
      | expr

number: NUMBER
array: "[" value* "]"
expr: "${" postfix_expr "}"

?postfix_expr: postfix_expr postfix_expr "+"   -> add
             | postfix_expr postfix_expr POW   -> pow
             | postfix_expr postfix_expr MAX   -> max
             | atom

POW: "pow"
MAX: "max"

?atom: NUMBER        -> number_expr
     | NAME          -> name_expr

NUMBER: /[+-]?\d+\.?\d*[eE][+-]?\d+/
NAME: /[a-zA-Z][a-zA-Z0-9]*/

%ignore /[ \t\r\n]+/
"""

class BuildAST(lark.Transformer):
    def start(self, items):
        return items

    def statement(self, items):
        name, value = items
        return (str(name), value)

    def number(self, items):
        return float(items[0])

    def array(self, items):
        return ("array", items)

    def expr(self, items):
        return ("expr", items[0])

    def number_expr(self, items):
        return ("num", float(items[0]))

    def name_expr(self, items):
        return ("name", str(items[0]))

    def add(self, items):
        a, b = items
        return ("+", a, b)

    def pow(self, items):
        a, b, _ = items
        return ("pow", a, b)

    def max(self, items):
        a, b, _ = items
        return ("max", a, b)


def eval_config(ast: List[Tuple[str, Any]]) -> Dict[str, Any]:
    env: Dict[str, Any] = {}
    result: Dict[str, Any] = {}

    def eval_value(node):
        if isinstance(node, float):
            return node
        if isinstance(node, tuple):
            tag = node[0]
            if tag == "array":
                return [eval_value(v) for v in node[1]]
            if tag == "expr":
                return eval_expr(node[1])
        raise ValueError(f"invalid value {node}")

    def eval_expr(node):
        tag = node[0]
        if tag == "num":
            return node[1]
        if tag == "name":
            if node[1] not in env:
                raise ValueError(f"unknown constant {node[1]}")
            return env[node[1]]
        if tag == "+":
            return eval_expr(node[1]) + eval_expr(node[2])
        if tag == "pow":
            return eval_expr(node[1]) ** eval_expr(node[2])
        if tag == "max":
            return max(eval_expr(node[1]), eval_expr(node[2]))
        raise ValueError(f"invalid expr {node}")

    for name, value_ast in ast:
        value = eval_value(value_ast)
        env[name] = value
        result[name] = value

    return result


def dict_to_xml(data: Dict[str, Any]) -> ET.Element:
    root = ET.Element("config")

    def build(parent, key, value):
        el = ET.SubElement(parent, key)
        if isinstance(value, list):
            for v in value:
                build(el, "item", v)
        else:
            el.text = str(value)

    for k, v in data.items():
        build(root, k, v)

    return root


parser = lark.Lark(grammar, parser="lalr")


def main(argv: Optional[List[str]] = None):
    ap = argparse.ArgumentParser()
    ap.add_argument("-i", "--input", required=True)
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args(argv)

    try:
        with open(args.input, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        print(f"input error: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        tree = parser.parse(text)
        ast = BuildAST().transform(tree)
        data = eval_config(ast)
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)

    xml_root = dict_to_xml(data)
    tree = ET.ElementTree(xml_root)
    tree.write(args.output, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    main()
