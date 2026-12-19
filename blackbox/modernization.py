from __future__ import annotations

from collections import Counter

from blackbox.models import FileRecord

STRATEGIES = {
    "Visual Basic 6": {
        "match": ("Visual Basic 6 Module", "Visual Basic 6 Form", "Visual Basic 6 Project", "Visual Basic Class", "Visual Basic 6 Control"),
        "risk": "high",
        "target_options": [
            "Stabilise the existing VB6 runtime",
            "Wrap stable COM modules behind controlled APIs",
            "Migrate selected modules to current .NET",
            "Replace the UI after capturing behaviour",
        ],
        "required_evidence": [
            "VBP project graph",
            "Forms and event handlers",
            "COM and ActiveX inventory",
            "Database access map",
            "Golden-master scenarios",
        ],
    },
    "Delphi": {
        "match": ("Delphi / Object Pascal",),
        "risk": "high",
        "target_options": [
            "Upgrade to a supported Delphi toolchain",
            "Replace BDE or obsolete data-access components",
            "Extract domain logic from forms",
            "Move selected services to current .NET or Java",
        ],
        "required_evidence": [
            "DPR and PAS unit graph",
            "DFM form inventory",
            "Data-module map",
            "Third-party component inventory",
            "Regression outputs",
        ],
    },
    "Visual FoxPro": {
        "match": ("Visual FoxPro", "DBF Database"),
        "risk": "high",
        "target_options": [
            "Preserve the application while documenting DBF behaviour",
            "Migrate data to a transactional relational database",
            "Extract rules and reports before replacing the UI",
            "Replace modules incrementally behind APIs",
        ],
        "required_evidence": [
            "PRG procedure inventory",
            "SCX and VCX exports",
            "DBF schema and index metadata",
            "Report samples",
            "Data-conversion tests",
        ],
    },
    "COBOL": {
        "match": ("COBOL", "COBOL Copybook", "Mainframe JCL"),
        "risk": "high",
        "target_options": [
            "Rehost with minimal behavioural change",
            "Expose selected transactions as services",
            "Refactor bounded modules",
            "Rewrite only after differential testing is available",
        ],
        "required_evidence": [
            "Program and copybook graph",
            "JCL batch workflow",
            "File and record layouts",
            "Transaction boundaries",
            "Golden-master batch outputs",
        ],
    },
    "Oracle Forms and Reports": {
        "match": ("Oracle Forms", "Oracle Reports", "Oracle Forms Library"),
        "risk": "high",
        "target_options": [
            "Export binary modules through authorised Oracle tooling",
            "Replace UI separately from database logic",
            "Preserve validated PL/SQL packages initially",
            "Rebuild reports with output comparison",
        ],
        "required_evidence": [
            "Forms XML exports",
            "Data-block and trigger map",
            "PLL dependency graph",
            "Report output samples",
            "PL/SQL object dependencies",
        ],
    },
    "PL/SQL": {
        "match": ("Oracle PL/SQL",),
        "risk": "medium-high",
        "target_options": [
            "Preserve stable database rules",
            "Remove dynamic SQL where risk justifies it",
            "Move selected rules only when transaction semantics are proven",
            "Introduce package-level regression tests",
        ],
        "required_evidence": [
            "Package specifications and bodies",
            "Table and view dependencies",
            "Triggers",
            "Transaction behaviour",
            "Representative data fixtures",
        ],
    },
    "Classic ASP": {
        "match": ("Classic ASP",),
        "risk": "high",
        "target_options": [
            "Stabilise authentication and input handling",
            "Map include chains and session state",
            "Migrate endpoints incrementally",
            "Compare HTTP responses and database side effects",
        ],
        "required_evidence": [
            "Include graph",
            "Routes and query parameters",
            "Session and application state",
            "ADO providers",
            "HTTP golden-master cases",
        ],
    },
    "Legacy .NET": {
        "match": (".NET",),
        "risk": "medium-high",
        "target_options": [
            "Upgrade packages on the existing framework",
            "Assess migration to current .NET",
            "Separate Windows-specific UI from domain logic",
            "Replace obsolete WCF or remoting interfaces incrementally",
        ],
        "required_evidence": [
            "Solution and project graph",
            "Target frameworks",
            "NuGet and assembly inventory",
            "Configuration transforms",
            "Platform compatibility tests",
        ],
    },
    "C and C++": {
        "match": ("C", "C++", "C/C++ Header"),
        "risk": "medium-high",
        "target_options": [
            "Upgrade compiler and dependency chain",
            "Preserve ABI boundaries",
            "Wrap stable native components",
            "Replace unsafe modules after memory and behaviour tests",
        ],
        "required_evidence": [
            "Header and library graph",
            "Compiler flags",
            "Platform APIs",
            "Binary interfaces",
            "Memory-safety test baseline",
        ],
    },
    "JavaScript": {
        "match": ("JavaScript",),
        "risk": "medium",
        "target_options": [
            "Keep the JavaScript and pin the runtime it runs in",
            "Move to a module system with an explicit build step",
            "Add tests around the behaviour that is kept",
            "Replace bundled dependencies only with a lockfile and a licence check",
        ],
        "required_evidence": [
            "Entry points and how the bundle is built",
            "Third-party libraries and their licences",
            "Browser or runtime APIs the code calls",
            "Storage, network and permission use",
            "Behavioural tests for the current version",
        ],
    },
    "JSON configuration": {
        "match": ("JSON",),
        "risk": "low",
        "target_options": [
            "Validate every configuration file against a schema",
            "Separate build metadata from runtime configuration",
            "Record the keys that carry behaviour, not only data",
        ],
        "required_evidence": [
            "The schema each file follows",
            "Which keys the code reads at runtime",
            "Version and compatibility fields",
        ],
    },
    "Browser extension": {
        "match": ("JavaScript", "JSON"),
        "risk": "high",
        "target_options": [
            "Move to the current extension manifest version",
            "Replace a background page with a service worker where required",
            "Reduce permissions to what the code actually uses",
            "Ship a versioned package and a rollback path",
        ],
        "required_evidence": [
            "manifest.json: version, permissions, host permissions",
            "Background, content-script and popup entry points",
            "Every message passed between the parts",
            "Storage and network destinations",
            "The browser versions the extension must support",
        ],
    },
    "Legacy PHP": {
        "match": ("PHP",),
        "risk": "medium",
        "target_options": [
            "Identify the current PHP version",
            "Upgrade runtime and extensions incrementally",
            "Replace removed APIs and direct SQL hotspots",
            "Introduce endpoint and database-state tests",
        ],
        "required_evidence": [
            "Include graph",
            "Extension inventory",
            "Database calls",
            "Session behaviour",
            "HTTP regression cases",
        ],
    },
}

def create_plan(files: list[FileRecord]) -> dict[str, object]:
    languages = Counter(item.language for item in files)
    plans = []

    for name, strategy in STRATEGIES.items():
        # Exact language-name matching. A substring test made "C" match "COBOL"
        # and produced a C/C++ migration plan for a COBOL codebase.
        wanted = {token.strip().lower() for token in strategy["match"]}
        matched = {
            language: count
            for language, count in languages.items()
            if language.strip().lower() in wanted
        }

        if not matched:
            continue

        plans.append(
            {
                "technology_family": name,
                "detected_files": sum(matched.values()),
                "detected_types": matched,
                "migration_risk": strategy["risk"],
                "target_options": strategy["target_options"],
                "required_evidence": strategy["required_evidence"],
                "decision": (
                    "Assessment required. No automatic transformation is approved "
                    "by this report."
                ),
            }
        )

    return {
        "principle": (
            "Understand first. Document second. Assess third. "
            "Modify fourth. Verify always."
        ),
        "recommended_approach": "Incremental modernisation with behavioural baselines.",
        "automatic_source_modification": False,
        "plans": plans,
        "global_gates": [
            "Capture a reproducible build or runtime baseline.",
            "Approve the scope and target architecture.",
            "Create representative golden-master cases.",
            "Transform one bounded component.",
            "Compare outputs and database state.",
            "Record differences and obtain owner approval.",
            "Retain a tested rollback path.",
        ],
    }
