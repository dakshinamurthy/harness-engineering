"""The answer gate: the rules a finishing call must pass before its answer counts.

A submit_answer is checked for form (form_problem), then against the results of the queries it cites
(evidence_problem); a cannot_answer by decline_problem. Each returns the text sent back to the model,
"" when there is nothing wrong. Both agent versions call these, so one gate cannot drift
(docs/adr/0004-a-second-agent-version-shares-the-gate-tools-and-evals.md; pydantic-agent design D-2).
"""

from harness import answer_figures, checks
from harness.tools import SUBMIT_ANSWER, argument_problem, cannot_answer_problem

# A rejection names at most this many figures or query ids, each cut to this many characters, so little of the
# model's own text returns to it or reaches a trace or scorecard (explanation-check R-006, SC-001;
# cant-tell-answers security review F-2).
FIGURES_NAMED = 5
FIGURE_CHARACTERS = 24


def form_problem(answer: dict, queries: dict) -> str:
    """The problem of form in a submit_answer: arguments, headline, text, then citations.

    One problem of form is reported alone; the evidence checks run only on a well-formed answer.
    """
    return (argument_problem(SUBMIT_ANSWER, answer) or _headline_problem(answer)
            or _text_problem(answer) or _citation_problem(answer, queries))


def evidence_problem(answer: dict, results: list) -> tuple:
    """The problem with a well-formed submit_answer and the figures it names, against its cited results.

    Headline and figures in one reason, so a wrong headline with unbacked figures costs one attempt (D2).
    """
    cited = answer["evidence_query_ids"]
    figures = answer_figures.unbacked_figures([answer["answer"], *answer["caveats"]], results)
    problems = []
    if not checks.find_evidence(float(answer["headline_value"]), results):
        problems.append(f"headline_value {answer['headline_value']} does not appear in the results of {cited}. "
                        "Compute it in SQL and cite that query.")
    if figures:
        problems.append(_figures_problem(figures, cited))
    return " Also, ".join(problems), figures


def decline_problem(answer, queries: dict) -> tuple:
    """The problem with a cannot_answer and the figures it names: form, then unknown ids, then figures."""
    # Form first: no argument is read before the form check passed (security review F-3).
    problem = cannot_answer_problem(answer)
    if problem:
        return problem, []
    cited = answer.get("evidence_query_ids", [])
    unknown = [query_id for query_id in cited if query_id not in queries]
    if unknown:
        more = f" and {len(unknown) - FIGURES_NAMED} more" if len(unknown) > FIGURES_NAMED else ""
        named = [query_id[:FIGURE_CHARACTERS] for query_id in unknown[:FIGURES_NAMED]]
        return (f"evidence_query_ids names queries that did not run: {named}{more}. "
                "Cite ids of successful queries, or leave it out."), []
    results = [queries[query_id] for query_id in cited]
    figures = answer_figures.unbacked_figures([answer["explanation"]], results)
    if not figures:
        return "", []
    return (f"these figures in explanation are not in the results of {cited}: {', '.join(_named(figures))}. "
            "Quote only figures a cited query returned, or leave the figure out."), figures


def _citation_problem(answer: dict, queries: dict) -> str:
    cited = answer["evidence_query_ids"]
    # The schema says a list of text, but only Claude's strict mode enforces it (amendment A3).
    if not isinstance(cited, list) or not all(isinstance(query_id, str) for query_id in cited):
        cited = []
    unknown = [query_id for query_id in cited if query_id not in queries]
    if not cited or unknown:
        return f"Cite query ids from successful run_sql calls; unknown or missing: {unknown or 'none cited'}."
    return ""


def _headline_problem(answer: dict) -> str:
    value = answer["headline_value"]
    # The schema says number, but only Claude's strict mode enforces it; a local model may send "399,971.56".
    # bool is an int in Python and is not a headline number, as in checks.numbers_in.
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return ""
    return f"headline_value must be a number, not text or another type; got {value!r:.80}."


def _text_problem(answer: dict) -> str:
    # The schema says text, but only Claude's strict mode enforces it, and reading figures needs text.
    # The value is not echoed: nothing of an answer but its figures goes back to the model (SC-001).
    answer_is_text = isinstance(answer["answer"], str)
    caveats = answer["caveats"]
    caveats_are_text = isinstance(caveats, list) and all(isinstance(caveat, str) for caveat in caveats)
    if answer_is_text and caveats_are_text:
        return ""
    return "answer must be text and caveats must be a list of text."


def _named(figures: list) -> list:
    named = [figure[:FIGURE_CHARACTERS] for figure in figures[:FIGURES_NAMED]]
    if len(figures) > FIGURES_NAMED:
        named.append(f"and {len(figures) - FIGURES_NAMED} more")
    return named


def _figures_problem(figures: list, cited: list) -> str:
    return (f"these figures in answer or caveats are not in the results of {cited}: {', '.join(_named(figures))}. "
            "Copy figures from the cited results (rounding to within 5% is fine) and cite every query you quote. "
            "Compute any new figure with run_sql and cite that query, or leave the figure out.")
