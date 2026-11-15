"""Тесты разбора версий и диапазонов SemVer."""

import unittest

from depviz.semver import (
    max_satisfying,
    parse_partial,
    parse_range,
    parse_version,
    satisfies,
)

VERSIONS = [
    "0.0.3", "0.2.3", "0.2.9", "0.3.0", "1.0.0", "1.2.3", "1.2.9",
    "1.3.0", "1.9.9", "2.0.0", "2.0.1-beta.1", "2.0.0-rc.1", "3.0.0",
]


class TestParseVersion(unittest.TestCase):
    """Разбор точных версий."""

    def test_parses_parts(self):
        """Версия раскладывается на компоненты."""
        version = parse_version("1.2.3-beta.4+build5")
        self.assertEqual(version.core, (1, 2, 3))
        self.assertEqual(version.pre, ("beta", "4"))

    def test_invalid(self):
        """Некорректные строки отклоняются."""
        for text in ("1.2", "x", "01.2.3", "1.2.3.4", "v1.2.3", ""):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_version(text)

    def test_ordering(self):
        """Порядок версий соответствует SemVer."""
        ordered = [
            "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta",
            "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11",
            "1.0.0-rc.1", "1.0.0", "1.0.1", "1.1.0", "2.0.0",
        ]
        keys = [parse_version(text).sort_key() for text in ordered]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys))

    def test_build_metadata_ignored(self):
        """Метаданные сборки не влияют на сравнение."""
        self.assertEqual(
            parse_version("1.0.0+a").sort_key(),
            parse_version("1.0.0+b").sort_key(),
        )


class TestParsePartial(unittest.TestCase):
    """Разбор неполных версий."""

    def test_wildcards(self):
        """Подстановочные знаки дают None, дальше все None."""
        self.assertEqual(parse_partial("1.x.3").patch, None)
        self.assertEqual(parse_partial("*").major, None)
        self.assertEqual(parse_partial("1.2").patch, None)
        self.assertEqual(parse_partial("v1.2.3").major, 1)

    def test_invalid(self):
        """Мусор отклоняется."""
        for text in ("abc", "1.2.3.4", "^1"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_partial(text)


class TestMaxSatisfying(unittest.TestCase):
    """Выбор наибольшей подходящей версии."""

    cases = [
        ("^1.2.3", "1.9.9"),
        ("^0.2.3", "0.2.9"),
        ("^0.0.3", "0.0.3"),
        ("^0", "0.3.0"),
        ("^1", "1.9.9"),
        ("~1.2.3", "1.2.9"),
        ("~1.2", "1.2.9"),
        ("~1", "1.9.9"),
        ("1.x", "1.9.9"),
        ("1.2.x", "1.2.9"),
        ("*", "3.0.0"),
        ("", "3.0.0"),
        ("x", "3.0.0"),
        ("1.2.3", "1.2.3"),
        ("=1.2.3", "1.2.3"),
        ("v1.2.3", "1.2.3"),
        ("2", "2.0.0"),
        (">=1.2.3 <1.9.0", "1.3.0"),
        (">= 1.2.3 < 1.9.0", "1.3.0"),
        (">1.2.3", "3.0.0"),
        (">1", "3.0.0"),
        ("<1.2.3", "1.0.0"),
        ("<1", "0.3.0"),
        ("<=1.2", "1.2.9"),
        (">=1.2", "3.0.0"),
        ("1.2.3 - 2.0.0", "2.0.0"),
        ("1.2 - 1.3", "1.3.0"),
        ("^1.0.0 || ^3.0.0", "3.0.0"),
        ("<1.0.0 || ~1.2", "1.2.9"),
        ("^2.0.0-beta.1", "2.0.0"),
        ("~>1.2", "1.2.9"),
    ]

    def test_cases(self):
        """Диапазоны выбирают ожидаемую версию."""
        for spec, expected in self.cases:
            with self.subTest(spec=spec):
                self.assertEqual(max_satisfying(VERSIONS, spec), expected)

    def test_no_match(self):
        """Если подходящих версий нет, возвращается None."""
        self.assertIsNone(max_satisfying(VERSIONS, "^9.0.0"))

    def test_prerelease_only_when_requested(self):
        """Prerelease выбирается, только если запрошена явно."""
        versions = ["1.0.0", "1.1.0-beta.1"]
        self.assertEqual(max_satisfying(versions, "^1.0.0"), "1.0.0")
        self.assertEqual(
            max_satisfying(versions, ">=1.1.0-beta.0 <2.0.0"), "1.1.0-beta.1"
        )

    def test_skips_invalid_candidates(self):
        """Строки, не являющиеся версиями, пропускаются."""
        self.assertEqual(max_satisfying(["junk", "1.0.0"], "*"), "1.0.0")

    def test_unsupported_specs(self):
        """Ссылки и алиасы не разбираются как диапазоны."""
        for spec in ("git+https://x/y.git", "file:../x", "npm:a@1", "a/b"):
            with self.subTest(spec=spec):
                with self.assertRaises(ValueError):
                    max_satisfying(VERSIONS, spec)

    def test_satisfies_direct(self):
        """satisfies работает с результатом parse_range."""
        ranges = parse_range("^1.0.0")
        self.assertTrue(satisfies(parse_version("1.5.0"), ranges))
        self.assertFalse(satisfies(parse_version("2.0.0"), ranges))


if __name__ == "__main__":
    unittest.main()
