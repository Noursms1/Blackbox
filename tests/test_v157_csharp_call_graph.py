"""C# call edges: what resolves, and every refusal named.

The layer answers five shapes in C#'s own terms: a bare `M()` and `this.M()`
inside the type that declares it, `Type.M()` on a type this tree defines (named
by the same namespace, a `using`, or a `using` alias), `new Type()` when the
tree declares a constructor, and `new Type().M()` where the receiver's type is
written at the call site.

Everything else is counted with its reason, so a call this layer cannot see is
never counted as one it can. Each refusal has its own name because each one
breaks a different assumption.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.callgraph import build_call_graph
from blackbox.scanner import analyse_project

SERVICE = """using System;
using App.Repo;
using R = App.Repo;

namespace App.Svc
{
    public class Service : Base
    {
        private readonly UserRepo _repo;

        public Service(UserRepo repo) { _repo = repo; }

        public void Run(string dep)
        {
            Step();
            this.Step();
            UserRepo.Make();
            R.UserRepo.Make();
            _repo.Save();
            base.Run(dep);
            Console.WriteLine(dep);
            var created = new UserRepo();
            var missing = new Missing();
            var plain = new NoCtor();
            Func<int> f = () => 1;
            f();
            int Local(int y) => y + 1;
            Local(1);
            Generic<int>();
            var n = nameof(Service);
            new UserRepo().Save();
            Helper();
        }

        public void Step() {}

        public void Generic<T>() {}
    }

    public class NoCtor {}
}
"""

REPO = """namespace App.Repo
{
    public class UserRepo
    {
        public UserRepo() {}

        public static void Make() {}

        public void Save() {}
    }
}
"""


def _graph():
    return build_call_graph(
        {},
        csharp_texts={
            "src/Svc/Service.cs": SERVICE,
            "src/Repo/UserRepo.cs": REPO,
        },
    )


def test_the_shapes_csharp_lets_this_layer_answer_resolve() -> None:
    graph = _graph()
    edges = {(edge["source"], edge["target"]) for edge in graph["edges"]}
    assert ("App.Svc.Service#Run", "App.Svc.Service#Step") in edges  # bare Step()
    assert ("App.Svc.Service#Run", "App.Repo.UserRepo#Make") in edges  # static, named by using
    assert ("App.Svc.Service#Run", "App.Repo.UserRepo#<init>") in edges  # new UserRepo()
    assert ("App.Svc.Service#Run", "App.Repo.UserRepo#Save") in edges  # new UserRepo().Save()


def test_every_call_it_cannot_answer_is_counted_with_its_reason() -> None:
    graph = _graph()
    reasons = {
        (item["callee_name"], item["reason"]) for item in graph["unresolved"]["items"]
    }
    assert ("Save", "attribute_call") in reasons  # _repo.Save(): the receiver's type is not here
    assert ("Run", "base_call") in reasons  # base.Run(): the base class is not this layer's
    assert ("WriteLine", "unknown_class") in reasons  # Console is not a type in this tree
    assert ("<init>", "unknown_class") in reasons  # new Missing(): no such type here
    assert ("<init>", "constructor_unknown") in reasons  # new NoCtor(): no constructor declared
    assert ("f", "local_binding") in reasons  # f() is a delegate held in a local
    assert ("Local", "local_function") in reasons  # a local function, declared in the method
    assert ("Generic", "generic_call") in reasons  # Generic<int>(): type arguments are not matched
    assert ("nameof", "builtin") in reasons  # a C# operator, not a missing definition
    assert ("Helper", "unknown_name") in reasons  # a bare name is not another type's method


def test_a_bare_name_is_not_resolved_into_another_type() -> None:
    """C# looks a bare name up in its own type; a method of a sibling type is not it."""

    graph = build_call_graph(
        {},
        csharp_texts={
            "a.cs": "namespace One { public class A { public void Run() { B.Go(); } } "
                    "public class B { public static void Go() {} } }",
            "b.cs": "namespace Two { public class C { public void Run() { Go(); } } "
                    "public static class D { public static void Go() {} } }",
        },
    )
    edges = {(edge["source"], edge["target"]) for edge in graph["edges"]}
    assert ("One.A#Run", "One.B#Go") in edges  # same namespace, written on its type
    assert not any(source == "Two.C#Run" for source, _ in edges)


def test_a_file_that_does_not_parse_is_counted_and_not_analysed() -> None:
    graph = build_call_graph(
        {},
        csharp_texts={"broken.cs": "public class A { public void M( { }"},
    )
    assert graph["stats"]["files_unparsed"] == 1
    assert graph["unparsed_files"][0]["reason"] == "unparsed"
    assert graph["edges"] == []


def test_the_grammar_is_declared_and_imported_by_the_module_that_uses_it() -> None:
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    assert '"tree-sitter-c-sharp==' in pyproject.read_text()
    from blackbox import callgraph_csharp

    assert callgraph_csharp.LANGUAGE == "C#"


def test_a_csharp_project_reaches_the_call_layer_through_the_scanner(tmp_path: Path) -> None:
    project = tmp_path / "csharp"
    (project / "src").mkdir(parents=True)
    (project / "src" / "Service.cs").write_text(SERVICE, encoding="utf-8")
    (project / "src" / "UserRepo.cs").write_text(REPO, encoding="utf-8")

    report = analyse_project(project)
    call_graph = report["call_graph"]
    assert call_graph["stats"]["files_by_language"]["C#"] == 2
    assert call_graph["stats"]["definitions_by_language"]["C#"] >= 5
    edges = {(edge["source"], edge["target"]) for edge in call_graph["edges"]}
    assert ("App.Svc.Service#Run", "App.Repo.UserRepo#Make") in edges
