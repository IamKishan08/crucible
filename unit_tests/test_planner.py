from crucible import planner, repo_map

BASE = {"src/pkg/__init__.py": "", "src/pkg/core.py": "class Group:\n    def __init__(self, name):\n        pass\n"}
UP = {"src/pkg/__init__.py": "", "src/pkg/core.py":
      "class Group:\n    def __init__(self, name, prefix_matching=False):\n        pass\n",
      "CHANGES.rst": "Add ambiguous prefix support.\n"}


def seed(params, keywords=()):
    return {"id": "s", "novelty": {"params": params, "keywords": list(keywords)}}


def test_seed_conflicting_upstream_is_not_novel():
    b = repo_map.index_from_sources(BASE, "b" * 40, "src/pkg", "pkg")
    u = repo_map.index_from_sources(UP, "u" * 40, "src/pkg", "pkg")
    r = planner.check_seed(seed(["pkg.core.Group.__init__:prefix_matching"], ["ambiguous"]), b, u, UP)
    assert not r["novel"]
    assert r["conflicts"] == [{"where": "upstream", "kind": "param",
                               "name": "pkg.core.Group.__init__:prefix_matching"}]
    assert r["keyword_hits"][0]["path"] == "CHANGES.rst"


def test_seed_absent_everywhere_is_novel():
    b = repo_map.index_from_sources(BASE, "b" * 40, "src/pkg", "pkg")
    r = planner.check_seed(seed(["pkg.core.Group.__init__:aliases"]), b, b, BASE)
    assert r["novel"] and r["items_checked"] == 1


def test_seed_without_declared_surface_is_not_novel():
    b = repo_map.index_from_sources(BASE, "b" * 40, "src/pkg", "pkg")
    assert not planner.check_seed(seed([]), b, b, BASE)["novel"]
