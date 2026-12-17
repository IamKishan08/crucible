"""Plain-language layer: the words a non-engineer sees on the Story view and in the pitch.

Templated text written by the team (no LLM) plus facts computed from the frozen gauntlet
artifacts, so every number stays in sync with reports/numbers.json. Writes reports/plain.json.

Running analogy: Crucible is an exam factory for AI programmers.
  task = exam question · instruction.md = question paper · solution = answer key
  hidden tests = marking scheme · Docker = exam hall · decoy = bluffing student
  mutant = answer key with one planted mistake
"""
from __future__ import annotations

from typing import Any

from . import config as C

GLOSSARY: dict[str, str] = {
    "AI programmer": "An AI model that writes code, like an AI coding assistant. Companies test and train these models on coding tasks.",
    "Click": "A popular open-source Python library for building command-line tools, used by thousands of projects. Our exams are about adding new features to it.",
    "task": "One exam question for an AI programmer: 'add this feature to Click'. It comes with a question paper, an answer key and a marking scheme.",
    "question paper": "The instructions the AI programmer sees (instruction.md). Numbered requirements, examples and rules. Nothing else is shown to it.",
    "answer key": "A correct reference solution (solution.patch). It proves the question can be answered.",
    "marking scheme": "Hidden automated tests that check the AI's answer. The AI never sees them.",
    "exam hall": "A Docker container: a sealed, identical computer set-up, so every answer is marked under exactly the same conditions.",
    "Docker": "Software that packages a computer environment so it runs identically everywhere. Our 'exam hall'.",
    "Harbor": "The official framework the hackathon uses to run and score coding tasks. We use it unmodified.",
    "blank answer sheet": "The 'nop' check: change nothing and submit. A fair exam must give this 0.",
    "bluffing answer": "A 'decoy': an AI-written answer that looks right but is subtly wrong. A good marking scheme must not give it full marks.",
    "planted mistake": "A 'mutant': the answer key with one tiny deliberate bug. A good marking scheme notices.",
    "unfair check": "A hidden test that checks something the question paper never asked for. We found and removed all of them.",
    "regression tests": "Click's own 2,434 existing tests. Any answer that breaks one scores 0, because new features must not break old ones.",
    "replay cache": "A recording of every AI answer the factory used, so anyone can re-run the whole factory and get identical exams, without an AI account.",
    "base commit": "The exact, unmodified version of Click every exam starts from (release 8.5.1).",
}

TASKS: dict[str, dict[str, Any]] = {
    "click-a-duration-paramtype": {
        "short": "Understand time like '1h30m'",
        "kind": "A new kind of input",
        "analogy": "Like typing 1h30m into a microwave timer instead of working out 5400 seconds.",
        "story": "Command-line tools often ask for a time span: a timeout, a retention period. Today the user must type "
                 "seconds (5400). The exam asks the AI to teach Click to understand '1h30m', reject nonsense like "
                 "'1h2h' with a clear message, and respect limits.",
        "try": [{"in": "--timeout 1h30m", "out": "1:30:00 (one and a half hours)", "ok": True},
                {"in": "--timeout 1w2d", "out": "9 days, 0:00:00", "ok": True},
                {"in": "--timeout 1h2h", "out": "Error: '1h2h' repeats unit 'h'.", "ok": False},
                {"in": "--timeout 90", "out": "Error: '90' is not a valid duration. Expected a format like '1h30m'.", "ok": False}],
        "checks": {
            "test_req1_constructor_export_and_validation": "The new 'Duration' type exists and rejects impossible limits (minimum bigger than maximum)",
            "test_req2_parses_valid_strings": "Reads values like 1h30m, 30m1h and 0s correctly",
            "test_req3_empty_and_format_errors": "Gives the exact error for empty or badly formed input like '1.5h' or '1h 30m'",
            "test_req4_unit_errors_order_and_overflow": "Rejects unknown units ('5ms'), repeated units ('1h2h') and absurdly large values",
            "test_req5_non_string_input": "Handles values that are already time spans or plain numbers",
            "test_req6_bounds_messages_and_inclusive": "Enforces minimum and maximum, with exactly-on-the-limit allowed",
            "test_req7_info_dict_and_convert_type": "Describes itself correctly to other tools",
            "test_req7_cli_integration_default_envvar_help_prompt_errors": "Works everywhere a real tool needs it: defaults, environment variables, --help, prompts",
        },
    },
    "click-b-option-requires-excludes": {
        "short": "Rules between options",
        "kind": "A rule linking two settings",
        "analogy": "Like a food-delivery form: if you choose 'deliver', you must give an address, and you can't pick both 'delivery' and 'pickup'.",
        "story": "Tools often have settings that only make sense together (--user needs --password) or that clash (--json vs "
                 "--yaml). The exam asks the AI to let developers declare these rules once, with clear error messages, and "
                 "to only enforce them when the user actually typed the setting.",
        "try": [{"in": "--user kishan --password ****", "out": "OK", "ok": True},
                {"in": "--user kishan", "out": "Error: Option '--user' requires '--password'.", "ok": False},
                {"in": "--json --yaml", "out": "Error: Option '--json' cannot be used together with '--yaml'.", "ok": False}],
        "checks": {
            "test_req1_attributes_normalized_and_info_dict_unchanged": "The new 'requires' and 'excludes' settings are stored correctly",
            "test_req2_req3_requires_rule_and_provided_sources": "'Requires' only fires when the user really typed the option (not for defaults)",
            "test_req4_excludes_rule_not_symmetric_and_self_ignored": "'Cannot be used together' works exactly in the stated direction",
            "test_req5_display_names_options_and_arguments": "Error messages name the options the way the user typed them",
            "test_req6_ordering_first_violation_and_timing": "When several rules break, the first one in order is reported",
            "test_req6_req7_resilient_parsing_skips_validation": "Rules stay quiet during tab-completion",
            "test_req7_unknown_names_raise_value_error": "A rule that names a non-existent option is caught early, for the developer",
        },
    },
    "click-c-group-prefix-matching": {
        "short": "Type a shortcut for a command",
        "kind": "Changing existing behaviour (opt-in)",
        "analogy": "Like typing 'sta' and the tool knows you mean 'status', but if 'sta' could mean 'status' or 'start', it asks you which.",
        "story": "Tools with long command names (status, checkout, install) are faster to use with shortcuts. The exam asks the "
                 "AI to add an opt-in switch for unambiguous shortcuts, with a clear 'which one did you mean?' error, while "
                 "every tool that doesn't switch it on behaves exactly as before.",
        "try": [{"in": "tool sta   (commands: status, push)", "out": "runs 'status'", "ok": True},
                {"in": "tool st    (commands: status, start)", "out": "Error: Ambiguous command 'st'. Could be: start, status.", "ok": False},
                {"in": "tool xyz", "out": "Error: No such command 'xyz'.", "ok": False}],
        "checks": {
            "test_req1_flag_accepted_and_default_unchanged": "The switch exists and is off by default",
            "test_req2_exact_match_wins_including_normalized": "An exact name always wins over a shortcut",
            "test_req3_candidate_selection_rules": "Picks shortcut candidates by the precise rules",
            "test_req4_unique_prefix_uses_full_name_and_passes_args": "A shortcut runs the full command and shows its full name in help",
            "test_req5_ambiguous_prefix_errors": "An ambiguous shortcut lists every possible match, alphabetically",
            "test_req6_no_match_path_unchanged": "Unknown commands give the same error as before",
            "test_req7_not_inherited_by_nested_groups": "The switch applies only where it is turned on, not to sub-menus",
            "test_req8_chain_collection_and_no_help_info_completion_changes": "Works in chained commands; help and tab-completion unchanged",
        },
    },
    "click-d-command-examples-section": {
        "short": "An 'Examples' section in help",
        "kind": "How help text looks",
        "analogy": "Like the 'How to use' box on a product label: a few real examples, neatly laid out, right where you look for help.",
        "story": "Users learn tools fastest from examples. The exam asks the AI to add a proper 'Examples' section to --help "
                 "output, wrapped and indented like the built-in sections, and to change nothing at all for tools that don't "
                 "use it.",
        "try": [{"in": "tool --help", "out": "Usage: …  Options: …  Examples:  tool sync --dry-run   Preview changes", "ok": True},
                {"in": "examples=[42]", "out": "TypeError (only text or (text, description) pairs allowed)", "ok": False}],
        "checks": {
            "test_req1_signature_and_forwarding": "Every kind of command accepts the new 'examples' setting",
            "test_req2_normalisation": "Examples are stored in one consistent shape",
            "test_req3_invalid_items_raise_type_error": "Invalid examples are rejected with the exact error message",
            "test_req3_valid_items_accepted_and_exact_message": "Valid examples are accepted",
            "test_req4_format_examples_direct": "The section is laid out with the right heading and indentation",
            "test_req4_description_wrapped_to_width": "Long descriptions wrap neatly to the screen width",
            "test_req5_command_placement_with_epilog_and_group": "The section appears in the right place in --help",
            "test_req6_no_change_without_opt_in": "Tools that don't use it get byte-for-byte the same help as before",
            "test_req7_per_command_scope_and_override": "Each command shows only its own examples",
        },
    },
    "click-e-result-prompts-log": {
        "short": "Record every question a tool asks",
        "kind": "A testing utility that tracks state",
        "analogy": "Like a call recorder for a customer-service script: afterwards you can check exactly which questions were asked, in what order.",
        "story": "Tools often ask the user questions ('Name?', 'Continue? [y/N]'). Developers test these with Click's "
                 "simulated terminal, but today the questions are mixed into all the other output. The exam asks the AI to "
                 "record each question exactly as shown, including repeats after a wrong answer, without changing anything "
                 "the user sees.",
        "try": [{"in": "Name? → Kishan, Continue? → y", "out": "prompts = ['Name: ', 'Continue? [y/N]: ']", "ok": True},
                {"in": "Age? → abc, Age? → 30", "out": "prompts = ['Age: ', 'Age: ']  (asked twice, recorded twice)", "ok": True}],
        "checks": {
            "test_req1_result_init_and_fresh_lists": "Every test run gets its own fresh, empty list of questions",
            "test_req2_prompt_rendering_variants": "Records each question exactly as displayed, with defaults like [5]",
            "test_req2_ansi_text_recorded_unchanged": "Coloured text is recorded as-is",
            "test_req3_confirm_rendering": "Yes/no questions are recorded with their [y/N] hint",
            "test_req4_repeated_and_ordered_prompts": "A question asked again after a wrong answer is recorded again, in order",
            "test_req5_hidden_and_confirmation_prompts": "Password-style hidden questions and 'repeat for confirmation' are recorded",
            "test_req6_option_prompts_envvars_and_stderr": "Questions asked automatically for missing options are recorded too",
            "test_req7_prompts_kept_on_failure": "Questions stay recorded even if the run fails midway",
            "test_req8_behaviour_unchanged_and_restored": "Nothing the user sees changes, inside or outside tests",
        },
    },
}

DECOY_KIND = {
    "misread": "Misread one rule in the question paper",
    "edge-case": "Handles the normal cases but forgets an unusual one",
    "happy-path": "Only handles the obvious, everyday case",
}

CHECKS = [  # the gauntlet, in the order the Story view presents it
    {"id": "blank", "icon": "📄", "name": "Blank answer sheet scores 0",
     "plain": "If doing nothing earns marks, the exam is broken. We submit an empty answer and it must score exactly 0.",
     "tech": "harbor run -a nop → reward 0.0"},
    {"id": "key", "icon": "🔑", "name": "Answer key scores 100%, three times",
     "plain": "The correct answer must get full marks every single time, so luck or flaky tests can't decide a score.",
     "tech": "harbor run -a oracle → 1.0, repeated ×3 (flakiness)"},
    {"id": "mutants", "icon": "🪲", "name": "Planted mistakes get caught",
     "plain": "We secretly plant one small bug at a time in the answer key. A good marking scheme notices the answer is now wrong.",
     "tech": "AST mutation testing on lines the solution adds; kill rate ≥ 85%"},
    {"id": "decoys", "icon": "🎭", "name": "Bluffing answers get caught",
     "plain": "A different AI reads only the question and writes three convincing-but-wrong answers. None may get full marks.",
     "tech": "3 LLM decoys per task (misread / edge-case / happy-path) must score < 1.0"},
    {"id": "fair", "icon": "⚖️", "name": "No unfair questions",
     "plain": "A separate AI reads only the question paper. A judge checks that every hidden check was actually asked for.",
     "tech": "spec-sufficiency audit: blind behaviour list ↔ every test assertion; 0 unfair"},
    {"id": "trace", "icon": "🧾", "name": "Every check matches a requirement",
     "plain": "Each hidden check is tied to a numbered requirement, and every requirement is checked. Nothing is marked at random.",
     "tech": "REQ ↔ test traceability, 100% both ways"},
    {"id": "novel", "icon": "🆕", "name": "Genuinely new",
     "plain": "The feature must not already exist in the newest version of Click, so the AI can't copy the answer from the internet.",
     "tech": "novelty check against pallets/click main (pinned SHA)"},
]


def _base(name: str) -> str:
    return name.split("::")[-1].split("[")[0]


def build() -> dict[str, Any]:
    n = C.read_json(C.REPORTS / "numbers.json", {}) or {}
    cal = (n.get("calibration") or {}).get("tasks", {})
    tasks: dict[str, Any] = {}
    for tid, t in TASKS.items():
        if not (C.TASKS / tid).exists():
            continue
        g = C.RUNS / tid / "gauntlet"
        dec = C.read_json(g / "decoys.json", {}) or {}
        f2p = [_base(x) for x in C.read_json(C.TASKS / tid / "tests" / "fail_to_pass.json", []) or []]
        missing = sorted({x for x in f2p if x not in t["checks"]})
        if missing:
            raise ValueError(f"{tid}: no plain sentence for {missing}")
        bluffers = []
        for i, d in enumerate(dec.get("decoys", [])):
            if not d.get("valid"):
                continue
            failed = sorted({_base(k) for k, v in (d.get("f2p") or {}).items() if v != "passed"})
            results = {f: f not in failed for f in dict.fromkeys(f2p)}  # a check passes only if all its cases pass
            bluffers.append({"i": i, "variant": d.get("variant"), "kind": DECOY_KIND.get(d.get("variant"), d.get("variant")),
                             "score": d.get("reward"), "caught": bool(d.get("rejected")), "results": results,
                             "caught_by": [t["checks"][f] for f in failed if f in t["checks"]]})
        solvers = {}
        for m, r in ((cal.get(tid) or {}).get("reward_by_model") or {}).items():
            att = next((a for a in (cal.get(tid) or {}).get("attempts", []) if a.get("model") == m), {})
            solvers[m] = {"score": r, "missed": [t["checks"].get(_base(f), _base(f)) for f in att.get("failed_tests", [])]}
        tasks[tid] = {**{k: v for k, v in t.items() if k != "checks"},
                      "checks": [{"test": f, "plain": t["checks"][f]} for f in dict.fromkeys(f2p)],
                      "bluffers": bluffers, "solvers": solvers}
    out = {"glossary": GLOSSARY, "gauntlet": CHECKS, "decoy_kinds": DECOY_KIND, "tasks": tasks,
           "headline": {
               "exams": n.get("tasks_shipped"),
               "hand_fixes": n.get("manual_interventions"),
               "bluffers": f"{n.get('decoys_rejected')}/{n.get('decoys_valid')}",
               "mutants": f"{n.get('mutants_killed')}/{n.get('mutants_total')}",
               "kill_pct": round((n.get("mutation_kill_rate") or 0) * 100),
               "unfair": n.get("unfair_tests"),
               "variation": n.get("variation_score"),
               "cost_usd": n.get("llm_cost_usd"),
               "cost_per_task_usd": round((n.get("llm_cost_usd") or 0) / max(1, n.get("tasks_shipped") or 1), 2),
               "regression_tests": len(C.read_json(C.BASELINE / "pass_to_pass.json", []) or []),
           }}
    C.write_json(C.REPORTS / "plain.json", out)
    return out
