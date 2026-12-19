from crucible import repo_map

SRC = {
    "src/pkg/__init__.py": "from .core import Option as Option\nfrom .types import INT as INT\n",
    "src/pkg/core.py": (
        "class Option:\n"
        "    flag = 1\n"
        "    def __init__(self, name, *, required=False, **attrs):\n"
        "        self.name = name\n"
        "    @property\n"
        "    def human(self):\n"
        "        return 1\n"
        "def helper(a, b=2):\n"
        "    pass\n"
    ),
    "src/pkg/types.py": "INT = 1\n",
}


def idx():
    return repo_map.index_from_sources(SRC, "c" * 40, "src/pkg", "pkg")


def test_resolve_symbols_and_reexports():
    i = idx()
    assert repo_map.resolve(i, "pkg.Option")
    assert repo_map.resolve(i, "pkg.core.Option")
    assert repo_map.resolve(i, "pkg.core.Option.name")      # self.x attribute
    assert repo_map.resolve(i, "pkg.core.Option.human")     # property
    assert repo_map.resolve(i, "pkg.core.Option.flag")      # class attribute
    assert repo_map.resolve(i, "pkg.core.helper")
    assert repo_map.resolve(i, "pkg.INT")
    assert not repo_map.resolve(i, "pkg.Duration")
    assert not repo_map.resolve(i, "pkg.core.Option.requires")


def test_has_param():
    i = idx()
    assert repo_map.has_param(i, "pkg.core.Option.__init__:required")
    assert repo_map.has_param(i, "pkg.core.Option.__init__:attrs")
    assert repo_map.has_param(i, "pkg.core.helper:b")
    assert not repo_map.has_param(i, "pkg.core.Option.__init__:requires")


def test_public_symbols_and_summary():
    i = idx()
    syms = repo_map.public_symbols(i)
    assert "pkg.core.Option.__init__:required" in syms and "pkg.core.helper:a" in syms
    assert "class Option:" in repo_map.summary(i)
