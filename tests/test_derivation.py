import unittest

from huli_dict.derivation import (
    Derivations,
    Formula,
    FormulaError,
    canonical_formula,
    cycles,
    formulas,
    is_ending,
    is_formula,
    is_self,
    parse_formula,
    suffix_formulas,
)
from huli_dict.model import Entry


def row(huli: str, from_: str = "") -> Entry:
    return Entry(huli, "11", "x", from_=from_)


class FormulaTest(unittest.TestCase):
    def test_is_formula(self) -> None:
        self.assertFalse(is_formula(""))
        self.assertFalse(is_formula("-"))
        self.assertTrue(is_formula("stul + -kano"))
        self.assertTrue(is_formula("stul+"), "malformed, still written as a formula")
        self.assertFalse(is_formula("stulkano"))
        self.assertFalse(is_formula("Hou Aro"))
        self.assertFalse(is_formula("-kano"))

    def test_is_self(self) -> None:
        self.assertTrue(is_self("Ukraina", "ukraina"))
        self.assertTrue(is_self("hou aro", "Hou Aro"))
        self.assertTrue(is_self("-kano", "-kano"))
        self.assertFalse(is_self("", ""))
        self.assertFalse(is_self("-", "stul"))
        self.assertFalse(is_self("stul + -kano", "stulkano"))

    def test_canonical_spacing(self) -> None:
        self.assertEqual(canonical_formula("stul+-kano"), "stul + -kano")
        self.assertEqual(canonical_formula("dubatai +  -pin"), "dubatai + -pin")
        self.assertEqual(canonical_formula("-"), "-")
        self.assertEqual(canonical_formula(""), "")
        self.assertEqual(canonical_formula("stul + "), "stul + ", "empty part is left to check")

    def test_affixed(self) -> None:
        formula = parse_formula("Dubatai + -pin")
        self.assertEqual(formula.base, "dubatai")
        self.assertEqual(formula.affixes, ("-pin",))
        self.assertEqual(formula.spelled(), "dubataipin")
        self.assertEqual(str(formula), "Dubatai + -pin")

    def test_several_suffixes(self) -> None:
        self.assertEqual(parse_formula("duba + -tai + -pin").spelled(), "dubataipin")

    def test_ending(self) -> None:
        formula = parse_formula("du + -A")
        self.assertEqual(formula.affixes, ("-a",))
        self.assertEqual(formula.spelled(), "dua")
        self.assertTrue(is_ending("-A"))
        self.assertFalse(is_ending("-pin"))
        self.assertFalse(is_ending("a"), "a word, not an ending")

    def test_malformed(self) -> None:
        for value in (
            "stul",
            "stul+-kano",
            "stul + ",
            "stul + -",
            "stul + --kano",
            "-kano + stul",
            "stul + -kano + bro",
            "bro + rafi",
            "bro + rafi + -pin",
            "stuł + -kano",
            "kee loko + -pin",
        ):
            with self.subTest(value=value), self.assertRaises(FormulaError):
                parse_formula(value)


class CollectionTest(unittest.TestCase):
    def test_formulas_skip_unknown_and_malformed(self) -> None:
        links = formulas(
            [
                row("stulkano", "stul + -kano"),
                row("stulkano", "other + -kano"),
                row("naro", "naro"),
                row("mi"),
                row("bad", "b + "),
            ]
        )
        self.assertEqual(links, {"stulkano": Formula(("stul", "-kano"))})

    def test_cycles(self) -> None:
        links = formulas(
            [
                row("a", "b + -sta"),
                row("b", "a + -sta"),
                row("selfsta", "selfsta + -sta"),
                row("stulkano", "stul + -kano"),
            ]
        )
        self.assertEqual(sorted(map(sorted, cycles(links))), [["a", "b"], ["selfsta"]])

    def test_no_cycles(self) -> None:
        links = formulas([row("dubatai", "duba + -tai"), row("dubataipin", "dubatai + -pin")])
        self.assertEqual(cycles(links), [])


class SuffixFormulasTest(unittest.TestCase):
    def test_word_plus_suffix(self) -> None:
        found = suffix_formulas("dubatai", {"duba", "dubatai"}, ["-tai", "-pin"])
        self.assertEqual(found, [Formula(("duba", "-tai"))])

    def test_existing_intermediate_form_is_used(self) -> None:
        forms = {"duba", "dubatai", "dubataipin"}
        found = suffix_formulas("dubataipin", forms, ["-tai", "-pin"])
        self.assertEqual([str(f) for f in found], ["dubatai + -pin"])

    def test_two_suffixes_when_no_intermediate_form(self) -> None:
        found = suffix_formulas("dubataipin", {"duba", "dubataipin"}, ["-tai", "-pin"])
        self.assertEqual([str(f) for f in found], ["duba + -tai + -pin"])

    def test_no_word_inside(self) -> None:
        self.assertEqual(suffix_formulas("sta", {"sta"}, ["-sta"]), [])
        self.assertEqual(suffix_formulas("piupiu", {"piu", "piupiu"}, ["-pin"]), [])


class DerivationsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.derivations = Derivations.from_entries(
            [
                row("duba"),
                row("dubatai", "duba + -tai"),
                row("dubataipin", "dubatai + -pin"),
                row("dubakano", "duba + -kano"),
                row("Stul"),
                row("stulkano", "stul + -kano"),
            ]
        )

    def test_roots(self) -> None:
        self.assertEqual(self.derivations.roots("dubataipin"), ("duba",))
        self.assertEqual(self.derivations.roots("duba"), ("duba",))
        self.assertEqual(self.derivations.roots("STULKANO"), ("stul",))

    def test_family(self) -> None:
        self.assertEqual(self.derivations.family("duba"), ("dubatai", "dubakano", "dubataipin"))
        self.assertEqual(self.derivations.family("dubataipin"), ())

    def test_with_suffix(self) -> None:
        self.assertEqual(self.derivations.with_suffix("-kano"), ("dubakano", "stulkano"))
        self.assertEqual(self.derivations.with_suffix("pin"), ("dubataipin",))
        self.assertEqual(self.derivations.with_suffix("-sta"), ())

    def test_depth(self) -> None:
        depths = {form: self.derivations.depth(form) for form in ("duba", "dubatai", "Dubataipin")}
        self.assertEqual(depths, {"duba": 0, "dubatai": 1, "Dubataipin": 2})
        self.assertEqual(self.derivations.depth("unknown"), 0)

    def test_depth_counts_every_affix_of_a_formula(self) -> None:
        derivations = Derivations.from_entries(
            [row("duba"), row("dubataipin", "duba + -tai + -pin")]
        )
        self.assertEqual(derivations.depth("dubataipin"), 2)

    def test_cycles_do_not_hang(self) -> None:
        derivations = Derivations.from_entries([row("a", "b + -sta"), row("b", "a + -sta")])
        self.assertEqual(derivations.roots("a"), ())
        self.assertEqual(set(derivations.family("a")), {"b"})
        self.assertEqual(derivations.depth("a"), 2)


if __name__ == "__main__":
    unittest.main()
