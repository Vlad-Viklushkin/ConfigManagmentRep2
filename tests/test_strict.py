"""Тесты выбора самого строгого требования к версии."""

import unittest

from depviz.strict import ANY_VERSION, normalize, range_width, strictest


class TestRangeWidth(unittest.TestCase):
    """Ширина диапазона как мера строгости."""

    def test_exact_version_is_narrowest(self):
        """Точная версия строже любого диапазона."""
        self.assertEqual(range_width("1.2.3"), 0)
        self.assertEqual(range_width("=1.2.3"), 0)

    def test_order_of_operators(self):
        """Точная < тильда < каретка < без верхней границы."""
        widths = [
            range_width(spec)
            for spec in ("1.2.3", "~1.2.0", "^1.2.0", ">=1.0.0", "*")
        ]
        self.assertEqual(widths, sorted(widths))
        self.assertEqual(len(set(widths)), len(widths) - 1)

    def test_unbounded(self):
        """Диапазон без верхней границы бесконечен."""
        self.assertEqual(range_width(">=1.0.0"), float("inf"))
        self.assertEqual(range_width("*"), float("inf"))
        self.assertEqual(range_width(""), float("inf"))

    def test_bounded_comparators(self):
        """Две границы дают конечную ширину."""
        narrow = range_width(">=1.2.0 <1.3.0")
        wide = range_width(">=1.0.0 <3.0.0")
        self.assertLess(narrow, wide)
        self.assertEqual(narrow, range_width("~1.2.0"))

    def test_union_sums_widths(self):
        """Ширина объединения - сумма ширин частей."""
        union = range_width("~1.2.0 || ~1.4.0")
        self.assertEqual(union, 2 * range_width("~1.2.0"))

    def test_caret_zero_major(self):
        """Для 0.x каретка уже, чем для версий от 1.0.0."""
        self.assertLess(range_width("^0.2.0"), range_width("^1.2.0"))

    def test_tag_is_not_strict(self):
        """Тег не диапазон и считается самым слабым требованием."""
        self.assertEqual(range_width("latest"), float("inf"))

    def test_contradictory_range_is_empty(self):
        """Пустой диапазон не дает отрицательную ширину."""
        self.assertEqual(range_width(">=2.0.0 <1.0.0"), 0)


class TestStrictest(unittest.TestCase):
    """Выбор самого строгого требования из набора."""

    def test_single(self):
        """Единственное требование выбирается как есть."""
        self.assertEqual(strictest(["^1.0.0"]), "^1.0.0")

    def test_picks_narrowest(self):
        """Из нескольких выбирается самое узкое."""
        specs = ["^1.0.0", ">=1.0.0", "~1.2.0", "*"]
        self.assertEqual(strictest(specs), "~1.2.0")

    def test_exact_wins(self):
        """Точная версия строже тильды и каретки."""
        self.assertEqual(strictest(["~1.2.0", "1.2.5", "^1.0.0"]), "1.2.5")

    def test_independent_of_order(self):
        """Результат не зависит от порядка и повторов."""
        first = strictest(["^1.0.0", "^1.0.0", ">=1", "^2.0.0"])
        second = strictest(["^2.0.0", ">=1", "^1.0.0"])
        self.assertEqual(first, second)

    def test_empty_set(self):
        """Без требований возвращается ``*``."""
        self.assertEqual(strictest([]), ANY_VERSION)

    def test_empty_spec_is_any(self):
        """Пустое требование показывается как ``*``."""
        self.assertEqual(strictest([""]), ANY_VERSION)
        self.assertEqual(normalize("  "), ANY_VERSION)

    def test_only_tags(self):
        """Если есть только теги, выбирается один из них."""
        self.assertEqual(strictest(["next", "latest"]), "latest")


if __name__ == "__main__":
    unittest.main()
