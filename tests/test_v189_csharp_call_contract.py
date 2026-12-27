"""The C# call contract, written by hand before the resolver is judged by it.

`docs/DESIGN-CSHARP-CALL-GRAPH.md` says what a call site is in C#, what
resolution means, the order the resolver follows and the reason it gives for
every call it will not answer. This file is that document turned into a corpus
and a table: six C# files whose call graph was written out by hand, one row per
call site, and the outcome each row must produce.

The corpus is the population. Its 17 call sites are counted here rather than
taken from the graph, so a call site the layer does not record shows up as a
missing row instead of vanishing from the denominator, and a call site it
records twice shows up as two outcomes for one row.

This file is red on the tree it lands on, deliberately: it is the fixture the
design is judged by, and the change list in the design names what has to move
for it to pass. It must not be read as a description of the layer as it is.

Two rows carry two acceptable outcomes, because the design leaves the question
they turn on to the owner and this file does not answer it for him:

- `shadow.cs:32` is a call on a field that is inherited from a base type, whose
  name is the name of a type in the same namespace. The resolver must never
  turn it into an edge to `Legacy.Shadow.Repo#Open`; whether it refuses it (the
  rule today) or resolves it through the field's declared type (the decision) is
  the owner's to settle.
- `local.cs:11` is a generic call. The design refuses it by name while type
  arguments are not matched; the row holds that refusal rather than a shape the
  design has not chosen.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.callgraph import build_call_graph
from blackbox.scanner import analyse_project

CORPUS = Path(__file__).resolve().parent / "fixtures" / "csharp_contract"

# Every invocation, object creation and constructor initializer in the corpus,
# with the line it is written on. Counted from the six files by hand.
CALL_SITES = {
    ("accessors.cs", 7),  # Seed() in a field initializer
    ("accessors.cs", 11),  # Compute() in the get accessor of Value
    ("accessors.cs", 12),  # Normalise(value) in the set accessor of Value
    ("accessors.cs", 15),  # Compute() in the expression body of Expr
    ("creation.cs", 11),  # new Plain(), which declares no constructor
    ("ctor.cs", 12),  # : base(1), a constructor initializer
    ("ctor.cs", 19),  # Init() in the static constructor
    ("ctor.cs", 24),  # Init() in the instance constructor
    ("inherit.cs", 14),  # this.Step(), declared on the base type
    ("inherit.cs", 15),  # Step(), the same method
    ("inherit.cs", 16),  # base.Step(), the same method
    ("local.cs", 9),  # Helper(y), inside the local function Twice
    ("local.cs", 10),  # Twice(1), a local function
    ("local.cs", 11),  # Make<int>(), a generic method
    ("shadow.cs", 32),  # Repo.Open(), where Repo is an inherited field
    ("shadow.cs", 33),  # store.Close(), where store is an IStore parameter
    ("shadow.cs", 34),  # Console.WriteLine(), a type this tree does not hold
}

# The edges the design settles exactly: site -> the declaration it reaches.
RESOLVED = {
    ("accessors.cs", 7): "Legacy.Accessors.Holder#Seed",
    ("accessors.cs", 11): "Legacy.Accessors.Holder#Compute",
    ("accessors.cs", 12): "Legacy.Accessors.Holder#Normalise",
    ("accessors.cs", 15): "Legacy.Accessors.Holder#Compute",
    ("creation.cs", 11): "Legacy.Creation.Plain#<init>",
    ("ctor.cs", 12): "Legacy.Ctor.Base#<init>",
    ("ctor.cs", 24): "Legacy.Ctor.Boot#Init",
    ("inherit.cs", 14): "Legacy.Inherit.Base#Step",
    ("inherit.cs", 15): "Legacy.Inherit.Base#Step",
    ("inherit.cs", 16): "Legacy.Inherit.Base#Step",
    ("local.cs", 9): "Legacy.Local.Outer#Helper",
    ("shadow.cs", 34): None,  # refused: see REFUSED
    ("local.cs", 11): None,  # refused: see REFUSED
    ("shadow.cs", 33): None,  # refused: see REFUSED
}

# The refusals the design names, and the construct that triggers each.
REFUSED = {
    ("shadow.cs", 33): "interface_dispatch",  # the receiver's type is an interface
    ("shadow.cs", 34): "unknown_class",  # Console is not a type in this tree
    ("local.cs", 11): "generic_call",  # type arguments are not matched by arity
}

# The row the design leaves open: never the wrong type, and either named answer.
SHADOWED_RECEIVER = ("shadow.cs", 32)
SHADOWED_RECEIVER_ACCEPTED = {
    ("refused", "attribute_call"),
    ("edge", "Legacy.Shadow.Store#Open"),
}
SHADOWED_RECEIVER_FORBIDDEN = "Legacy.Shadow.Repo#Open"

# The reason vocabulary the design publishes. A reason that is not in this set
# is a new claim about why a call could not be answered, and it does not arrive
# by being typed in a resolver.
REASONS = {
    "attribute_call",
    "interface_dispatch",
    "virtual_dispatch",
    "unknown_class",
    "unknown_name",
    "base_not_followed",
    "constructor_unknown",
    "overload_ambiguous",
    "generic_call",
    "local_binding",
    "using_static",
    "dynamic_callee",
    "unparsed",
}


def _corpus() -> dict[str, str]:
    return {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(CORPUS.glob("*.cs"))
    }


def _graph() -> dict:
    return build_call_graph({}, csharp_texts=_corpus())


def _edges_by_site(graph: dict) -> dict[tuple[str, int], list[str]]:
    by_site: dict[tuple[str, int], list[str]] = {}
    for edge in graph["edges"]:
        by_site.setdefault((edge["file"], edge["line"]), []).append(edge["target"])
    return by_site


def _refusals_by_site(graph: dict) -> dict[tuple[str, int], list[str]]:
    by_site: dict[tuple[str, int], list[str]] = {}
    for item in graph["unresolved"]["items"]:
        by_site.setdefault((item["file"], item["line"]), []).append(item["reason"])
    return by_site


def _type_ids(graph: dict) -> set[str]:
    return {node["id"] for node in graph["nodes"] if node["kind"] == "class"}


def _definitions(graph: dict) -> list[dict]:
    return [node for node in graph["nodes"] if node["kind"] != "class"]


def test_the_corpus_is_the_population() -> None:
    """The denominator is counted from the source, not read back from the graph."""

    graph = _graph()
    recorded = set(_edges_by_site(graph)) | set(_refusals_by_site(graph))
    assert recorded == CALL_SITES, (
        "call sites in the source that the layer did not record: "
        f"{sorted(CALL_SITES - recorded)}; recorded but not in the source: "
        f"{sorted(recorded - CALL_SITES)}"
    )
    assert graph["stats"]["call_sites"] == len(CALL_SITES)
    assert graph["stats"]["files_by_language"]["C#"] == 6


def test_every_call_site_has_exactly_one_outcome() -> None:
    """A call is an edge or a refusal, never both and never neither."""

    graph = _graph()
    edges = _edges_by_site(graph)
    refusals = _refusals_by_site(graph)
    for site in sorted(CALL_SITES):
        assert len(edges.get(site, [])) + len(refusals.get(site, [])) == 1, (
            f"{site[0]}:{site[1]} has {len(edges.get(site, []))} edges and "
            f"{len(refusals.get(site, []))} refusals"
        )
    assert graph["stats"]["resolved_edges"] + graph["stats"]["unresolved_calls"] == len(
        CALL_SITES
    )


def test_the_edges_the_design_settles_resolve_to_the_named_declaration() -> None:
    graph = _graph()
    edges = _edges_by_site(graph)
    for site, target in RESOLVED.items():
        if target is None:
            continue
        assert edges.get(site) == [target], (
            f"{site[0]}:{site[1]} must reach {target}, and reaches {edges.get(site)}"
        )


def test_each_refusal_names_the_construct_that_stopped_it() -> None:
    graph = _graph()
    refusals = _refusals_by_site(graph)
    for site, reason in REFUSED.items():
        assert refusals.get(site) == [reason], (
            f"{site[0]}:{site[1]} must be refused as {reason}, and is refused as "
            f"{refusals.get(site)}"
        )


def test_an_inherited_field_is_never_read_as_the_type_of_the_same_name() -> None:
    """C# finds the field before the namespace; an edge to the type is a wrong edge."""

    graph = _graph()
    edges = _edges_by_site(graph)
    refusals = _refusals_by_site(graph)
    site = SHADOWED_RECEIVER
    outcomes = {("edge", target) for target in edges.get(site, [])} | {
        ("refused", reason) for reason in refusals.get(site, [])
    }
    assert SHADOWED_RECEIVER_FORBIDDEN not in edges.get(site, []), (
        f"{site[0]}:{site[1]} reaches {SHADOWED_RECEIVER_FORBIDDEN}, which is the "
        "type the inherited field hides"
    )
    assert outcomes <= SHADOWED_RECEIVER_ACCEPTED, (
        f"{site[0]}:{site[1]} produced {sorted(outcomes)}, and the design allows "
        f"{sorted(SHADOWED_RECEIVER_ACCEPTED)}"
    )
    assert outcomes


def test_no_type_is_a_caller() -> None:
    """An edge starts at a callable or a member declaration, never at a type."""

    graph = _graph()
    types = _type_ids(graph)
    offenders = sorted(
        (edge["file"], edge["line"], edge["source"])
        for edge in graph["edges"]
        if edge["source"] in types
    )
    assert not offenders, f"edges whose caller is a type: {offenders}"


def test_a_call_inside_an_accessor_or_an_initializer_belongs_to_that_member() -> None:
    graph = _graph()
    sources = {(edge["file"], edge["line"]): edge["source"] for edge in graph["edges"]}
    types = _type_ids(graph)
    sites = [
        ("accessors.cs", 7),
        ("accessors.cs", 11),
        ("accessors.cs", 12),
        ("accessors.cs", 15),
    ]
    for site in sites:
        assert site in sources, f"{site[0]}:{site[1]} is not an edge"
        assert sources[site] not in types, (
            f"{site[0]}:{site[1]} is credited to the type {sources[site]}"
        )
    assert sources[("accessors.cs", 11)] != sources[("accessors.cs", 15)], (
        "the two Compute() calls sit in two different accessors and must have two "
        f"different callers; both are credited to {sources[('accessors.cs', 11)]}"
    )
    assert len({sources[site] for site in sites}) == len(sites)


def test_the_static_constructor_is_its_own_definition() -> None:
    graph = _graph()
    edges = _edges_by_site(graph)
    sources = {
        (edge["file"], edge["line"]): edge["source"] for edge in graph["edges"]
    }
    static_site, instance_site = ("ctor.cs", 19), ("ctor.cs", 24)
    assert sources.get(instance_site) == "Legacy.Ctor.Boot#<init>"
    assert static_site in sources, "the static constructor's call is not an edge"
    assert sources[static_site] != sources[instance_site], (
        "the static constructor and the instance constructor share one node: "
        f"{sources[static_site]}"
    )
    definitions = {node["id"] for node in _definitions(graph)}
    assert sources[static_site] in definitions, (
        f"{sources[static_site]} is not a definition in the graph"
    )


def test_a_local_function_is_a_definition_and_its_calls_belong_to_it() -> None:
    graph = _graph()
    edges = _edges_by_site(graph)
    sources = {(edge["file"], edge["line"]): edge["source"] for edge in graph["edges"]}
    local = [
        node
        for node in _definitions(graph)
        if node["path"] == "local.cs" and node["line"] == 9
    ]
    assert local, "the local function Twice is not a definition in the graph"
    assert edges.get(("local.cs", 10)) == [local[0]["id"]], (
        f"Twice(1) must reach {local[0]['id']}, and reaches {edges.get(('local.cs', 10))}"
    )
    assert sources.get(("local.cs", 9)) == local[0]["id"], (
        "Helper(y) sits inside Twice and is credited to "
        f"{sources.get(('local.cs', 9))}"
    )


def test_every_refusal_reason_is_one_the_design_names() -> None:
    graph = _graph()
    used = {item["reason"] for item in graph["unresolved"]["items"]}
    assert used <= REASONS, f"reasons the design does not name: {sorted(used - REASONS)}"


def test_the_report_publishes_a_numerator_with_its_denominator() -> None:
    """The pair is published, and C# is filed under the parser that read it."""

    report = analyse_project(CORPUS)
    call_graph = report["call_graph"]
    stats = call_graph["stats"]
    assert stats["files_by_language"]["C#"] == 6
    assert stats["call_sites"] == len(CALL_SITES)
    assert stats["resolved_edges"] + stats["unresolved_calls"] == stats["call_sites"]
    row = next(
        item for item in report["adapter_limits"] if item["language"] == "C#"
    )
    assert row.get("parser") == "tree-sitter-c-sharp", (
        "the report files C# under "
        f"{row.get('what_a_zero_means')!r} while the call layer parses it"
    )
