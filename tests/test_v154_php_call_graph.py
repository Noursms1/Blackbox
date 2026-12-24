"""PHP call edges: what resolves, and every refusal named.

The layer answers the same four shapes the Java layer answers, in PHP's own
terms: a function in the caller's namespace, `$this->m()` inside the class that
declares it, a static call on a type this tree defines, and `new Type()` when
the tree declares a constructor. Everything else is counted with its reason, so
a call this layer cannot see is never counted as one it can.
"""

from __future__ import annotations

from blackbox.callgraph import build_call_graph

SERVICE = """<?php
namespace App\\Svc;

use App\\Repo\\UserRepo;

class Service
{
    public function __construct() {}

    public function run($dep)
    {
        $this->step();
        step();
        helper();
        UserRepo::make();
        $dep->save();
        parent::run($dep);
        strlen($dep);
        new UserRepo();
        new Missing();
    }

    public function step() {}

    public function helper() {}
}

function helper() {}
"""

REPO = """<?php
namespace App\\Repo;

class UserRepo
{
    public function __construct() {}

    public static function make() {}
}
"""


def _graph():
    return build_call_graph(
        {},
        php_texts={
            "src/Svc/Service.php": SERVICE,
            "src/Repo/UserRepo.php": REPO,
        },
    )


def test_the_shapes_php_lets_this_layer_answer_resolve() -> None:
    graph = _graph()
    edges = {(edge["source"], edge["target"]) for edge in graph["edges"]}
    assert ("App\\Svc\\Service#run", "App\\Svc\\Service#step") in edges  # $this->step()
    assert ("App\\Svc\\Service#run", "App\\Svc\\helper") in edges  # helper() in the namespace
    assert ("App\\Svc\\Service#run", "App\\Repo\\UserRepo#make") in edges  # static call through use
    assert ("App\\Svc\\Service#run", "App\\Repo\\UserRepo#__construct") in edges  # new UserRepo()


def test_every_call_it_cannot_answer_is_counted_with_its_reason() -> None:
    graph = _graph()
    reasons = {
        (item["callee_name"], item["reason"]) for item in graph["unresolved"]["items"]
    }
    assert ("save", "attribute_call") in reasons  # $dep->save(): the receiver's type is not here
    assert ("run", "parent_call") in reasons  # parent::run(): the parent class is not here
    assert ("strlen", "builtin") in reasons  # a PHP function, not a missing definition
    assert ("__construct", "unknown_class") in reasons  # new Missing(): no such type here


def test_a_function_is_not_resolved_into_another_namespace() -> None:
    """The name is in the tree, in a different namespace, and that is not this call."""

    graph = build_call_graph(
        {},
        php_texts={
            "a.php": "<?php\nnamespace One;\nfunction go() { return other(); }\n",
            "b.php": "<?php\nnamespace Two;\nfunction other() { return 1; }\n",
        },
    )
    assert graph["edges"] == []
    assert graph["unresolved"]["by_reason"] == {"unknown_name": 1}


def test_the_grammar_is_declared_and_imported_by_the_module_that_uses_it() -> None:
    from pathlib import Path

    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    assert '"tree-sitter-php==' in pyproject.read_text()
    from blackbox import callgraph_php

    assert callgraph_php.LANGUAGE == "PHP"
