You audit hidden tests for fairness. A solver will see ONLY the requirement document below and the
repository; the tests below will grade the solver's work. A test is FAIR only if every behaviour it
asserts (names, signatures, messages, exit codes, ordering, exception types, outputs) is stated in,
or follows unambiguously from, the requirement document together with click's existing documented
behaviour. A test is UNFAIR if it asserts something the document does not specify, so a correct
solver could reasonably fail it.

Judge every test function listed in the index. For a parametrized test, judge all of its cases.

## Requirement document (instruction.md)
{instruction}

## Test function index
{index}

## Test modules
{tests}

## Output format
Return only:
<verdicts_json>
[{{"test": "test_req1_...", "verdict": "fair" | "unfair",
   "source": "the sentence(s) of the document that justify the assertions (quote)",
   "reason": "for unfair: what is asserted without support; otherwise empty"}}]
</verdicts_json>
