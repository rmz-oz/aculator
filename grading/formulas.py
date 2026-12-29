"""Write the results of a workbook's formulas into the file, next to the formulas.

openpyxl saves a formula without its result. Excel, Numbers and Google Sheets work it out when they open the file, but
a preview (Quick Look, a mail program, a phone) shows an empty cell. Only what our own workbooks use is understood; a
formula with anything else keeps no result, as before.
"""

import math
import re
import zipfile
from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl.utils import column_index_from_string as number_of

TOKEN = re.compile(r"""\s*(?:(?P<text>"(?:[^"]|"")*")|(?P<cell>(?:'(?:[^']|'')*'!)?\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)"""
                   r"""|(?P<name>[A-Z]+)\(|(?P<number>\d+(?:\.\d+)?)|(?P<sign><=|>=|<>|[-+*/&=<>(),]))""")
CELL = re.compile(r"\$?([A-Z]{1,3})\$?(\d+)")
COMPARE = {"=": lambda a, b: a == b, "<>": lambda a, b: a != b, "<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b, ">": lambda a, b: a > b}


class Unknown(Exception):
    """A formula this module does not understand, or one that has no result."""


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _number(value):
    if value is None:
        return 0
    if not _is_number(value):
        raise Unknown
    return value


def _both(left, right, do):
    return lambda: do(left(), right())


SUMS = {"+": lambda a, b: _number(a) + _number(b), "-": lambda a, b: _number(a) - _number(b), "*": lambda a, b: _number(a) * _number(b), "/": lambda a, b: _number(a) / _number(b)}


class Results:
    def __init__(self, book):
        self.book, self.known = book, {}

    def of(self, sheet, row, column):
        """The value of a cell; that of a formula is worked out once."""
        at = (sheet.title, row, column)
        if at not in self.known:
            cell = sheet.cell(row, column) if row <= sheet.max_row and column <= sheet.max_column else None
            value = cell.value if cell is not None else None
            if cell is not None and cell.data_type == "f":
                self.known[at] = Unknown  # a circle ends here
                try:
                    value = _Formula(self, sheet, value[1:]).result()
                except (Unknown, ZeroDivisionError, TypeError, IndexError, RecursionError):
                    return Unknown
            self.known[at] = value
        return self.known[at]


class _Formula:
    """Read left to right. Every part becomes a function, so IF works out only the side it needs."""

    def __init__(self, results, sheet, text):
        self.results, self.sheet, self.tokens, self.at = results, sheet, [], 0
        place = 0
        while place < len(text.rstrip()):
            found = TOKEN.match(text, place)
            if not found:
                raise Unknown
            self.tokens.append((found.lastgroup, found[found.lastgroup]))
            place = found.end()

    def result(self):
        part = self.comparison()
        if self.at != len(self.tokens):
            raise Unknown
        return part()

    def take(self, *signs):
        if self.at < len(self.tokens) and self.tokens[self.at][0] == "sign" and self.tokens[self.at][1] in signs:
            self.at += 1
            return self.tokens[self.at - 1][1]
        return None

    def comparison(self):
        left = self.joined()
        if sign := self.take("=", "<>"):  # an empty cell equals ""
            left = _both(left, self.joined(), lambda a, b: COMPARE[sign]("" if a is None else a, "" if b is None else b))
        elif sign := self.take("<=", ">=", "<", ">"):
            left = _both(left, self.joined(), lambda a, b: COMPARE[sign](_number(a), _number(b)))
        return left

    def joined(self):
        left = self.sum()
        while self.take("&"):
            left = _both(left, self.sum(), lambda a, b: f"{'' if a is None else a}{'' if b is None else b}")
        return left

    def sum(self):
        left = self.product()
        while sign := self.take("+", "-"):
            left = _both(left, self.product(), SUMS[sign])
        return left

    def product(self):
        left = self.one()
        while sign := self.take("*", "/"):
            left = _both(left, self.one(), SUMS[sign])
        return left

    def one(self):
        if self.take("("):
            inside = self.comparison()
            self.close()
            return inside
        kind, text = self.tokens[self.at]
        self.at += 1
        if kind == "text":
            return lambda: text[1:-1].replace('""', '"')
        if kind == "number":
            return lambda: float(text) if "." in text else int(text)
        if kind == "cell":
            return self.cells(text)
        if kind == "name":
            given = [self.comparison()]
            while self.take(","):
                given.append(self.comparison())
            self.close()
            return self.call(text, given)
        raise Unknown

    def close(self):
        if not self.take(")"):
            raise Unknown

    def cells(self, text):
        where, _mark, area = text.rpartition("!")
        sheet = self.results.book[where[1:-1].replace("''", "'")] if where else self.sheet
        ends = [(int(row), number_of(column)) for column, row in CELL.findall(area)]

        def value(row, column):
            found = self.results.of(sheet, row, column)
            if found is Unknown:
                raise Unknown
            return found

        if len(ends) == 1:
            return lambda: value(*ends[0])
        (top, left), (bottom, right) = ends
        return lambda: [value(r, c) for r in range(top, bottom + 1) for c in range(left, right + 1)]

    def call(self, name, given):
        if name == "IF" and len(given) == 3:
            return lambda: given[1]() if given[0]() else given[2]()
        if name == "ISNUMBER" and len(given) == 1:
            return lambda: _is_number(given[0]())
        if name == "OR":
            return lambda: any(part() for part in given)
        if name == "SUMPRODUCT":
            return lambda: sum(math.prod(v if _is_number(v) else 0 for v in line) for line in zip(*(part() for part in given), strict=True))
        if name in ("SUM", "COUNT", "AVERAGE") and len(given) == 1:
            def numbers():
                return [v for v in given[0]() if _is_number(v)]
            return {"SUM": lambda: sum(numbers()), "COUNT": lambda: len(numbers()), "AVERAGE": lambda: sum(numbers()) / len(numbers())}[name]
        if name in ("COUNTIF", "AVERAGEIF") and len(given) == 2:
            def fitting():
                sign, limit = re.fullmatch(r"(<=|>=)(.*)", given[1]()).groups()
                return [v for v in given[0]() if _is_number(v) and limit and COMPARE[sign](v, float(limit))]
            return (lambda: len(fitting())) if name == "COUNTIF" else (lambda: sum(fitting()) / len(fitting()))
        raise Unknown


def saved(book):
    """The bytes of the workbook, every formula with its result."""
    raw, out, results = BytesIO(), BytesIO(), Results(book)
    book.save(raw)
    with zipfile.ZipFile(raw) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist():
            data = old.read(item)
            if found := re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", item.filename):
                sheet = book.worksheets[int(found[1]) - 1]

                def fill(cell, sheet=sheet):
                    column, row = CELL.fullmatch(cell["at"]).groups()
                    value = results.of(sheet, int(row), number_of(column))
                    if value is Unknown or value is None:
                        return cell[0]
                    kind = "" if _is_number(value) else ' t="str"'
                    return f'<c r="{cell["at"]}"{cell["look"]}{kind}><f>{cell["formula"]}</f><v>{escape(str(value))}</v></c>'

                data = re.sub(r'<c r="(?P<at>[A-Z]+\d+)"(?P<look>(?: s="\d+")?)><f>(?P<formula>[^<]*)</f><v\s*(?:/>|></v>)</c>', fill, data.decode("utf-8")).encode("utf-8")
            new.writestr(item, data)
    return out.getvalue()
