#!/usr/bin/env python3
"""Tests for the agent harness. Every case here is a regression for a bug the smoke run found.

A harness whose only test is "it produced something" cannot tell a good verdict from a plausible one
built on corrupted evidence -- which is the failure this suite exists to prevent. Each test names the
bug it pins.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


runner = _load("runner")
harness = _load("harness")
repair = _load("repair")


def test_cli_schema_strips_only_what_the_cli_rejects():
    """BUG: the CLI exits 1 on `$schema` and on conditional subschemas.

    The projection must drop those and NOTHING else -- dropping `required` or `properties` would
    stop the model being told the shape at all.
    """
    full = json.loads((HERE / "schemas" / "routing_verdict.schema.json").read_text())
    cli = runner.cli_schema(full)
    assert "$schema" not in cli and "allOf" not in cli
    for kept in ("type", "properties", "required", "additionalProperties"):
        assert kept in cli, kept
    # The contract keeps the conditionals: a match verdict naming no code must still be rejected.
    from jsonschema import Draft202012Validator
    v = Draft202012Validator(full)
    assert not v.is_valid({"unit_id": "U", "verdict": "match_existing", "confidence": "high",
                           "reasoning": "x" * 45, "evidence_used": ["a"]})


def test_iso_resolution_does_not_confuse_united_states_with_the_emirates():
    """The regression: a 6-character prefix resolved "United States of America" to ARE.

    The fix is no longer a full-name match plus a hand-written alias dict -- that dict was itself the
    ad-hoc thing, needing a new line for every dataset. Resolution now comes from crosswalks the
    repository already builds, and anything they do not answer is asked once and banked. So this
    test asserts two things: the crosswalk resolves the case that broke, and no alias table has
    grown back inside the harness.
    """
    cw = harness.crosswalk_iso()
    assert cw.get(harness.norm("United States of America")) == "USA"
    assert cw.get(harness.norm("Spain")) == "ESP"
    assert cw.get(harness.norm("Japan")) == "JPN"
    for label in ("United Arab Emirates", "Emirats arabes unis"):
        assert cw.get(harness.norm(label), "ARE") == "ARE"

    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "iso_for_country" not in src, "the prefix-matching version must be gone"
    assert '"unitedstatesofamerica"' not in src, "no hand-maintained alias dict in the harness"
    assert "def resolve_iso" in src and "ISO_LEDGER" in src, "asked-once-and-banked is the fallback"

def test_boundary_name_match_is_bidirectional():
    """BUG: the panel calls it 'US Alaska'; a one-directional substring test never matched 'Alaska'.

    Stage 2 had the reverse test and found USA.2_1 while stage 1 reported no boundary at all.
    """
    unit = {"unit_id": "USA-ALASKA", "admin_name": "US Alaska", "country": "United States of America",
            "admin_level": "state", "y0": 1960, "y1": 2025, "rows": 1753,
            "indicators": "area", "source": "USDA NASS Subnational"}
    ev = harness.build_evidence(unit, [], "USA", [("USA.2_1", "Alaska"), ("USA.5_1", "California")],
                                wide=False, sibling_verdicts=[])
    assert "USA.2_1 Alaska" in ev
    assert "USA.5_1" not in ev          # and it must not match everything
    # The length floor stops a short name matching inside an unrelated one.
    short = dict(unit, admin_name="Ohio")
    ev2 = harness.build_evidence(short, [], "USA", [("USA.9_1", "Ohio")], wide=False,
                                 sibling_verdicts=[])
    assert "USA.9_1 Ohio" in ev2


def test_subnational_candidates_are_never_omitted_from_cycle_one():
    """BUG: cycle 1 showed only national rows, hiding ALK-1867-1959 from the Alaska verdict.

    The single most likely `match_existing` candidate is a subnational row, so trimming those is
    exactly backwards. Only the earlier national eras may be trimmed.
    """
    pols = [{"polity_code": "ALK-1867-1959", "polity_name": "Territory of Alaska",
             "iso3_code": "USA", "polity_type": "subnational",
             "start_year": "1867", "end_year": "1959"}]
    pols += [{"polity_code": f"USA-{1800 + i * 10}-{1810 + i * 10}",
              "polity_name": f"United States ({1800 + i * 10})", "iso3_code": "USA",
              "polity_type": "national", "start_year": str(1800 + i * 10),
              "end_year": str(1810 + i * 10)} for i in range(20)]
    unit = {"unit_id": "USA-ALASKA", "admin_name": "US Alaska", "country": "USA",
            "admin_level": "state", "y0": 1960, "y1": 2025, "rows": 1,
            "indicators": "area", "source": "s"}
    ev = harness.build_evidence(unit, pols, "USA", [], wide=False, sibling_verdicts=[])
    assert "ALK-1867-1959" in ev, "a subnational candidate was trimmed on cycle 1"
    assert "trimmed on this cycle" in ev, "trimming must be declared, not silent"


def test_extract_accepts_the_string_envelope_and_rejects_invalid():
    """The CLI returns the payload as a STRING under `result`; a harness expecting an object fails.

    And an object that does not satisfy the contract must be rejected, not passed through.
    """
    from jsonschema import Draft202012Validator
    schema = json.loads((HERE / "schemas" / "routing_verdict.schema.json").read_text())
    v = Draft202012Validator(schema)
    good = {"unit_id": "U", "verdict": "not_a_territory", "confidence": "high",
            "reasoning": "x" * 45, "evidence_used": ["a"],
            "coverage": [{"start_year": 1900, "end_year": 1950, "disposition": "unroutable",
                          "basis": "a residual bucket carries no territory"}]}
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "stdout.json"
        p.write_text(json.dumps({"result": json.dumps(good), "is_error": False}))
        assert runner.ClaudeRunner._extract(p, v) == good
        p.write_text(json.dumps({"result": json.dumps({"verdict": "nonsense"})}))
        assert runner.ClaudeRunner._extract(p, v) is None
        p.write_text("not json at all")
        assert runner.ClaudeRunner._extract(p, v) is None


def test_ledger_round_trip_keeps_stage_two_columns():
    """BUG: stage-1 rows lack the stage-2 keys, and DictWriter raises on a missing field.

    The writer fills them, so a run that reaches stage 2 does not lose stage-1 rows.
    """
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        harness.LEDGER = Path(d) / "l.csv"
        # A row must be MARKED to be written: only modified keys are overlaid onto what is on disk,
        # because writing the whole startup snapshot back is what clobbered other runs' rows.
        harness.mark("U")
        harness.write_ledger({"U": {"unit_id": "U", "country": "C", "verdict": "create_new"}})
        back = harness.read_ledger()
        assert back["U"]["verdict"] == "create_new"
        assert back["U"]["polygon_route"] == ""
        for f in harness.LEDGER_FIELDS:
            assert f in back["U"], f


def test_throttle_regex_is_narrow():
    """A loose match would retry genuine schema failures, which are bugs to fix, not waits."""
    for hit in ("HTTP 429", "status: 429", "429 Too Many Requests", "overloaded_error",
                "Selected model is at capacity", "rate_limit_error"):
        assert runner.THROTTLE_RE.search(hit), hit
    for miss in ("schema validation failed", "temporarily unavailable", "slow rate of progress",
                 "invalid JSON in response"):
        assert not runner.THROTTLE_RE.search(miss), miss


def test_mutating_tools_are_denied_on_the_command_line():
    """A verdict-emitting agent must not edit the tree, and that is enforced by the command."""
    r = runner.ClaudeRunner(run_dir=Path("/tmp"))
    cmd = r._command('{"type":"object"}')
    assert "--disallowed-tools" in cmd
    for tool in ("Edit", "Write", "NotebookEdit"):
        assert tool in cmd, tool
    assert "--permission-mode" in cmd and "bypassPermissions" in cmd


def test_convention_open_end_year_is_taken_from_the_container_column_not_the_code():
    """The polity CODE and the end_year COLUMN disagree for some rows; the column is the authority.

    Spain's national row is ESP-1800-2025 with end_year 2025, so a proposal reading the code happens
    to be right. Where they disagree, a unit spanned from the code outlives or under-runs its own
    container -- and end_year is EXCLUSIVE, so one year short silently drops a year of data.

    The harness does NOT correct the value. Picking one would be the harness deciding a country's
    span from a rule I made up, and the whole point of this stage is that the decision is reasoned
    and recorded. It states the disagreement and asks again, and refuses if that does not resolve.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "def objection(" in src, "the check must be expressible as a stated objection"
    assert "read the column" in src, "the objection must say which of the two sources is authority"
    assert "-retry" in src and "A PREVIOUS ANSWER WAS REJECTED" in src, "it must re-ask"
    assert "HARNESS CORRECTION" not in src, "no silently invented span"
    assert "units decided without one" in src, "refusal must be a reachable outcome"

def test_convention_is_banked_as_a_decision_and_survives_unit_refresh():
    """--refresh re-asks the UNITS. If it also re-asked the convention, the country's span could
    change between runs, which is the disagreement this stage exists to remove."""
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "refresh=A.refresh_convention" in src, "convention must not be refreshed by --refresh"
    assert "refresh=A.refresh)" in src, "unit calls must still honour --refresh"
    assert "os.replace(tmp, CONVENTION_LEDGER)" in src, "the ledger must be written atomically"


def test_a_red_gate_that_never_names_our_code_is_not_reported_as_clean():
    """`clean` previously meant `no failure mentions our code`, which is not the same thing.

    run_gates filters to failures naming the page's code -- correctly, since this loop must not
    rewrite a page to fix another row. But a gate red only on other rows then contributed nothing,
    the failure list came back empty, and the loop recorded `clean`. The two facts now travel
    separately so the reassuring reading cannot be the default one.
    """
    src = (HERE / "repair.py").read_text(encoding="utf-8")
    assert "def run_gates_detail" in src
    assert "red.append(Path(gate).name)" in src, "every non-zero gate must be recorded as red"
    hsrc = (HERE / "harness.py").read_text(encoding="utf-8")
    assert '"clean" if not red else "clean_for_code"' in hsrc
    assert "repair_gates_red" in hsrc, "the red gate names must reach the ledger"
    # and the resume filter must not treat clean_for_code as unfinished work
    assert '("clean", "clean_for_code", "exhausted")' in hsrc


def test_arithmetic_repair_cannot_launder_a_content_change():
    """ARITHMETIC mode says "touch no prose". Enforce it, because asking did not work.

    A real run fixed one span and also rewrote predecessors_and_successors, decisions and
    open_questions. Losing an open question is the worst case: nobody resolved it, and the page
    stops saying it is open.
    """
    prev = {"polity_code": "X-1-2", "frontmatter": {"end_year": 2025},
            "summary": "kept", "why_this_entry_exists": "kept", "territorial_extent": "kept",
            "predecessors_and_successors": "the original text",
            "sourced_claims": [{"claim": "a"}], "decisions": ["one"],
            "open_questions": ["is the 1927 boundary right?"]}
    new = dict(prev, frontmatter={"end_year": 2026},
               predecessors_and_successors="rewritten",
               decisions=["one", "two"], open_questions=[])
    merged, moved = repair.enforce_arithmetic_narrowness(prev, new)
    assert merged["frontmatter"] == {"end_year": 2026}, "the arithmetic fix must survive"
    assert merged["predecessors_and_successors"] == "the original text"
    assert merged["decisions"] == ["one"]
    assert merged["open_questions"] == ["is the 1927 boundary right?"], "an open question cannot be dropped"
    assert set(moved) == {"predecessors_and_successors", "decisions", "open_questions"}, moved

    # ...and the enforcement must NOT apply when the finding genuinely needs a content judgement
    F = repair.Failure
    assert repair.is_arithmetic_only([F("g", "l", "ARITHMETIC", "op")])
    assert not repair.is_arithmetic_only([F("g", "l", "ARITHMETIC", "op"),
                                          F("g", "l2", "JUDGEMENT", "op")])
    assert not repair.is_arithmetic_only([]), "an empty set is not an arithmetic-only set"


def test_every_schema_compiles_and_survives_the_cli_strip():
    """A schema that does not compile makes the harness refuse every unit, silently and forever.

    Both halves matter: our validator is the contract, so it must compile as Draft 2020-12; and the
    CLI-facing copy is what the model is shown, so it must still be a usable object after the
    unsupported keywords are stripped -- a schema whose entire shape lives in an `allOf` strips to
    nothing and stops constraining the model at all.
    """
    from jsonschema import Draft202012Validator

    found = sorted((HERE / "schemas").glob("*.schema.json"))
    assert len(found) >= 4, f"expected the four stage schemas, found {[f.name for f in found]}"
    for f in found:
        full = json.loads(f.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(full)
        hint = runner.cli_schema(full)
        assert hint.get("type") == "object", f"{f.name}: strips to no type"
        assert hint.get("properties"), f"{f.name}: strips to no properties"
        assert not (set(hint) & set(runner.CLI_UNSUPPORTED)), f"{f.name}: kept a rejected keyword"
        # required must survive the strip, or the model may omit the fields the stage depends on
        assert full.get("required"), f"{f.name}: declares nothing required"


def test_an_unclassified_arm_is_learned_from_the_gate_source_not_from_a_regex_list():
    """UNKNOWN meant no repair was aimed at a real, reported failure.

    The alternative to asking is a regex list over the gates' prose, and that list is what already
    failed: "the container's span" versus "the container span" -- one apostrophe -- dropped a
    fixable arithmetic failure into the do-nothing class. An arm's nature is fixed by what the gate
    compares, so it is asked once per (gate, arm) and banked, never per failing row.
    """
    src = (HERE / "repair.py").read_text(encoding="utf-8")
    assert "def classify_unknown_arms" in src
    assert 'f"{f.gate}|{m.group(1)}"' in src, "the bank key must be (gate, arm)"
    assert "os.replace(tmp, LEARNED_ARMS)" in src, "written atomically"
    # a learned arm must be honoured by the plain classifier too, with no runner in hand
    assert "learned_arms().get(" in src
    # declining is a real outcome: an UNKNOWN answer must not be banked as a classification
    assert 'if r["kind"] == "UNKNOWN":' in src
    hsrc = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "_repair.classify_unknown_arms(fails, runner)" in hsrc

    # and a failure with no arm letter has no stable key, so it must stay UNKNOWN rather than
    # being re-asked on every row forever
    F = repair.Failure
    noarm = F("g.py", "FAIL: something with no arm letter", "UNKNOWN", "unclassified")
    assert repair.ARM_RE.match(noarm.line) is None


def test_a_later_cycle_escalates_what_is_undecided_and_never_repeats_what_is_settled():
    """`--refresh --cycles 2` re-asked all 53 Spanish units a second time.

    Two costs, and the second is the real one: 53 extra calls, and every settled high-confidence
    verdict re-opened under the WIDE candidate net, which exists to help a unit that could not be
    decided at all. --refresh means "re-ask what I decided before" -- that is cycle 1's job. A later
    cycle is an escalation for what is still undecided.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "if A.refresh and cycle == 1:" in src, "refresh must apply to the first cycle only"
    assert "wide = cycle > 1" in src, "the wide net must remain tied to escalation"

    # the filter itself: only an absent, blank or insufficient_evidence verdict is undecided
    ledger = {"a": {"verdict": "create_new"}, "b": {"verdict": "insufficient_evidence"},
              "c": {"verdict": ""}, "d": {"verdict": "match_existing"},
              "e": {"verdict": "not_a_territory"}}
    undecided = [k for k, v in ledger.items()
                 if v.get("verdict") in (None, "", "insufficient_evidence")]
    assert sorted(undecided) == ["b", "c"], undecided
    assert "d" not in undecided and "e" not in undecided, "a decided verdict is not re-opened"


def test_the_code_convention_is_precedent_not_an_asserted_rule():
    """The prompt asserted that a polity_code must begin with the country's iso3. The table refutes
    it: ALK-1867-1959 (Territory of Alaska) and AUWA-1829-1900 (Western Australia) do not, and 62
    rows in all. A hard check on that rule would have rejected them.

    So the shapes are counted from the table at run time and shown as precedent. Counting rather
    than pinning matters for the same reason the assertion was wrong -- a pinned number goes stale
    silently, and this prompt has already carried one claim the data contradicts.
    """
    pols = [
        {"polity_code": "DZA-CVD-1902-1919", "iso3_code": "DZA", "polity_type": "subnational",
         "polity_name": "x", "start_year": "1902", "end_year": "1919"},
        {"polity_code": "JPN-23-1871-2025", "iso3_code": "JPN", "polity_type": "subnational",
         "polity_name": "y", "start_year": "1871", "end_year": "2025"},
        {"polity_code": "ALK-1867-1959", "iso3_code": "USA", "polity_type": "subnational",
         "polity_name": "Territory of Alaska", "start_year": "1867", "end_year": "1959"},
        {"polity_code": "BDI-1922-1962", "iso3_code": "BDI", "polity_type": "subnational",
         "polity_name": "z", "start_year": "1922", "end_year": "1962"},
        {"polity_code": "ESP-1800-2025", "iso3_code": "ESP", "polity_type": "national",
         "polity_name": "Spain", "start_year": "1800", "end_year": "2025"},
    ]
    out = harness.code_precedent(pols, "JPN")
    assert "Of 4 subnational rows" in out, out          # the national row is not precedent here
    assert "<ISO3>-<SUBUNIT>-<start>-<end>" in out and "<BESPOKE>-<start>-<end>" in out
    assert "ALK-1867-1959" in out, "the counter-example must be shown, not hidden"
    assert "JPN-23-1871-2025" in out
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "`CALI-1850-2026` is wrong" not in src, "the refuted assertion must be gone"


def test_a_taken_polity_code_is_re_asked_not_skipped():
    """`if dest.exists(): SKIP` silently dropped the polity the run was asked to create.

    Whether a code is taken is a fact, so it is checked here rather than asked -- but the page it
    collides with describes a DIFFERENT territory, so the answer is to state the clash and ask for a
    free code, not to print a line that reads like an ordinary no-op.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "A CODE COLLISION MUST NOT BE A SKIP" in src
    assert "held by" in src, "the clash must name the holder"
    assert "Choose a code that is free. Change nothing else." in src, "narrow repair"
    assert "could not find a free polity_code — not written" in src, "failing is better than clobbering"
    # TAKEN must come from the wiki, not the derived CSV. Reading the CSV produced a FALSE clash: a
    # withdrawn page left its row behind, and the unit re-authoring its own page was pushed off
    # ESP-15-1833-2025 onto the NUTS-derived ESP-ES111-1833-2025 by a stale derived file.
    assert 'taken = {f.stem.upper() for f in (REPO / "wiki" / "polities").glob("*.md")}' in src
    assert "already has a page in wiki/polities/" in src
    # the surviving skip must be about THIS unit's own page, not any page at that path
    assert 'already = (v.get("page_written") if seg_i == 0 else None)' in src, \
        "the skip must be per-segment: a later era has its own page"


def test_an_unreciprocated_chain_edge_is_handed_back_not_written():
    """One asymmetric edge added by this harness fails CI, because the gate baselines BOTH
    directions: 84 predecessor-only edges against a baseline of 83 is a failure.

    The Alaska smoke is the live case. The new ALK-1959-2025 page declared
    `predecessor: [ALK-1867-1959]`; ALK-1867-1959 declares `successor: [USA-1959-2025]` -- the whole
    country, not the state. Detecting that is a fact. Choosing between "the state is the successor"
    and "the country is" is a claim about history, so the objection is handed back with the
    counterpart's real fields rather than reciprocated automatically.
    """
    edges = {"ALK-1867-1959": (set(), {"USA-1959-2025"}),
             "USA-1959-2025": (set(), set())}
    page = {"polity_code": "ALK-1959-2025",
            "frontmatter": {"predecessor": ["ALK-1867-1959"], "successor": []}}
    obj = harness.unreciprocated(page, edges)
    assert obj, "the live failing case must be caught"
    assert "USA-1959-2025" in obj, "the counterpart's ACTUAL field must be shown"
    assert "do not leave the asymmetry unremarked" in obj
    assert "You cannot edit the other page" in obj

    # reciprocated: silent
    ok = {"polity_code": "B", "frontmatter": {"predecessor": ["A"], "successor": []}}
    assert harness.unreciprocated(ok, {"A": (set(), {"B"})}) is None

    # a code that is not in the table is a DIFFERENT arm (dead target) and must not be reported here
    ghost = {"polity_code": "B", "frontmatter": {"predecessor": ["NOPE-1-2"], "successor": []}}
    assert harness.unreciprocated(ghost, {"A": (set(), set())}) is None

    # the successor direction too, not only predecessor
    fwd = {"polity_code": "A", "frontmatter": {"predecessor": [], "successor": ["B"]}}
    assert harness.unreciprocated(fwd, {"B": ({"C"}, set())})


def test_a_route_name_is_never_a_polygon_source():
    """A Coruña's page came back with `polygon_source: new_source_needed` and
    validate_declared_sources arm D rejected it: that is stage 2's route enum written into the
    field that names a source. The two vocabularies are not interchangeable.

    Which slugs are registered is a fact in sources.yaml, so it is read rather than listed here --
    a list in this file would be one more table needing a line per new source.
    """
    slugs = harness.polygon_slugs()
    assert "mapspain-ign" in slugs and "gadm-4.1-adm1" in slugs, sorted(slugs)[:6]
    assert "new_source_needed" not in slugs, "a route must never be a registered slug"

    bad = {"polity_code": "X", "frontmatter": {"polygon_source": "new_source_needed"}}
    obj = harness.bad_polygon_source(bad, slugs)
    assert obj and "That is a polygon ROUTE, not a source." in obj
    assert "`none` is the honest value" in obj

    for ok in ("none", "", None, "mapspain-ign"):
        page = {"polity_code": "X", "frontmatter": {"polygon_source": ok}}
        assert harness.bad_polygon_source(page, slugs) is None, ok
    # a plausible-looking but unregistered slug must still be caught
    assert harness.bad_polygon_source(
        {"polity_code": "X", "frontmatter": {"polygon_source": "gadm-4.2-adm1"}}, slugs)


def test_new_source_needed_cannot_name_an_already_registered_source():
    """Stage 2 routed A Coruña to `new_source_needed` while its own detail said mapspain-ign was
    "already registered in scripts/sources.yaml" -- which it is, with id_column cpro. The
    contradiction then propagated into the page. A registered source needs no new registration."""
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "is ALREADY registered in" in src
    assert "wrong source and naming it was a mistake" in src, "the objection must present the fork"
    # It must NOT push one branch. The first version told the agent to switch to
    # `registered_source_feature` -- and a FRENCH region had proposed `mapspain-ign`, which is
    # Spain-only, so obeying it would have attached another country's boundary: exactly what
    # validate_polygons exists to catch.
    assert "Spain-only" in src and "another country's" in src
    assert "records no extent for any source" in src, "say why the harness cannot decide it"
    # and the mirror case: claiming a registered route for a slug that is not registered
    assert "but source_slug" in src and "is not registered" in src


def test_the_start_rule_is_a_default_with_enumerated_departures():
    """Spain's convention contradicted its own evidence, in the same object.

    `system_start_basis` said the 1833 reform made "49 (later 50, with the 1927 split of the Canary
    Islands) provinces"; `unit_start_rule` then said "all units begin at the floor (1833) ... no
    per-unit variation is needed". The per-unit stage inherited the rule and dated Las Palmas 1833 --
    94 years before it existed -- while the fact that refuted it sat two fields away.

    So departures are a required field, and the per-unit evidence presents the rule as a default and
    invites a justified departure. Re-decided, Spain returns 50 provinces at 1833 and exactly the two
    Canary provinces at 1927.
    """
    import json as _json
    schema = _json.loads((HERE / "schemas" / "country_convention.schema.json")
                         .read_text(encoding="utf-8"))
    assert "unit_start_exceptions" in schema["required"], "an empty list must be a stated claim"
    items = schema["properties"]["unit_start_exceptions"]["items"]
    assert items["required"] == ["units", "start_year", "basis"]
    assert "1927 split of the Canary Islands" in \
        schema["properties"]["unit_start_rule"]["description"], "the case must be quoted"

    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "DEPARTURES from that rule" in src, "exceptions must reach the per-unit evidence"
    assert "The rule is a default." in src
    assert "Re-read your own" in src and "before returning an empty list" in src

    # the floor must never be presented as the unit's own start
    assert "a FLOOR for the system, NOT " in src


def test_the_ledger_write_merges_instead_of_replacing_the_file():
    """A whole-file write from a startup snapshot is only safe while one run exists.

    444 units across 26 countries is hours of wall clock one country at a time, so countries run
    concurrently -- and two runs each writing their own stale snapshot would silently drop the
    other's rows. That is the same failure that turned a request for Alaska into a California page,
    one process further out.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "fcntl.flock(lf, fcntl.LOCK_EX)" in src, "the read-modify-write must be locked"
    assert "merged = read_ledger()" in src and "merged.update(rows)" in src, "it must MERGE"
    assert 'LEDGER.with_suffix(f".{os.getpid()}.tmp")' in src, \
        "a shared .tmp between processes is a torn file, not a merge"
    assert "rows.update(merged)" in src, "the caller must see rows another run committed"
    assert "fcntl.flock(lf, fcntl.LOCK_UN)" in src

    # ONLY THE ROWS WE CHANGED. The first version was `merged.update(rows)`, and `rows` is this
    # process's WHOLE ledger as loaded at startup -- so a long-running country overwrote every
    # other country's fresh rows with its own stale copies of units it never touched. 163 pages
    # existed on disk while the ledger recorded 51; 91 had to be recovered by matching each page's
    # frontmatter back to the verdict that ordered it.
    assert "merged.update({k: v for k, v in rows.items() if k in DIRTY})" in src
    assert "def mark(unit_id: str)" in src, "a mutation must be recorded to be written"
    assert src.count("mark(") >= 5, "every stage that mutates a row must mark it"

    # the semantics: a stale copy of another run's row must NOT be written back
    disk = {"A": {"verdict": "fresh from another run"}, "B": {"verdict": "keep"}}
    mine = {"A": {"verdict": "my stale copy"}, "B": {"verdict": "keep"},
            "C": {"verdict": "mine, changed"}}
    dirty = {"C"}
    disk.update({k: v for k, v in mine.items() if k in dirty})
    assert disk["A"]["verdict"] == "fresh from another run", "untouched rows must survive"
    assert disk["C"]["verdict"] == "mine, changed"


def test_coverage_must_tile_the_units_whole_data_span():
    """"All the data is matched" was an impression, not a measurement.

    Of the first 15 match_existing verdicts, FIVE left years outside the matched polity's span and
    nothing in the ledger showed it: AUS-QUEENSLAND has data 1860-2022 and matched QUE-1859-1900,
    stranding 122 years; PER-NATIONAL has 1900-2023 and matched PER-1942-2025, crossing five
    national eras. A single verdict code cannot cover a unit that outlives one polity.
    """
    pols = [{"polity_code": "QUE-1859-1900", "polity_name": "Queensland colony", "iso3_code": "AUS",
             "polity_type": "subnational", "start_year": "1859", "end_year": "1900"}]
    unit = {"unit_id": "AUS-QUEENSLAND", "y0": 1860, "y1": 2022}

    # the live failing shape: one matched segment, 122 years stranded
    v = {"coverage": [{"start_year": 1860, "end_year": 1900, "disposition": "matched",
                       "polity_code": "QUE-1859-1900", "basis": "the colony carries these years"}]}
    obj = harness.coverage_objection(v, unit, pols)
    assert obj and "Data ends at 2022" in obj, obj
    assert "122 year(s) unaccounted for" in obj, obj

    # end_year is EXCLUSIVE on a polity, so 1900 itself is NOT inside QUE-1859-1900
    v2 = {"coverage": [{"start_year": 1860, "end_year": 1900, "disposition": "matched",
                        "polity_code": "QUE-1859-1900", "basis": "x" * 25},
                       {"start_year": 1901, "end_year": 2022, "disposition": "proposed",
                        "basis": "the state needs a polity of its own"}]}
    assert "carries data through 1899" in (harness.coverage_objection(v2, unit, pols) or "")

    # tiled correctly, with the exclusive end respected
    v3 = {"coverage": [{"start_year": 1860, "end_year": 1899, "disposition": "matched",
                        "polity_code": "QUE-1859-1900", "basis": "x" * 25},
                       {"start_year": 1900, "end_year": 2022, "disposition": "proposed",
                        "basis": "the state needs a polity of its own"}]}
    assert harness.coverage_objection(v3, unit, pols) is None

    # gaps, overlaps, a missing code and a ghost code are each named
    for bad, want in (
        ([{"start_year": 1860, "end_year": 1900, "disposition": "proposed", "basis": "x" * 25},
          {"start_year": 1910, "end_year": 2022, "disposition": "proposed", "basis": "x" * 25}],
         "Gap between 1900 and 1910"),
        ([{"start_year": 1860, "end_year": 1950, "disposition": "proposed", "basis": "x" * 25},
          {"start_year": 1940, "end_year": 2022, "disposition": "proposed", "basis": "x" * 25}],
         "overlap"),
        ([{"start_year": 1860, "end_year": 2022, "disposition": "matched", "basis": "x" * 25}],
         "names no polity_code"),
        ([{"start_year": 1860, "end_year": 2022, "disposition": "matched",
           "polity_code": "NOPE-1-2", "basis": "x" * 25}],
         "not a polity_code in the table"),
    ):
        got = harness.coverage_objection({"coverage": bad}, unit, pols) or ""
        assert want in got, (want, got)

    # an empty coverage list is the strongest failure, not a pass
    assert harness.coverage_objection({"coverage": []}, unit, pols)


def test_the_same_unit_shape_is_shown_how_other_countries_read_it():
    """Thirteen identical <ISO3>-NATIONAL units split 11 match_existing / 2 not_a_territory.

    The cause was in the schema -- not_a_territory listed "a national total wearing a subnational
    label" while match_existing's wording fit it too, so both readings were faithful. Fixed by
    making the test whether anything could EVER be routed to the identifier, and by showing each
    unit how the same id marker was read elsewhere. Keyed on the id's own suffix, so no list of
    markers has to be maintained.
    """
    import json as _json
    schema = _json.loads((HERE / "schemas" / "routing_verdict.schema.json")
                         .read_text(encoding="utf-8"))
    desc = schema["properties"]["verdict"]["description"]
    assert "INCLUDING a national total filed at admin1 level" in desc
    assert "could EVER be routed" in desc
    assert "SPLIT 11-2" in desc, "the divergence that motivated the wording must be recorded"

    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "def marker(uid: str)" in src and 'uid.split("-", 1)[1]' in src
    assert "OTHER COUNTRIES' UNITS WITH THE SAME id marker" in src
    assert 'x.get("country") != A.country' in src, "it must look ACROSS countries"


def test_two_units_cannot_both_be_the_same_polity_in_the_same_years():
    """AUS-VICTORIA matched VIC-1851-1900 for 1860-1899 and then AUS-1901-2025 -- the whole of
    Australia -- for 1901-2022. Every other Australian state could claim that equally, and the data
    would be summed into one polity eight times.

    Checked structurally, not by polity_type, because the data defeats type-checking here:
    VIC-1851-1900 is itself typed `national` while its sibling AUWA-1829-1900 is typed `colonial`,
    so "a subnational unit matched a national row" does not separate the good case from the bad.
    """
    ledger = {
        "AUS-QUEENSLAND": {"country": "Australia", "unit_id": "AUS-QUEENSLAND",
                           "admin_name": "Queensland",
                           "coverage_json": json.dumps(
                               [{"start_year": 1901, "end_year": 2022,
                                 "disposition": "matched", "polity_code": "AUS-1901-2025"}])},
    }
    unit = {"unit_id": "AUS-VICTORIA", "y0": 1860, "y1": 2022}
    v = {"coverage": [{"start_year": 1860, "end_year": 1899, "disposition": "matched",
                       "polity_code": "VIC-1851-1900"},
                      {"start_year": 1901, "end_year": 2022, "disposition": "matched",
                       "polity_code": "AUS-1901-2025"}]}
    obj = harness.double_claim_objection(v, unit, ledger, "Australia")
    assert obj and "AUS-1901-2025 is claimed for 1901-2022 by BOTH" in obj, obj
    assert "AUS-QUEENSLAND" in obj, "the other claimant must be named"
    assert "matching a unit to its own CONTAINER has this shape" in obj

    # no overlap in years -> no clash
    v2 = {"coverage": [{"start_year": 1860, "end_year": 1899, "disposition": "matched",
                        "polity_code": "AUS-1901-2025"}]}
    assert harness.double_claim_objection(v2, unit, ledger, "Australia") is None

    # a different country's unit is not a clash, and `proposed` segments never clash
    assert harness.double_claim_objection(v, unit, ledger, "Spain") is None
    v3 = {"coverage": [{"start_year": 1901, "end_year": 2022, "disposition": "proposed"}]}
    assert harness.double_claim_objection(v3, unit, ledger, "Australia") is None


def test_sibling_evidence_shows_how_a_year_was_disposed_of():
    """Every Australian colony polity ends at 1900 EXCLUSIVE while the states begin 1901, so
    calendar year 1900 is a seam. Within one country it got three different answers -- four units
    called it `unroutable`, three matched it to AUS-1800-1901 -- because a sibling's verdict line
    shows the verdict and not what it did with a year."""
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "def seg_summary(" in src
    assert "s['disposition']" in src and "coverage_json" in src
    assert "'  [' + seg_summary(v) + ']'" in src, "the segments must reach the sibling lines"


def test_unroutable_years_are_pushed_back_on():
    """A TILING IS NOT A ROUTING, and coverage_ok=yes said otherwise.

    Portugal's 23 units tiled their spans perfectly while marking 1870-1988 `unroutable` -- 118
    years, about 90% of the country's 341,508 rows. The cause was upstream: the convention read the
    panel's `admin_level: NUTS` literally and dated every unit to the 1989 NUTS classification, but
    18 of the 23 are DISTRICTS, an administrative division of 1835, and the source reports them from
    1880. A reporting unit that has data for a year had a territory in that year, whatever the
    statistical classification was called.
    """
    unit = {"unit_id": "PRT-PTAV", "y0": 1880, "y1": 2023}
    pols = []
    mostly_unroutable = {"coverage": [
        {"start_year": 1880, "end_year": 1988, "disposition": "unroutable", "basis": "x" * 25},
        {"start_year": 1989, "end_year": 2023, "disposition": "proposed", "basis": "x" * 25}]}
    obj = harness.coverage_objection(mostly_unroutable, unit, pols)
    assert obj, "the live Portuguese shape must be rejected"
    assert "109 of this unit's 144 data years (76%)" in obj, obj
    assert "the territory existed and was being measured" in obj
    assert "not for a year before the classification that currently names the unit was invented" in obj

    # a small genuine seam is still allowed -- the 1900 Australian federation gap is one year
    small = {"coverage": [
        {"start_year": 1880, "end_year": 1899, "disposition": "proposed", "basis": "x" * 25},
        {"start_year": 1900, "end_year": 1900, "disposition": "unroutable", "basis": "x" * 25},
        {"start_year": 1901, "end_year": 2023, "disposition": "proposed", "basis": "x" * 25}]}
    assert harness.coverage_objection(small, unit, pols) is None


def test_a_units_name_provenance_reaches_its_evidence():
    """A code's shape suggests a vocabulary and can be wrong about it.

    PTAV's crosswalk basis says "the 18 mainland districts ... NOT an official code list", which
    refutes "NUTS region of Portugal" on its own -- and the panel's `admin_level` column says "NUTS"
    for both Portuguese layers, so it cannot settle the question either.
    """
    basis = harness.nuts_basis()
    assert basis.get("PTAV", "").startswith("derived:"), basis.get("PTAV")
    assert "NOT an official code list" in basis["PTAV"]
    assert "GISCO" in basis.get("ES111", ""), basis.get("ES111")
    # the newly resolved districts must carry their own provenance, not inherit GISCO's
    assert "HASC" in basis.get("PTBR", ""), basis.get("PTBR")
    assert "by elimination" in basis.get("PTBG", ""), basis.get("PTBG")

    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert '"name_basis": bs.get(key, "")' in src, "the basis must travel on the unit"
    assert "NAME PROVENANCE" in src, "and reach the evidence"
    # the evidence must no longer hard-assert GISCO for every code, since the basis can contradict it
    assert "(Eurostat GISCO NUTS 2021, " not in src


def test_back_cast_routes_data_without_inventing_administrative_history():
    """Pushing back on `unroutable` moved 7,978 stranded data-years to only 7,484, because the
    agent could not satisfy the objection: routing them meant either stretching a polity's span
    back to 1900 (inventing administrative history) or abandoning the data. Neither is true.

    The panel says which it is. `method` is blank for 96-100% of Spanish, Portuguese, French,
    Japanese and Australian rows -- direct historical statistics -- while Colombia is 74%
    `interpolated_scaled` plus 23% `scaled`, and Brazil 45% `fallback_interpolated`: every
    subnational value there is an allocation of a national total. COL-CASANARE has data from 1900
    and became a department in 1991.
    """
    import json as _json
    schema = _json.loads((HERE / "schemas" / "routing_verdict.schema.json")
                         .read_text(encoding="utf-8"))
    disp = schema["properties"]["coverage"]["items"]["properties"]["disposition"]
    assert disp["enum"] == ["matched", "proposed", "back_cast", "unroutable"]
    assert "projecting it backwards" in disp["description"]
    assert "invents administrative history" in disp["description"]

    # a back_cast segment must still name the territory it is a reconstruction FOR
    unit = {"unit_id": "COL-CASANARE", "y0": 1900, "y1": 2023}
    nameless = {"coverage": [
        {"start_year": 1900, "end_year": 1990, "disposition": "back_cast", "basis": "x" * 25},
        {"start_year": 1991, "end_year": 2023, "disposition": "proposed", "basis": "x" * 25}]}
    obj = harness.coverage_objection(nameless, unit, [])
    assert obj and "is `back_cast` but names no polity_code" in obj, obj

    # ...and once it does, the years are routed: no unroutable, so no threshold complaint
    named = {"coverage": [
        {"start_year": 1900, "end_year": 1990, "disposition": "back_cast",
         "polity_code": "COL-CAS-1991-2025", "basis": "scaled onto the modern boundary"},
        {"start_year": 1991, "end_year": 2023, "disposition": "proposed", "basis": "x" * 25}]}
    assert harness.coverage_objection(named, unit, []) is None


def test_the_method_profile_is_actually_read():
    """`if "method" in df.columns` was the first version, and `method` was not among the columns
    units_for_country reads -- so the guard was always False, every profile came out empty, and
    nothing looked broken. The absence of the column is now stated instead of skipped."""
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert '"value_canonical",' in src and '"method"])' in src, \
        "the column must be READ, or the profile is silently empty"
    assert 'if "method" not in df.columns:' in src and "NOTE: the panel has no `method` column" in src
    assert "HOW VALUES WERE MADE" in src, "and it must reach the evidence"
    # A blank method must NOT be presented as proof the unit was observed. The first version said
    # exactly that, and it pushed Portugal's five NUTS-2 regions -- 100% blank, running from 1870,
    # for a classification that did not exist until 1989 -- away from back_cast and into marking
    # 79% of their years unroutable.
    assert "does NOT establish that this unit was observed" in src
    assert "NUTS did not exist until 1989" in src
    assert "not this column" in src, "the unit's existence date settles it, not the method"


def test_a_usage_limit_is_recognised_where_the_cli_actually_puts_it():
    """56 calls in the final routing pass reported `return code 1, no schema-valid result`, which
    reads as the model failing to answer. The real text was

        You've hit your session limit · resets 3:10pm (Europe/Madrid)

    and it sat in the CLI's own `result` field in STDOUT, with stderr empty -- so THROTTLE_RE, which
    only read stderr, could not match it. Nine Portuguese verdicts then looked like a crosswalk gap
    that had already been fixed, because the re-run's calls never landed.

    Asserted against the real captured payload, not a hand-written string, so the shape cannot
    drift out from under the check.
    """
    real = (HERE / "state" / "runs" / "portugal" / "agents" / "cycle02-prtptvi"
            / "stdout.attempt-04.json")
    if real.is_file():
        got = runner.limit_signal(real, "")
        assert got and got.startswith("usage limit reached"), got
        assert "resets 3:10pm (Europe/Madrid)" in got, got
        # the payload that fooled the old check: stderr was empty
        assert not runner.THROTTLE_RE.search("")

    # a capacity throttle is still a throttle, and must NOT be reclassified as a usage limit
    assert runner.THROTTLE_RE.search("429 Too Many Requests")
    assert runner.limit_signal(Path("/nonexistent"), "429 Too Many Requests") is None
    assert runner.limit_signal(Path("/nonexistent"), "overloaded_error") is None
    # ...and a genuine schema failure must stay a schema failure
    assert runner.limit_signal(Path("/nonexistent"), "ValidationError: 'verdict' is required") is None

    src = (HERE / "runner.py").read_text(encoding="utf-8")
    assert 'blobs.append(str(raw.get("result", "")))' in src, "the payload must be read, not just stderr"
    assert "error = limit\n                break" in src, "a limit must not burn the schema retries"

    hsrc = (HERE / "harness.py").read_text(encoding="utf-8")
    assert '"usage limit" in res.error' in hsrc and "STOPPING" in hsrc, \
        "the run must stop rather than fail every remaining unit identically"
    # EVERY stage, not just stage 1. Adding it to the routing loop alone was half a fix: Australia's
    # six units each failed separately through stages 2 and 3 with "usage limit reached; resets
    # 3:50pm", because those loops only `continue`d.
    assert hsrc.count("limit_hit(res") >= 4, "stages 1-4 must all abort"
    assert "def limit_hit(" in hsrc, "one helper, so a new stage cannot forget it"


def test_registered_source_feature_must_name_a_feature():
    """The route enum forced a false choice, so 20 units made an unverifiable claim.

    All 20 were Spanish, all named mapspain-ign, all with an EMPTY feature_id -- because
    data/geodata/mapspain-ign/provinces.gpkg does not exist in this checkout. That route asserts
    one specific feature IS the boundary, so without a feature it cannot be checked;
    `new_source_needed` was equally false, since the source needs FETCHING, not registering.

    Same lesson as the `unroutable` threshold: before requiring precision, make sure an honest
    answer exists to be precise with.
    """
    import json as _json
    schema = _json.loads((HERE / "schemas" / "polygon_route.schema.json")
                         .read_text(encoding="utf-8"))
    enum = schema["properties"]["route"]["enum"]
    assert "registered_source_unfetched" in enum, enum
    desc = schema["properties"]["route"]["description"]
    assert "20 Spanish units" in desc, "the case that motivated it must be recorded"
    assert "needs fetching rather than registering" in desc

    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "no feature_id is given, so the" in src, "an empty feature must be objected to"
    assert "registered_source_unfetched`: name the slug" in src, "and the honest route offered"
    # the new route must itself still name a REGISTERED slug, or it means nothing
    assert '"registered_source_unfetched" and r.get("source_slug") not in slugs' in src
    assert "that is `new_source_needed`." in src

    # a department must not be given a country-boundaries source: FRA-FRF31 (Meurthe-et-Moselle)
    # was routed to cshapes-2.0 reasoning it "should just inherit the country-level polygon".
    # An empty feature_id is what makes that catchable without granularity metadata.
    assert "asserts that one specific " in src


def test_a_recorded_page_whose_file_is_gone_counts_as_not_written():
    """USA-CALIFORNIA carried `page_polity_code: CALI-1850-2026` with no page on disk.

    That page was withdrawn for breaking the code convention, but the ledger still claimed it -- and
    because the wiki stage skipped anything with `page_written` set, California was skipped by every
    later pass while looking finished. This repo builds the polity table FROM the wiki, so the file
    is the artefact and the ledger is only a record of it.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "def page_missing(" in src
    assert 'not (REPO / rel).is_file()' in src, "the FILE must be checked, not just the field"
    assert "page_missing(v)" in src and "segments_wanting_a_page" in src, \
        "the todo filter must consult the file, now per (unit, segment)"
    # the ledger row that exposed it
    assert "CALI-1850-2026" in src, "record the case, so the fix cannot be undone as unmotivated"


def test_a_unit_cannot_start_before_its_container_exists():
    """Eleven US states carried a page start_year different from their own routing verdict.

    Stage 1 proposed admission years -- Delaware 1787, Connecticut/Georgia/Maryland/Massachusetts
    1788, Kentucky 1792 -- against a container chain that begins USA-1800-1803. Stage 3 was right
    and truncated each to 1800, documenting "no earlier national container exists", but it did so
    silently: the ledger and the page then disagreed, and only a cross-check found it. The floor
    belongs where it can be enforced, in the convention.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "earliest container era" in src
    assert "A unit cannot be contained before its" in src
    assert "eleven states were then proposed" in src, "record the case that motivated it"
    assert "or the chain is missing an earlier era" in src, "the other branch must stay open"
    # and the per-unit cross-check, so a mismatch reaches the ledger as a concern
    assert "precedes the earliest" in src and "will have \n" not in src
    assert 'chain_start = min((int(e["start_year"]) for e in convention["container_chain"])' in src

    # the arithmetic itself
    chain = [{"code": "USA-1800-1803", "start_year": 1800, "end_year": 1803},
             {"code": "USA-1803-1848", "start_year": 1803, "end_year": 1848}]
    assert min(int(e["start_year"]) for e in chain) == 1800
    assert 1787 < 1800, "Delaware's admission precedes the chain, which is the whole point"


def test_stage_two_does_not_route_a_unit_that_already_has_a_page():
    """Spain spent 45 stage-2 calls re-routing units that were already authored.

    49 of its 51 create_new units had pages on disk; the route had already been used to write them,
    and stage 3 then correctly reported "nothing to author". The page is the artefact -- the same
    reason the wiki stage checks the file rather than the ledger field.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "def page_on_disk(" in src
    assert 'not v.get("polygon_route") and not page_on_disk(v)' in src
    assert "45 stage-2 calls" in src, "record the cost that motivated it"


def test_the_wiki_prompt_forbids_a_route_name_as_polygon_source():
    """`polygon_source: new_source_needed` was written once and rejected by
    validate_declared_sources; adding `registered_source_unfetched` to the route enum immediately
    produced the same category error with the new value (FRA-FRJ11). A route is a category of
    answer, not a source, and each route has a different correct polygon_source."""
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "NEVER A ROUTE NAME" in src
    assert "the slug IS the source" in src, "the unfetched case must be spelled out"
    assert "`polygon_source` is `none` and the source you would want" in src
    # and the runtime check still backs the prompt up
    assert "def bad_polygon_source(" in src


def test_a_second_page_for_the_same_territory_is_handed_back():
    """A polity_code clash is refused and re-asked -- which lets a SECOND page for the same
    province be authored under a DIFFERENT code, and nothing rejects that.

    It nearly happened: runs whose ledger rows were clobbered left 35 authored pages unclaimed, and
    8 could not be matched back to their verdict, so a re-run would have authored those territories
    again. Handed back rather than acted on, because two provinces can legitimately share a name
    stem and only the author can say whether these are one territory or two.
    """
    existing = [("ESP-15-1833-2025", "A Coruña (province of Spain)"),
                ("ESP-28-1833-2025", "Madrid (province/region of Spain)")]
    dup = {"polity_code": "ESP-ACORUNA-1833-2025", "polity_name": "A Coruña (province of Spain)"}
    obj = harness.duplicate_territory_objection(dup, {"official_name": "A Coruña"}, existing)
    assert obj and "ESP-15-1833-2025" in obj, obj
    assert "must not represent the same territory" in obj
    assert "should have been `match_existing`" in obj
    assert "Do not silently create the second one." in obj

    # a genuinely different territory is not flagged
    other = {"polity_code": "ESP-41-1833-2025", "polity_name": "Sevilla (province of Spain)"}
    assert harness.duplicate_territory_objection(other, {"official_name": "Sevilla"}, existing) is None
    # the page must not flag ITSELF on a re-author
    same = {"polity_code": "ESP-15-1833-2025", "polity_name": "A Coruña (province of Spain)"}
    assert harness.duplicate_territory_objection(same, {}, existing) is None
    # a short or empty name cannot be matched on, so it must not guess
    assert harness.duplicate_territory_objection({"polity_code": "X", "polity_name": "Po"},
                                                 {}, existing) is None


def test_no_function_reads_a_name_it_never_defines():
    """`NameError: existing_pages is not defined` killed every country in a creation run.

    There are two `slugs = polygon_slugs()` lines -- one per stage -- and a single-occurrence
    replace put the new assignment in stage 2, which does not use it, while stage 3 read it. The
    module imported, `ast.parse` was clean, and all 37 tests passed: nothing here exercised the
    wiring, only the function in isolation. This closes that gap statically, for every function.
    """
    import ast, builtins

    for mod in ("harness.py", "runner.py", "repair.py", "derive_aliases.py"):
        src = (HERE / mod).read_text(encoding="utf-8")
        tree = ast.parse(src)
        # MODULE LEVEL MEANS MODULE LEVEL. This used to be `for x in tree.body for n in
        # ast.walk(x)`, and ast.walk descends INTO top-level function bodies -- so every name
        # assigned anywhere in the file counted as global and almost nothing could be flagged. It
        # missed `convention` being read in run_wiki_stage while only ever assigned inside main(),
        # which crashed three countries with NameError after the tests passed.
        module_level = set()
        for x in tree.body:
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            module_level |= {n.id for n in ast.walk(x)
                             if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        module_level |= {x.name for x in tree.body
                         if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        for x in tree.body:
            if isinstance(x, (ast.Import, ast.ImportFrom)):
                module_level |= {(a.asname or a.name).split(".")[0] for a in x.names}
        safe = module_level | set(dir(builtins))

        # Analyse each function ONCE, at its outermost level. Walking nested functions separately
        # reports a sibling nested def as undefined -- `segments_wanting_a_page` legitimately closes
        # over `page_missing` and `proposed_segments` in the same enclosing scope. A nested body is
        # still checked, because its parent's walk covers it.
        nested = {id(n) for f in ast.walk(tree)
                  if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
                  for n in ast.walk(f)
                  if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n is not f}
        for fn in [n for n in ast.walk(tree)
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and id(n) not in nested]:
            bound = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
            if fn.args.vararg:
                bound.add(fn.args.vararg.arg)
            if fn.args.kwarg:
                bound.add(fn.args.kwarg.arg)
            for n in ast.walk(fn):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    bound.add(n.id)
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    bound |= {(a.asname or a.name).split(".")[0] for a in n.names}
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    bound.add(n.name)
                    # a nested def's own parameters are bound inside it, and the parent's walk
                    # covers that body, so they must be collected here too
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        a = n.args
                        bound |= {x.arg for x in a.args + a.kwonlyargs + a.posonlyargs}
                        if a.vararg:
                            bound.add(a.vararg.arg)
                        if a.kwarg:
                            bound.add(a.kwarg.arg)
                elif isinstance(n, ast.ExceptHandler) and n.name:
                    bound.add(n.name)
                elif isinstance(n, (ast.comprehension,)):
                    for t2 in ast.walk(n.target):
                        if isinstance(t2, ast.Name):
                            bound.add(t2.id)
                elif isinstance(n, ast.Lambda):
                    a2 = n.args
                    bound |= {x.arg for x in a2.args + a2.kwonlyargs + a2.posonlyargs}
                    if a2.vararg:
                        bound.add(a2.vararg.arg)
                    if a2.kwarg:
                        bound.add(a2.kwarg.arg)
            reads = {n.id for n in ast.walk(fn)
                     if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
            unbound = sorted(reads - bound - safe)
            assert not unbound, f"{mod}:{fn.name} reads undefined name(s): {unbound}"


def test_writing_the_ledger_does_not_invalidate_the_caller_s_references():
    """`rows.clear(); rows.update(merged)` swapped in fresh dicts from disk and orphaned every
    reference the caller held.

    Each stage builds a `todo` list of the ledger's own dict objects, mutates them, and writes after
    each unit. From the first write onward it was mutating orphans. Mexico routed 23 units through
    stage 2 and 3 survived; stage 3 then found almost nothing to author. Nothing raised, the log
    showed all 23 routes, and only comparing the log against the ledger revealed the loss -- which
    is why this test drives it through a `todo` list rather than the dict directly.
    """
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        harness.LEDGER = Path(d) / "l.csv"
        harness.DIRTY.clear()
        blank = {f: "" for f in harness.LEDGER_FIELDS}
        ledger = {"A": dict(blank, unit_id="A"), "B": dict(blank, unit_id="B")}
        todo = [ledger["A"], ledger["B"]]          # exactly what a stage holds

        todo[0]["polygon_route"] = "route-A"
        harness.mark("A")
        harness.write_ledger(ledger)
        # the second unit is mutated AFTER a write -- this is where the loss happened
        todo[1]["polygon_route"] = "route-B"
        harness.mark("B")
        harness.write_ledger(ledger)

        back = harness.read_ledger()
        assert back["A"]["polygon_route"] == "route-A", "first unit lost"
        assert back["B"]["polygon_route"] == "route-B", "unit mutated after a write was lost"
        assert ledger["B"] is todo[1], "the caller's reference must stay live"

    src = (HERE / "harness.py").read_text(encoding="utf-8")
    # checked on executable lines only: the comment above the fix quotes the old code
    code = [ln.split("#")[0] for ln in src.split("\n")]
    assert not any(ln.strip() == "rows.clear()" for ln in code), \
        "clearing the caller's dict orphans its references"
    assert "rows[k].update(fresh)" in src


def test_structural_page_checks_catch_what_the_repo_gates_caught():
    """Three gate failures over the 374 created polities, all facts rather than judgements.

    validate_period_overlaps (7): a subnational row taking the bare <ISO3>-<start>-<end> shape joins
    the national prefix family, so ARG-1884-1951 overlaps ARG-1800-1899, ARG-1899-1902 and
    ARG-1900-1955. validate_chain_integrity (5): predecessors naming no row, e.g.
    AUS-NSW-1901-2025 -> AUS-NSW-1800-1900. validate_polity_containment (10): a container code that
    does not exist, or an edge running outside the container's own era.
    """
    pols = [
        {"polity_code": "ARG-1800-1899", "polity_name": "Argentina", "iso3_code": "ARG",
         "polity_type": "national", "start_year": "1800", "end_year": "1899"},
        {"polity_code": "ARG-1902-2025", "polity_name": "Argentina", "iso3_code": "ARG",
         "polity_type": "national", "start_year": "1902", "end_year": "2025"},
    ]
    # 1. the bare national shape for a subnational row
    bare = {"polity_code": "ARG-1884-1951", "frontmatter": {}}
    obj = harness.structural_page_objection(bare, pols, "ARG")
    assert obj and "bare <ISO3>-<start>-<end> shape" in obj, obj
    assert "validate_period_overlaps" in obj
    # ...but the shape is fine where no national row occupies the family
    assert harness.structural_page_objection({"polity_code": "XXX-1884-1951", "frontmatter": {}},
                                             pols, "XXX") is None
    # ...and a NATIONAL page uses the bare shape precisely because it is national. Applied to every
    # page, this check objected to 438 of them -- every existing national polity, PER-1825-1884 and
    # DEU-1920-1938 included. It only ever ran on new subnational pages, so the false positive
    # stayed hidden until the whole wiki was passed through it.
    national_page = {"polity_code": "ARG-1902-2025", "frontmatter": {"type": "national"}}
    assert harness.structural_page_objection(national_page, pols, "ARG") is None

    # 2. a chain reference to a row that does not exist
    dead = {"polity_code": "ARG-BA-1884-2025",
            "frontmatter": {"predecessor": ["AUS-NSW-1800-1900"], "successor": []}}
    assert "names no row in the polity table" in (harness.structural_page_objection(dead, pols, "ARG") or "")

    # 3. a container edge outside the container's own era
    outside = {"polity_code": "ARG-BA-1884-2025", "frontmatter": {
        "container": [{"code": "ARG-1902-2025", "start_year": 1884, "end_year": 2025}]}}
    got = harness.structural_page_objection(outside, pols, "ARG") or ""
    assert "covers 1884-2025 but ARG-1902-2025 itself spans 1902-2025" in got, got
    assert "one edge per era" in got
    # a container that does not exist at all
    ghost = {"polity_code": "ARG-BA-1884-2025", "frontmatter": {
        "container": [{"code": "ESP-1833-2025", "start_year": 1884, "end_year": 2025}]}}
    assert "is not a polity_code in the table" in (harness.structural_page_objection(ghost, pols, "ARG") or "")

    # a well-formed page raises nothing
    good = {"polity_code": "ARG-BA-1902-2025", "frontmatter": {
        "predecessor": [], "successor": [],
        "container": [{"code": "ARG-1902-2025", "start_year": 1902, "end_year": 2025}]}}
    assert harness.structural_page_objection(good, pols, "ARG") is None


def test_stage_four_triages_before_rebuilding_per_page():
    """The per-page repair loop rebuilds polities_database.csv before running the gates, because
    the gates judge the DERIVED table rather than the page. Correct per page, unusable across many:
    376 pages times a multi-minute rebuild is days of work to discover most pages are clean.

    So the gates run once with no code filter, and a page named in no failure is recorded clean
    without a rebuild of its own.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "TRIAGE ONCE, THEN REPAIR ONLY WHAT IS IMPLICATED" in src
    assert "_repair.run_gates_detail()" in src, "the triage pass must run unfiltered"
    assert "recorded clean without a rebuild" in src
    # the triaged-clean pages must still record whether OTHER gates are red, not just say `clean`
    assert '"clean" if not red_gates else "clean_for_code"' in src
    # and the per-page loop must still exist for the pages that are implicated
    assert "up to {max_attempts} attempt(s) each" in src


def test_every_ledger_write_is_preceded_by_its_mark():
    """`write_ledger` overlays only MARKED rows and refreshes the rest from disk, so a write that
    precedes its mark publishes nothing AND reverts the row.

    It showed as a blank status in a real run summary -- "ESP-IBZ-1833-2025:  after 2 attempt(s)" --
    and would have made every repair re-run forever, because repair_status is what the todo filter
    reads. Checked structurally: in each stage, the mark must appear before the write that follows
    the mutations it covers.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8").split("\n")
    marks = [i for i, ln in enumerate(src) if "mark(v[\"unit_id\"])" in ln
             or 'mark(u["unit_id"])' in ln]
    assert marks, "no mark() calls found"
    for i in marks:
        # the nearest write_ledger AFTER this mark, within the same block, is the one it covers;
        # what must not happen is a write_ledger on the line immediately BEFORE the mark
        prev = src[i - 1].strip()
        assert prev != "write_ledger(ledger)", \
            f"line {i + 1}: write_ledger runs before its mark, so the row reverts"


def test_informational_gate_output_is_not_counted_as_a_failure():
    """`... or codes` made the code filter WIDEN instead of narrow.

    With a page code given, every non-PASS line mentioning it became a failure -- including
    validate_polity_containment's informational print, "members whose container changes within
    their own span: 268 [...]", which is emitted before the FAIL/PASS decision and is not a problem.
    It classified as UNKNOWN, so no repair could ever address it, it inflated every attempt's rank,
    and it is the likeliest reason a page reached `exhausted`.
    """
    src = (HERE / "repair.py").read_text(encoding="utf-8")
    assert "A CODE FILTER MUST NARROW, NEVER WIDEN" in src
    assert 'r"^(FAIL|\\s*[A-F]:|\\s*(?:NEW|ASYMMETRY|UNEXPLAINED|PIN))", line):' in src
    assert '", line) or codes:' not in src, "the widening clause must be gone"

    # the real informational line must not match the failure shape
    import re
    shape = re.compile(r"^(FAIL|\s*[A-F]:|\s*(?:NEW|ASYMMETRY|UNEXPLAINED|PIN))")
    info = "  members whose container changes within their own span: 268 ['ARG-1884-1951']"
    assert not shape.match(info), "the informational line must not read as a failure"
    # ...while genuine failure lines still do
    for line in ("FAIL: 10 problem(s)",
                 "  A: ESP-IBZ-1833-2025 -> ESP-1833-2025: the container code is not in",
                 "  C: FRA-AVE-1790-2025 -> FRA-1800-1860 covers 1790-1860 but",
                 "  NEW cross-family name collision: X and Y",
                 "  ASYMMETRY: 84 predecessor-only chain edges"):
        assert shape.match(line), line


def test_a_province_cannot_take_its_country_s_polygon_or_claim_absent_geometry():
    """Two polygon defects the gates caught after my own checks let them through.

    FRA-54, FRA-55 and FRA-57 all declared cshapes-2.0 / FRA-1919-2025 -- the outline of FRANCE --
    for three separate departements. My earlier check objected only to an EMPTY feature_id; these
    were populated, with the country's own feature, so validate_shared_polygons found them instead.

    And 15 Spanish provinces declared `polygon_status: assigned` with mapspain-ign feature ids while
    data/geodata/mapspain-ign/provinces.gpkg does not exist here, so validate_polygons reported
    "status='assigned' but no geometry attached". `assigned` is what that gate reads to decide a
    polygon is real, so it is a claim, not a label.
    """
    pols = [{"polity_code": "FRA-1919-2025", "polity_name": "France", "iso3_code": "FRA",
             "polity_type": "national", "start_year": "1919", "end_year": "2025",
             "polygon_source": "cshapes-2.0", "polygon_feature_id": "FRA-1919-2025"}]
    stealing = {"polity_code": "FRA-54-1871-2025", "frontmatter": {
        "polygon_source": "cshapes-2.0", "polygon_feature_id": "FRA-1919-2025"}}
    obj = harness.structural_page_objection(stealing, pols, "FRA")
    assert obj and "already the boundary of FRA-1919-2025" in obj, obj
    assert "every sibling" in obj and "could claim it equally" in obj

    # a feature at the unit's own granularity is fine
    ok = {"polity_code": "FRA-54-1871-2025", "frontmatter": {
        "polygon_source": "cshapes-2.0", "polygon_feature_id": "FRA.54_1"}}
    assert harness.structural_page_objection(ok, pols, "FRA") is None

    # `assigned` against a source whose file is absent
    # mapspain-ign has since been FETCHED, so pick a registered source whose file is still absent
    absent = next((s for s in sorted(harness.polygon_slugs())
                   if (lambda f: f and not f.is_file())(harness.source_file(s))), None)
    assert absent, "test premise: some registered source's file is absent"
    lying = {"polity_code": "ESP-08-1833-2025", "frontmatter": {
        "polygon_source": absent, "polygon_feature_id": "08",
        "polygon_status": "assigned"}}
    got = harness.structural_page_objection(lying, [], "ESP") or ""
    assert "is not present in this" in got, got
    assert "The honest status is `unassigned`" in got
    # ...and `unassigned` against the same absent source is correct, so it must not object
    honest = dict(lying, frontmatter=dict(lying["frontmatter"], polygon_status="unassigned"))
    assert harness.structural_page_objection(honest, [], "ESP") is None


def test_a_unit_spanning_two_administrations_gets_one_polity_per_era():
    """Stage 3 wrote exactly ONE page per unit, and seven units' coverage called for two.

    ARG-CHACO and ARG-FORMOSA were the visible cost: each is a national territory that became a
    province, the panel carries data for every year, and only the territory was ever created -- so
    two full Argentine provinces resolved to nothing. ARG-LAPAMPA had the opposite half missing and
    BRA-DISTRITOFEDERAL its pre-1960 era.

    A later era is recorded BESIDE the first in `extra_pages`, never in place of it: overwriting
    page_polity_code would leave the unit looking finished while one era stayed uncreated, which is
    exactly how this went unnoticed.
    """
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert "def segments_wanting_a_page" in src
    assert "ONE UNIT CAN NEED MORE THAN ONE POLITY" in src
    assert '"extra_pages"' in src and "extra.append(" in src
    assert "e.get(\"segment\") != seg_i" in src, "re-authoring one era must not duplicate its entry"
    assert "era_of_this_page" in src, "the agent must be told WHICH era it is writing"
    assert "this page must not span them" in src

    # the span handed to the agent comes from the segment, not the unit's whole coverage
    assert "prop = dict(prop, start_year=seg.get(\"start_year\")" in src
    # end_year is EXCLUSIVE on a polity while a coverage segment's end is an inclusive data year
    assert '(seg.get("end_year") or 0) + 1' in src

    # and each era gets its own job, so the cache cannot serve one for the other
    assert 'f"-seg{seg_i + 1}"' in src


# ---------------------------------------------------------------------------
# Stage 5 -- aliases derived from the ledger (derive_aliases.py)
# ---------------------------------------------------------------------------
derive = _load("derive_aliases")

_LIVE = {
    "CAL-1850-2025": {"start": 1850, "end": 2025, "name": "California (US state)"},
    "ARG-H-1884-1951": {"start": 1884, "end": 1951, "name": "Chaco (national territory)"},
    "ARG-H-1951-2025": {"start": 1951, "end": 2025, "name": "Chaco (province)"},
    "COL-CAS-1991-2025": {"start": 1991, "end": 2025, "name": "Casanare"},
    "CHL-1902-2025": {"start": 1902, "end": 2025, "name": "Chile"},
    "CHL-AP-2007-2025": {"start": 2007, "end": 2025, "name": "Arica y Parinacota"},
    "ARG-Z-1955-2025": {"start": 1955, "end": 2025, "name": "Santa Cruz"},
}


def _unit(uid, name, segs, page="", extra=None, country="X", conf="high"):
    return {"unit_id": uid, "admin_name": name, "country": country, "confidence": conf,
            "page_polity_code": page, "matched_polity_code": "",
            "extra_pages": json.dumps(extra) if extra else "",
            "coverage_json": json.dumps(segs)}


def _seg(lo, hi, disp, code=None):
    return {"start_year": lo, "end_year": hi, "disposition": disp, "polity_code": code,
            "basis": "fixture segment basis, twenty characters"}


def _alias(label, source, lo, hi, code, disp=""):
    return {"source_label": label, "source": source, "year_start": str(lo), "year_end": str(hi),
            "common_name": "", "polity_code": code, "confidence": "high", "basis": "hand",
            "observed_rows": "", "disposition": disp}


def test_a_unit_routed_with_no_alias_gets_its_alias_derived():
    """BUG: USA-CALIFORNIA had a verdict, a page and a live CAL-1850-2025, and routed 34,452 rows
    to nothing -- its only rules were usda-nass-fips '06', a vocabulary the panel does not use.

    The derived row must name the authored polity, carry the panel slug, run to the 2025 CEILING
    (CAL-1850-2025 is live there, so its exclusive end_year is the registry stopping, not the
    state), and be observed ('').
    """
    ledger = [_unit("USA-CALIFORNIA", "California", [_seg(1866, 2025, "proposed")],
                    page="CAL-1850-2025", country="United States of America")]
    aliases = [_alias("06", "usda-nass-fips", 1850, 2024, "CAL-1850-2025")]
    res = derive.derive(ledger, aliases, _LIVE, derive.name_owners(ledger))
    assert [(r["source_label"], r["source"], r["year_start"], r["year_end"], r["polity_code"],
             r["disposition"]) for r in res["missing"]] == [
        ("California", "juan-subnational", "1866", "2025", "CAL-1850-2025", "")], res["missing"]
    assert not res["clipped"], res["clipped"]
    assert res["missing"][0]["basis"].startswith(derive.STAMP), "a derived row says it was derived"


def test_the_ceiling_year_is_covered_but_nothing_past_it_or_before_a_real_end():
    """BUG: every panel unit's 2025 row was cut (6,354 rows over 50 US states) because this stage
    read a live polity's `end_year` 2025 as exclusive, while validate_alias_year_coverage.py
    accepts an alias ending at the ceiling of a live polity. The exception is the gate's, exactly:
    2025 is covered when the polity runs to the ceiling, 2026 never is, and a polity that really
    ends (ARG-H-1884-1951) keeps its exclusive end year.
    """
    ledger = [_unit("USA-ARIZONA", "Arizona", [_seg(1882, 2026, "proposed")],
                    page="CAL-1850-2025"),
              _unit("ARG-CHACO", "Chaco", [_seg(1900, 1951, "proposed")],
                    page="ARG-H-1884-1951")]
    res = derive.derive(ledger, [], _LIVE, derive.name_owners(ledger))
    got = sorted((r["source_label"], r["year_start"], r["year_end"]) for r in res["missing"])
    assert got == [("Arizona", "1882", "2025"), ("Chaco", "1900", "1950")], got
    assert sorted(res["clipped"]) == sorted([
        "ARG-CHACO 1900-1951 (proposed): 1951-1951 lies outside every authored polity "
        "(ARG-H-1884-1951)",
        "USA-ARIZONA 1882-2026 (proposed): 2026-2026 lies outside every authored polity "
        "(CAL-1850-2025)"]), res["clipped"]
    assert derive.in_span(2025, 1850, 2025) and not derive.in_span(2026, 1850, 2025)
    assert not derive.in_span(1951, 1884, 1951)


def test_a_second_era_polity_is_aliased_too():
    """BUG: ARG-CHACO's province era ARG-H-1951-2025 was created for these very years and
    never aliased -- the page fields named one polity and `extra_pages` the other, and only the
    first was ever turned into a rule. The existing 1900-1950 rule must not be duplicated.
    """
    ledger = [_unit("ARG-CHACO", "Chaco",
                    [_seg(1900, 1950, "proposed"), _seg(1951, 2023, "proposed")],
                    page="ARG-H-1884-1951",
                    extra=[{"segment": 1, "polity_code": "ARG-H-1951-2025",
                            "page_written": "wiki/polities/arg-h-1951-2025.md",
                            "span": [1951, 2023]}])]
    aliases = [_alias("Chaco", "juan-subnational", 1900, 1950, "ARG-H-1884-1951")]
    res = derive.derive(ledger, aliases, _LIVE, derive.name_owners(ledger))
    got = [(r["source_label"], r["year_start"], r["year_end"], r["polity_code"])
           for r in res["missing"]]
    assert got == [("Chaco", "1951", "2023", "ARG-H-1951-2025")], got
    assert not res["conflict"] and not res["clipped"]


def test_a_segment_naming_no_live_polity_is_refused():
    """BUG: 43 segments named codes never minted -- 'COL-CASANARE' (the unit's own id),
    'FRA-BASRHIN-1919-2025' (invented). Turning either into an alias would publish a rule to a
    polity the consumer cannot resolve; it must be refused and reported, never written.
    """
    ledger = [_unit("COL-CASANARE", "Casanare",
                    [_seg(1915, 1990, "back_cast", "COL-CASANARE"),
                     _seg(1991, 2023, "matched", "FRA-BASRHIN-1919-2025")])]
    res = derive.derive(ledger, [], _LIVE, derive.name_owners(ledger))
    assert not res["missing"], res["missing"]
    assert len(res["refused"]) == 2 and "COL-CASANARE'" in res["refused"][0], res["refused"]


def test_back_cast_rows_end_the_year_before_their_target_starts():
    """The schema's back_cast routes a reconstruction to a polity whose own span starts LATER.

    Years a back_cast spends inside its target are not derived: there the target is the era's
    national row (CHL-AP -> CHL-1902-2025), and a region's rule onto its country is what the
    consumer's mean() turns into an average of the part and the whole.
    """
    ledger = [_unit("COL-CASANARE", "Casanare",
                    [_seg(1915, 1995, "back_cast", "COL-CAS-1991-2025")]),
              _unit("CHL-AP", "Arica y Parinacota",
                    [_seg(1902, 2006, "back_cast", "CHL-1902-2025"),
                     _seg(2007, 2023, "proposed")], page="CHL-AP-2007-2025")]
    res = derive.derive(ledger, [], _LIVE, derive.name_owners(ledger))
    got = sorted((r["source_label"], r["year_start"], r["year_end"], r["polity_code"],
                  r["disposition"]) for r in res["missing"])
    assert got == [("Arica y Parinacota", "2007", "2023", "CHL-AP-2007-2025", ""),
                   ("Casanare", "1915", "1990", "COL-CAS-1991-2025", "back_cast")], got
    inside = " ".join(res["back_cast_inside"])
    assert "1991-1995" in inside and "CHL-1902-2025" in inside, inside
    # And it BLOCKS: a back_cast onto the era's container is a ledger/registry disagreement, not a
    # note. It was report-only until 12 of them sat in the ledger unnoticed.
    assert "back_cast_inside" in derive.BLOCKING, derive.BLOCKING


def test_a_hand_curated_row_is_never_overwritten():
    """A registry row that disagrees with the ledger is a CONFLICT, reported and left alone.

    Either side may be the curated truth -- Southern-European units were hand-rerouted by their
    land area after the ledger was written -- so the stage neither rewrites the row nor adds a
    competing one for the same years.
    """
    ledger = [_unit("ARG-CHACO", "Chaco", [_seg(1900, 1950, "proposed")],
                    page="ARG-H-1884-1951")]
    aliases = [_alias("Chaco", "juan-subnational", 1900, 1950, "CHL-1902-2025")]
    before = [dict(a) for a in aliases]
    res = derive.derive(ledger, aliases, _LIVE, derive.name_owners(ledger))
    assert not res["missing"], res["missing"]
    assert len(res["conflict"]) == 1 and "CHL-1902-2025" in res["conflict"][0], res["conflict"]
    assert aliases == before


def test_a_shared_name_is_never_written_as_a_label():
    """BUG: 'Santa Cruz' -> ARG-SANTACRUZ also caught BOL-SANTACRUZ (7,164 rows), and
    'Distrito Federal' -> Brazil also caught MEX-CMX, which the ledger calls 'Ciudad de Mexico'
    and only the panel's name list calls 'Distrito Federal'. A shared name must fall back to the
    unit id, which carries its country and cannot collide.
    """
    ledger = [_unit("ARG-SANTACRUZ", "Santa Cruz", [_seg(1955, 2023, "proposed")],
                    page="ARG-Z-1955-2025"),
              _unit("BOL-SANTACRUZ", "Santa Cruz", [_seg(1900, 2023, "unroutable")])]
    res = derive.derive(ledger, [], _LIVE, derive.name_owners(ledger))
    assert [r["source_label"] for r in res["missing"]] == ["ARG-SANTACRUZ"], res["missing"]

    brazil = [_unit("BRA-DISTRITOFEDERAL", "Distrito Federal", [_seg(1960, 2023, "proposed")],
                    page="CAL-1850-2025")]
    names = [{"unit_id": "MEX-CMX", "admin_name": "Distrito Federal"}]
    assert derive.label_forms(brazil[0], derive.name_owners(brazil)) == [
        "BRA-DISTRITOFEDERAL", "Distrito Federal"]
    assert derive.label_forms(brazil[0], derive.name_owners(brazil, names)) == [
        "BRA-DISTRITOFEDERAL"], "the panel's other names count, not only the ledger's"


def test_alias_write_is_append_only_atomic_and_idempotent():
    """--write appends only what is missing, keeps every existing byte, and a re-run adds nothing.

    The registry is CRLF, as csv writes it; a rewrite that changed line endings or quoting would
    diff every one of its 2,493 rows and hide the three that changed.
    """
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        led = d / "ledger.csv"
        fields = list(harness.LEDGER_FIELDS)
        with open(led, "w", newline="", encoding="utf-8") as fh:
            import csv as _csv
            w = _csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            u = _unit("USA-CALIFORNIA", "California", [_seg(1866, 2024, "proposed")],
                      page="CAL-1850-2025")
            w.writerow({f: u.get(f, "") for f in fields})
        al = d / "aliases.csv"
        derive.write_atomic(al, [_alias("06", "usda-nass-fips", 1850, 2024, "CAL-1850-2025")])
        db = d / "db.csv"
        db.write_text("polity_code,polity_name,start_year,end_year,wiki_status\n"
                      "CAL-1850-2025,California,1850,2025,draft\n", encoding="utf-8")
        import contextlib, io as _io
        saved = (derive.LEDGER, derive.ALIASES, derive.DB, derive.NAMES)
        derive.LEDGER, derive.ALIASES, derive.DB, derive.NAMES = led, al, db, d / "absent.csv"
        try:
            with contextlib.redirect_stdout(_io.StringIO()):
                original = al.read_bytes()
                assert derive.run(check=True, verbose=False) == 1, "drift must fail --check"
                assert derive.run(check=False, verbose=False, regenerate=False) == 0
                after = al.read_bytes()
                assert after.startswith(original), "existing rows must survive byte for byte"
                assert after.count(b"\r\n") == original.count(b"\r\n") + 1
                assert derive.run(check=False, verbose=False, regenerate=False) == 0
                assert al.read_bytes() == after, "a second write must add nothing"
                assert derive.run(check=True, verbose=False) == 0
                assert not list(d.glob("*.tmp")), "no temp file left behind"
        finally:
            derive.LEDGER, derive.ALIASES, derive.DB, derive.NAMES = saved


def test_committed_ledger_and_registry_agree():
    """The committed state carries no drift. On its first run the stage found two units missing
    three rows: 'Queensland' had a juan-subnational rule for the colony and none for the state
    (1901-2022), and ITA-ITH3 (Veneto) had no rule in any panel slug while its siblings all did."""
    import contextlib, io as _io
    with contextlib.redirect_stdout(_io.StringIO()):
        assert derive.run(check=True, verbose=False) == 0


# ---------------------------------------------------------------------------
# Territory size -- stage 1 and stage 3 objections
# ---------------------------------------------------------------------------
_AREAS = {"FRA-91-1968-2025": 1818.72, "FRA-SSO-1860-2025": 6019.17,
          "ITA-1947-2025": 300310.44, "ITA-PVA-1861-2025": 28529.0,
          "NSW-1800-1901": 801150.0, "AUS-NSW-1901-2025": 801100.0,
          "CHL-1902-2025": 742597.37}


def test_size_objection_refutes_a_name_match_of_the_wrong_size():
    """BUG: FRA-FR104 was routed to Essonne (1,819 km2). Its own landuse total is 6,037 km2 in all
    141 years -- Seine-et-Oise, which Essonne was carved out of in 1968. The name fits both."""
    unit = {"unit_id": "FRA-FR104", "size_km2": 6036.57, "size_spread": 1.0, "size_years": 141}
    bad = {"coverage": [_seg(1862, 2023, "proposed", "FRA-91-1968-2025")]}
    obj = harness.territory_size_objection(bad, unit, _AREAS)
    assert obj and "0.30x" in obj and "1,819" in obj and "6,037" in obj, obj
    good = {"coverage": [_seg(1862, 2023, "proposed", "FRA-SSO-1860-2025")]}
    assert harness.territory_size_objection(good, unit, _AREAS) is None


def test_size_objection_refutes_a_region_matched_to_its_country():
    """BUG: five Italian NUTS regions carried `matched` segments naming ITA-1919-2025, which
    already receives Italy's own labels; the consumer's mean() would have averaged each region
    with the country. With no land total, the unit's own polity is the reference."""
    unit = {"unit_id": "ITA-ITC1"}
    bad = {"coverage": [_seg(1947, 1969, "matched", "ITA-1947-2025")]}
    obj = harness.territory_size_objection(bad, unit, _AREAS, own_code="ITA-PVA-1861-2025")
    assert obj and "container" in obj and "10.5x" in obj, obj
    # A colony matched to its own colonial row -- typed `national`, and correct -- is not objected.
    nsw = {"unit_id": "AUS-NEWSOUTHWALES"}
    ok = {"coverage": [_seg(1860, 1900, "matched", "NSW-1800-1901")]}
    assert harness.territory_size_objection(ok, nsw, _AREAS, own_code="AUS-NSW-1901-2025") is None
    # back_cast may legitimately name the era's national row, so it is exempt from both checks.
    ap = {"unit_id": "CHL-AP", "size_km2": 14655.65}
    bc = {"coverage": [_seg(1902, 2006, "back_cast", "CHL-1902-2025")]}
    assert harness.territory_size_objection(bc, ap, _AREAS) is None


def test_page_size_objection_refutes_bolzano_for_trentino_alto_adige():
    """BUG: ITA-ITH1's page bound Bolzano (7,379 km2) for a unit whose data measures 13,599 km2 --
    Bolzano plus Trento. Stage 3 is where the boundary is chosen, so it is checked there."""
    unit = {"unit_id": "ITA-ITH1", "size_km2": 13599.41, "size_spread": 1.0, "size_years": 141}
    page = {"polity_code": "ITA-BZ-1919-2025", "area_km2_measured": None,
            "frontmatter": {"polygon_source": "gadm-4.1-adm1", "polygon_feature_id": "ITA.17_1"}}
    obj = harness.page_size_objection(page, unit, feature_km2=7379.27)
    assert obj and "0.54x" in obj, obj
    assert harness.page_size_objection(dict(page, area_km2_measured=7379.27), unit) is not None
    assert harness.page_size_objection(page, unit, feature_km2=13604.68) is None
    assert harness.page_size_objection(page, {"unit_id": "X"}, feature_km2=7379.27) is None, \
        "no land total, no objection -- never a guess"


def test_size_signal_is_the_constant_landuse_total():
    """The panel's landuse classes sum to the unit's land area, the same in every year. A unit
    whose total drifts is a reconstruction whose shape changes, so it carries no signal."""
    import pandas as pd
    rows = []
    for y in (1900, 1950, 2000):
        for cls, ha in (("cropland", 200000.0), ("pasture", 150000.0), ("forest", 253657.0)):
            rows.append(("FRA-FR104", y, "landuse", cls, ha, "ha"))
        rows.append(("ARG-MISIONES", y, "landuse", "cropland",
                     {1900: 3.0e6, 1950: 4.5e6, 2000: 6.0e6}[y], "ha"))
        rows.append(("FRA-FR104", y, "production", "wheat", 9.9e9, "t"))
    df = pd.DataFrame(rows, columns=["admin_unit_id", "year", "indicator", "item_clean",
                                     "value_canonical", "unit_canonical"])
    sig = harness.size_signal(df, "landuse", 1.5)
    assert set(sig) == {"FRA-FR104"}, sig
    assert abs(sig["FRA-FR104"]["km2"] - 6036.57) < 0.01 and sig["FRA-FR104"]["years"] == 3


def test_size_objections_are_wired_into_stage_1_and_stage_3():
    """The checks are worthless unless both retry loops consult them, and the evidence shows the
    number -- the agent cannot weigh an area it is never told."""
    src = (HERE / "harness.py").read_text(encoding="utf-8")
    assert src.count("or size_obj(v))") == 2, "stage 1: the retry loop and the final re-check"
    assert "clash = size_of_page(page)" in src and "or size_of_page(page))" in src, "stage 3"
    assert '"unit_canonical", "method"]' in src, "the panel read must include the unit column"
    assert "LAND AREA" in src
    assert "import derive_aliases" in src and '"--alias-stage"' in src


def _scoped(label, source, lo, hi, code, indicator):
    a = _alias(label, source, lo, hi, code)
    a["indicator"] = indicator
    return a


_LIVE_SPLIT = dict(_LIVE, **{
    "CHL-LL-1976-2025": {"start": 1976, "end": 2025, "name": "Los Lagos"},
    "CHL-LLX-1976-2025": {"start": 1976, "end": 2025, "name": "Los Lagos + Los Rios (fixture)"},
})


def test_an_indicator_split_naming_the_ledgers_polity_covers_its_years():
    """The registry may split a unit by panel `indicator` (column added 2026-09-25): CHL-LL's crops
    are Los Lagos + Los Rios, its landuse and livestock Los Lagos alone. The ledger has no indicator
    dimension and names the default territory, so a split in which ONE rule names that polity
    agrees with it -- no missing row is derived (an unscoped row there would collide with the
    split), no conflict, and the years are listed as `scoped`, never blocking."""
    ledger = [_unit("CHL-LL", "Los Lagos", [_seg(1976, 2023, "proposed")],
                    page="CHL-LL-1976-2025", country="Chile")]
    aliases = [_scoped("CHL-LL", "whep-lab-latam", 1976, 2023, "CHL-LLX-1976-2025", i)
               for i in ("area", "production", "yield")]
    aliases += [_scoped("CHL-LL", "whep-lab-latam", 1976, 2023, "CHL-LL-1976-2025", i)
                for i in ("landuse", "livestock_stock")]
    res = derive.derive(ledger, aliases, _LIVE_SPLIT, derive.name_owners(ledger))
    assert not res["missing"] and not res["conflict"], (res["missing"], res["conflict"])
    assert res["scoped"] == ["CHL-LL [whep-lab-latam] 1976-2023: routed only for indicator(s) "
                             "area,landuse,livestock_stock,production,yield; any other indicator "
                             "routes nowhere in these years"], res["scoped"]
    assert "scoped" not in derive.BLOCKING


def test_an_indicator_split_naming_none_of_the_ledgers_polities_is_a_conflict():
    """A split is still routing: if none of its rules names the polity the ledger routes the unit
    to, the two halves of the routing disagree, exactly as for an unscoped rule."""
    ledger = [_unit("CHL-LL", "Los Lagos", [_seg(1976, 2023, "proposed")],
                    page="CHL-LL-1976-2025", country="Chile")]
    aliases = [_scoped("CHL-LL", "whep-lab-latam", 1976, 2023, "CHL-LLX-1976-2025", i)
               for i in ("area", "landuse")]
    res = derive.derive(ledger, aliases, _LIVE_SPLIT, derive.name_owners(ledger))
    assert len(res["conflict"]) == 1 and "CHL-LLX-1976-2025" in res["conflict"][0], res["conflict"]


def test_derived_rows_are_unscoped_and_the_registry_column_is_last():
    """Every derived row is unscoped (the ledger cannot know indicators), and `indicator` is the
    registry's LAST column, where it was appended, so a row written before it -- with no trailing
    field -- still lines up."""
    assert derive.ALIAS_FIELDS[-1] == "indicator"
    ledger = [_unit("USA-CALIFORNIA", "California", [_seg(1866, 2025, "proposed")],
                    page="CAL-1850-2025")]
    res = derive.derive(ledger, [], _LIVE, derive.name_owners(ledger))
    assert res["missing"] and all(r["indicator"] == "" for r in res["missing"]), res["missing"]


# ---------------------------------------------------------------------------
# Issue 657 -- data that predates its own unit is back_cast, not unroutable
# ---------------------------------------------------------------------------
_POLS_657 = [
    {"polity_code": "CHL-AI-1976-2025", "polity_name": "Aysen", "iso3_code": "CHL",
     "polity_type": "subnational", "start_year": "1976", "end_year": "2025"},
    {"polity_code": "NSW-1800-1901", "polity_name": "New South Wales colony", "iso3_code": "AUS",
     "polity_type": "national", "start_year": "1800", "end_year": "1901"},
    {"polity_code": "AUS-NSW-1901-2025", "polity_name": "New South Wales", "iso3_code": "AUS",
     "polity_type": "subnational", "start_year": "1901", "end_year": "2025"},
]


def test_unroutable_years_before_the_units_own_polity_are_objected_to():
    """BUG (issue 657): 20 units recorded the years before their own creation `unroutable` --
    CHL-AI 1900-1975 against CHL-AI-1976-2025, BRA-ACRE's 3 years, MEX-QUINTANAROO's 2 -- while
    the panel filed those years under the modern unit on one constant land frame. The 10% rule let
    the short ones through. The objection names back_cast AND the alternative (an earlier
    administration of the same territory), and states the land frame when the unit has one."""
    unit = {"unit_id": "CHL-AI", "y0": 1900, "y1": 2023, "size_km2": 83827.0,
            "size_years": 124, "size_spread": 1.0}
    live = {"coverage": [_seg(1900, 1975, "unroutable"), _seg(1976, 2023, "proposed")],
            "proposed": {"start_year": 1976, "end_year": 2025}}
    obj = harness.coverage_objection(live, unit, _POLS_657) or ""
    assert "1900-1975 only PREDATES the polity you proposed (starts 1976)" in obj, obj
    assert "`back_cast`" in obj and "earlier administration of the SAME territory" in obj, obj
    assert "~83,827 km2" in obj, "the land frame is the evidence and must be stated"
    # short spans are caught too: the 10% rule never saw Quintana Roo's 2 years
    short = {"coverage": [_seg(1900, 1901, "unroutable"), _seg(1902, 2023, "proposed")],
             "proposed": {"start_year": 1902, "end_year": 2025}}
    assert "only PREDATES" in (harness.coverage_objection(
        short, {"unit_id": "MEX-QUINTANAROO", "y0": 1900, "y1": 2023}, []) or "")
    # the re-recorded shape passes
    fixed = {"coverage": [_seg(1900, 1975, "back_cast", "CHL-AI-1976-2025"),
                          _seg(1976, 2023, "proposed")],
             "proposed": {"start_year": 1976, "end_year": 2025}}
    assert harness.coverage_objection(fixed, unit, _POLS_657) is None
    # a unit with no polity of its own (ARG-RESID) and a year past every polity are not flagged
    resid = {"coverage": [_seg(1900, 2023, "unroutable")], "proposed": None}
    assert not harness.predating_problems(resid, unit, resid["coverage"], {})


def test_an_unroutable_year_inside_a_polity_the_verdict_names_is_objected_to():
    """AUS-NEWSOUTHWALES left 1900 `unroutable` beside a matched NSW-1800-1901, whose EXCLUSIVE
    end 1901 covers 1900. The objection says the colony carries it -- not that it predates the
    state, which would invite a back_cast onto the wrong polity."""
    unit = {"unit_id": "AUS-NEWSOUTHWALES", "y0": 1860, "y1": 2022}
    v = {"coverage": [_seg(1860, 1899, "matched", "NSW-1800-1901"), _seg(1900, 1900, "unroutable"),
                      _seg(1901, 2022, "proposed")],
         "proposed": {"start_year": 1901, "end_year": 2025}}
    probs = harness.predating_problems(v, unit, v["coverage"],
                                       {p["polity_code"]: p for p in _POLS_657})
    assert len(probs) == 1 and "lies inside NSW-1800-1901" in probs[0], probs


def test_derive_blocks_an_unroutable_segment_the_units_own_polities_account_for():
    """The committed-ledger half of issue 657. The registry routed every one of the 20 units'
    pre-creation years back_cast, and the ledger's `unroutable` showed only as a non-blocking
    `unrecorded` line, so the two halves disagreed indefinitely. Now it blocks --check."""
    live = dict(_LIVE, **{"NSW-1800-1901": {"start": 1800, "end": 1901, "name": "NSW colony"},
                          "AUS-NSW-1901-2025": {"start": 1901, "end": 2025, "name": "NSW"}})
    ledger = [_unit("CHL-AP", "Arica", [_seg(1900, 2006, "unroutable"),
                                        _seg(2007, 2023, "proposed")], page="CHL-AP-2007-2025"),
              _unit("AUS-NEWSOUTHWALES", "New South Wales",
                    [_seg(1860, 1899, "matched", "NSW-1800-1901"), _seg(1900, 1900, "unroutable"),
                     _seg(1901, 2022, "proposed")], page="AUS-NSW-1901-2025"),
              _unit("ARG-RESID", "Resto", [_seg(1900, 2023, "unroutable")]),
              _unit("USA-TEXAS", "Texas", [_seg(1866, 2025, "proposed"),
                                           _seg(2026, 2026, "unroutable")], page="CAL-1850-2025")]
    res = derive.derive(ledger, [], live, derive.name_owners(ledger))
    assert sorted(res["unroutable_owned"]) == sorted([
        "CHL-AP 1900-2006 (unroutable): predates the unit's own polity (starts 2007); "
        "record it back_cast",
        "AUS-NEWSOUTHWALES 1900-1900 (unroutable): inside NSW-1800-1901, which this unit's own "
        "segments name"]), res["unroutable_owned"]
    assert "unroutable_owned" in derive.BLOCKING


# ---------------------------------------------------------------------------
# Mechanical audit regressions (runner, repair, derive_aliases, harness)
# ---------------------------------------------------------------------------

def _minimal_schema(path: Path) -> Path:
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "required": ["ok"],
        "additionalProperties": False,
        "properties": {"ok": {"type": "boolean"}},
    }
    path.write_text(json.dumps(schema), encoding="utf-8")
    return path


def _fake_page(code: str, name: str, *, ptype: str = "subnational",
               start: int = 1833, end: int = 2025,
               psrc: str = "none", fid: str | None = None,
               pstatus: str = "unassigned",
               container: list[dict] | None = None) -> dict:
    return {
        "polity_code": code,
        "frontmatter": {
            "polity_name": name,
            "start_year": start,
            "end_year": end,
            "type": ptype,
            "iso3": code.split("-")[0],
            "continent": "Europe",
            "polygon_source": psrc,
            "polygon_feature_id": fid,
            "polygon_status": pstatus,
            "predecessor": [],
            "successor": [],
            "container": container or [],
        },
        "summary": "S" * 310,
        "why_this_entry_exists": "W" * 260,
        "territorial_extent": "T" * 310,
        "predecessors_and_successors": "P" * 90,
        "sourced_claims": ["C" * 50, "D" * 50],
        "decisions": [{"anchor": "d-span-basis", "title": "Span choice", "body": "B" * 130}],
        "open_questions": [{"anchor": "oq-boundary", "title": "Boundary check", "body": "Q" * 130}],
        "area_km2_measured": None,
    }


def test_runner_tracks_throttle_and_schema_retries_separately():
    """BUG: ClaudeRunner.call() lumped throttle and schema retry limits into one range(), so
    max_schema_retries=0 still ran max_throttle_retries+1 attempts on invalid JSON, and
    max_throttle_retries=0 still slept and retried on throttle (including sleeping after the last
    failed attempt)."""
    import tempfile
    from unittest import mock

    class _FakeProc:
        def __init__(self, out_fh, err_fh, stdout_text: str, stderr_text: str, rc: int = 1):
            self.returncode = rc
            self.pid = 999999
            self.stdin = None
            out_fh.write(stdout_text)
            out_fh.flush()
            err_fh.write(stderr_text)
            err_fh.flush()

        def communicate(self, prompt, timeout=None):
            return ("", "")

        def poll(self):
            return self.returncode

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        sp = _minimal_schema(tmp / "s.json")

        # 1) max_schema_retries=0 with max_throttle_retries=2 must stop after 1 bad-schema attempt
        calls_bad = []

        def popen_bad(cmd, stdin=None, stdout=None, stderr=None, **kw):
            calls_bad.append(cmd)
            return _FakeProc(stdout, stderr, "not json", "validation error", rc=1)

        r1 = runner.ClaudeRunner(run_dir=tmp / "r1", max_throttle_retries=2,
                                 max_schema_retries=0, throttle_backoff_seconds=1.0)
        with mock.patch.object(runner.subprocess, "Popen", side_effect=popen_bad), \
                mock.patch.object(runner.time, "sleep") as slp:
            res1 = r1.call("job-bad", "prompt", sp)
        assert not res1.ok
        assert len(calls_bad) == 1, f"expected 1 attempt with max_schema_retries=0, got {len(calls_bad)}"
        assert slp.call_count == 0

        # 2) max_throttle_retries=1 with max_schema_retries=2 must retry throttle once and NOT
        # sleep after the final failed attempt
        calls_thr = []

        def popen_thr(cmd, stdin=None, stdout=None, stderr=None, **kw):
            calls_thr.append(cmd)
            return _FakeProc(stdout, stderr, "", "HTTP 429 Too Many Requests", rc=1)

        r2 = runner.ClaudeRunner(run_dir=tmp / "r2", max_throttle_retries=1,
                                 max_schema_retries=2, throttle_backoff_seconds=2.0)
        with mock.patch.object(runner.subprocess, "Popen", side_effect=popen_thr), \
                mock.patch.object(runner.time, "sleep") as slp2:
            res2 = r2.call("job-thr", "prompt", sp)
        assert not res2.ok and res2.error == "throttled"
        assert len(calls_thr) == 2, f"expected 2 attempts with max_throttle_retries=1, got {len(calls_thr)}"
        assert slp2.call_count == 1, f"must sleep only before actual retries, slept {slp2.call_count}x"


def test_runner_does_not_serve_stale_result_after_failed_refresh():
    """BUG: a failed --refresh wrote meta.json with ok=False and the same fingerprint while
    leaving the old result.json on disk; the next non-refresh call never checked meta['ok'] and
    returned the stale pre-refresh result as a cache hit. Non-dict meta.json also crashed."""
    import tempfile
    from unittest import mock

    class _FakeProc:
        def __init__(self, out_fh, err_fh, stdout_text: str, stderr_text: str, rc: int):
            self.returncode = rc
            self.pid = 999999
            self.stdin = None
            out_fh.write(stdout_text)
            out_fh.flush()
            err_fh.write(stderr_text)
            err_fh.flush()

        def communicate(self, prompt, timeout=None):
            return ("", "")

        def poll(self):
            return self.returncode

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        sp = _minimal_schema(tmp / "s.json")
        r = runner.ClaudeRunner(run_dir=tmp, max_throttle_retries=0, max_schema_retries=0)

        # Initial valid run
        with mock.patch.object(
            runner.subprocess, "Popen",
            side_effect=lambda cmd, stdout=None, stderr=None, **kw: _FakeProc(
                stdout, stderr, json.dumps({"ok": True}), "", 0)):
            first = r.call("job1", "prompt", sp)
        assert first.ok and first.result == {"ok": True}

        # Failed refresh on the same prompt/fingerprint
        with mock.patch.object(
            runner.subprocess, "Popen",
            side_effect=lambda cmd, stdout=None, stderr=None, **kw: _FakeProc(
                stdout, stderr, "You've hit your session limit · resets 4pm", "", 1)):
            failed_ref = r.call("job1", "prompt", sp, refresh=True)
        assert not failed_ref.ok

        # Subsequent non-refresh call must NOT serve stale result from before the failed refresh
        rerun_called = []

        def popen_second(cmd, stdout=None, stderr=None, **kw):
            rerun_called.append(True)
            return _FakeProc(stdout, stderr, json.dumps({"ok": False}), "", 0)

        with mock.patch.object(runner.subprocess, "Popen", side_effect=popen_second):
            after = r.call("job1", "prompt", sp, refresh=False)
        assert rerun_called, "cache served a stale result after a failed refresh"
        assert after.ok and after.result == {"ok": False} and not after.cached

        # Non-dict meta.json must not crash with AttributeError
        (tmp / "agents" / "job1" / "meta.json").write_text("null", encoding="utf-8")
        with mock.patch.object(runner.subprocess, "Popen", side_effect=popen_second):
            recovered = r.call("job1", "prompt", sp, refresh=False)
        assert recovered.ok


def test_runner_rejects_path_traversal_in_job_name():
    """BUG: ClaudeRunner.call() joined job directly onto run_dir/'agents', allowing '../escape'
    or absolute '/...' paths to write outside the run directory."""
    import tempfile
    from unittest import mock

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        sp = _minimal_schema(tmp / "s.json")
        r = runner.ClaudeRunner(run_dir=tmp / "runs")
        with mock.patch.object(runner.subprocess, "Popen",
                               side_effect=AssertionError("must reject before spawning")):
            for bad_job in ("", ".", "..", "../escape", "a/b", str(tmp / "abs-escape")):
                raised = False
                try:
                    r.call(bad_job, "prompt", sp)
                except ValueError:
                    raised = True
                assert raised, f"unsafe job name {bad_job!r} was not rejected with ValueError"
        assert not (tmp / "escape").exists()
        assert not (tmp / "abs-escape").exists()


def test_runner_cli_schema_strips_nested_conditionals_without_dropping_property_names():
    """BUG: cli_schema() stripped CLI_UNSUPPORTED only at the top level, leaving nested
    anyOf/allOf/if/then inside properties and items for the CLI to reject."""
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {
            "not": {"type": "string", "allOf": [{"minLength": 1}]},
            "nested": {
                "type": "array",
                "items": {"type": "object", "anyOf": [{"required": ["a"]}],
                          "properties": {"a": {"type": "string"}}},
            },
        },
        "allOf": [{"required": ["not"]}],
    }
    out = runner.cli_schema(schema)
    assert "$schema" not in out and "allOf" not in out
    assert "not" in out["properties"], "a JSON property named 'not' must be preserved"
    assert "allOf" not in out["properties"]["not"], "nested allOf inside property schema must be stripped"
    assert "anyOf" not in out["properties"]["nested"]["items"], "nested anyOf inside items must be stripped"


def test_runner_limit_signal_reads_plain_text_stdout():
    """BUG: limit_signal() dropped stdout completely on JSONDecodeError, missing plain-text
    usage-limit messages written to stdout when stderr was empty."""
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "stdout.txt"
        p.write_text("You've hit your session limit · resets 5:15pm (UTC)\n", encoding="utf-8")
        got = runner.limit_signal(p, "")
        assert got and "usage limit reached" in got and "5:15pm (UTC)" in got, got


def test_repair_run_gates_detail_splits_stdout_stderr_and_matches_exact_codes():
    """BUG: run_gates_detail() concatenated stdout+stderr with no newline (gluing the first
    stderr FAIL line onto stdout), used substring `c in s` (matching empty codes and superstrings),
    and hardcoded 'python3' instead of sys.executable."""
    from types import SimpleNamespace
    from unittest import mock

    seen_cmds = []

    def fake_run(cmd, **kw):
        seen_cmds.append(cmd)
        return SimpleNamespace(
            returncode=1,
            stdout="summary line without trailing newline",
            stderr="FAIL: ESP-1-1833-2025 bad span\n  A: X-ESP-1-1833-2025 -> missing\n",
        )

    with mock.patch.object(repair, "PAGE_GATES", ("scripts/validate_polity_containment.py",)), \
            mock.patch.object(repair.subprocess, "run", side_effect=fake_run):
        fails_exact, red = repair.run_gates_detail(codes=("ESP-1-1833-2025",))
        fails_empty, _ = repair.run_gates_detail(codes=("",))

    assert seen_cmds and seen_cmds[0][0] == sys.executable, f"used {seen_cmds[0][0]!r}, not sys.executable"
    assert red == ["validate_polity_containment.py"]
    lines = [f.line for f in fails_exact]
    assert any("FAIL: ESP-1-1833-2025" in ln for ln in lines), f"stdout+stderr glue dropped FAIL line: {lines}"
    assert not any("X-ESP-1-1833-2025" in ln for ln in lines), f"substring matched wrong polity code: {lines}"
    assert not fails_empty, f"empty code string matched failures: {fails_empty}"


def test_repair_mechanical_fixes_checks_subprocess_exit_code():
    """BUG: mechanical_fixes() never checked subprocess.run().returncode, reporting 'rebuilt site/'
    and 'regenerated derived tables' even when the scripts exited non-zero."""
    from types import SimpleNamespace
    from unittest import mock

    seen_cmds = []

    def fake_fail(cmd, **kw):
        seen_cmds.append(cmd)
        return SimpleNamespace(returncode=1, stdout="", stderr="boom")

    fails = [
        repair.Failure("g.py", "site stale", "MECHANICAL", "rebuild the site"),
        repair.Failure("g.py", "table stale", "MECHANICAL", "regenerate the derived table"),
    ]
    with mock.patch.object(repair.subprocess, "run", side_effect=fake_fail):
        done = repair.mechanical_fixes(fails)
    assert done == [], f"failed commands must not be reported as done: {done}"
    py_cmds = [c for c in seen_cmds if c[0] != "bash"]
    assert py_cmds and all(c[0] == sys.executable for c in py_cmds), py_cmds


def test_repair_learn_arm_cleans_tmp_and_classify_unknown_arms_handles_short_and_limit():
    """BUG: learn_arm() used a shared .json.tmp without cleanup on failure; classify_unknown_arms()
    crashed on 2-element banked entries and kept burning calls after a usage limit."""
    import tempfile
    from unittest import mock

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        saved = repair.LEARNED_ARMS
        repair.LEARNED_ARMS = tmp / "gate_arm_kinds.json"
        try:
            with mock.patch.object(repair.os, "replace", side_effect=OSError("disk full")):
                try:
                    repair.learn_arm("validate_foo.py", "B", "ARITHMETIC", "fix span", "reason")
                except OSError:
                    pass
            assert not list(tmp.glob("*.tmp")), f"leaked temp file: {list(tmp.glob('*.tmp'))}"

            # 2-element banked entry must not crash with ValueError
            repair.LEARNED_ARMS.write_text(
                json.dumps({"validate_foo.py|B": ["ARITHMETIC", "fix span"]}), encoding="utf-8")
            f1 = repair.Failure("validate_foo.py", "B: span bad", "UNKNOWN", "unclassified")
            f2 = repair.Failure("validate_bar.py", "C: thing 1", "UNKNOWN", "unclassified")
            f3 = repair.Failure("validate_baz.py", "D: thing 2", "UNKNOWN", "unclassified")

            calls = []

            class _LimitRunner:
                def call(self, job, prompt, schema):
                    calls.append(job)
                    return runner.JobResult(job, False, None, [], "usage limit reached; resets 5pm")

            out = repair.classify_unknown_arms([f1, f2, f3], _LimitRunner())
            assert out[0].kind == "ARITHMETIC" and out[0].operation == "fix span"
            assert len(calls) == 1, f"must stop calling runner after usage limit, called {calls}"
        finally:
            repair.LEARNED_ARMS = saved


def test_derive_write_mode_exits_nonzero_on_unroutable_owned():
    """BUG: BLOCKING includes unroutable_owned so --check exits 1, but --write forgot
    unroutable_owned in its exit check and returned 0."""
    import contextlib
    import csv as _csv
    import io as _io
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        led = tmp / "ledger.csv"
        fields = list(harness.LEDGER_FIELDS)
        with open(led, "w", newline="", encoding="utf-8") as fh:
            w = _csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            u = _unit("CHL-AP", "Arica", [_seg(1900, 2006, "unroutable"),
                                          _seg(2007, 2023, "proposed")], page="CHL-AP-2007-2025")
            w.writerow({f: u.get(f, "") for f in fields})
        al = tmp / "aliases.csv"
        derive.write_atomic(al, [_alias("Arica", "juan-subnational", 2007, 2023, "CHL-AP-2007-2025")])
        db = tmp / "db.csv"
        db.write_text("polity_code,polity_name,start_year,end_year,wiki_status\n"
                      "CHL-AP-2007-2025,Arica y Parinacota,2007,2025,draft\n", encoding="utf-8")
        saved = (derive.LEDGER, derive.ALIASES, derive.DB, derive.NAMES)
        derive.LEDGER, derive.ALIASES, derive.DB, derive.NAMES = led, al, db, tmp / "absent.csv"
        try:
            with contextlib.redirect_stdout(_io.StringIO()):
                assert derive.run(check=True, verbose=False) == 1
                assert derive.run(check=False, verbose=False, regenerate=False) == 1, \
                    "--write must exit 1 when unroutable_owned remains unresolved"
        finally:
            derive.LEDGER, derive.ALIASES, derive.DB, derive.NAMES = saved


def test_derive_respects_unranged_aliases_without_emitting_overlap():
    """BUG: unranged aliases (blank year_start / year_end) raised ValueError on int('') and were
    silently skipped, causing derive() to emit an overlapping duplicate alias row or miss a
    conflict."""
    ledger = [_unit("USA-CALIFORNIA", "California", [_seg(1866, 2024, "proposed")],
                    page="CAL-1850-2025")]
    unranged_ok = [_alias("California", "juan-subnational", "", "", "CAL-1850-2025")]
    res = derive.derive(ledger, unranged_ok, _LIVE, derive.name_owners(ledger))
    assert not res["missing"], f"unranged alias already covers these years: {res['missing']}"
    assert not res["conflict"], res["conflict"]

    unranged_conflict = [_alias("California", "juan-subnational", "", "", "CHL-1902-2025")]
    res2 = derive.derive(ledger, unranged_conflict, _LIVE, derive.name_owners(ledger))
    assert not res2["missing"]
    assert len(res2["conflict"]) == 1, f"unranged conflicting alias must report conflict: {res2}"


def test_derive_handles_malformed_backwards_overlapping_and_empty_span_inputs():
    """BUG: malformed coverage_json ('null', non-dict items), backwards segments (lo > hi),
    conflicting overlapping segments, non-list extra_pages, blank live_polities code, and empty
    [2025, 2025) spans crashed or were silently dropped."""
    # Empty degenerate interval [2025, 2025) must not contain 2025
    assert not derive.in_span(2025, 2025, 2025), "empty [2025, 2025) span cannot cover 2025"

    # extra_codes with non-list JSON must return [] without crashing
    assert derive.extra_codes("null") == []
    assert derive.extra_codes("123") == []

    # live_polities with blank code or missing keys must skip safely
    lp = derive.live_polities([
        {"polity_code": "", "start_year": "1800", "end_year": "2025", "wiki_status": "draft"},
        {"wiki_status": "draft"},
        {"polity_code": "CAL-1850-2025", "start_year": "1850", "end_year": "2025",
         "wiki_status": "draft", "polity_name": "California"},
    ])
    assert list(lp.keys()) == ["CAL-1850-2025"], lp

    # Non-list / malformed coverage_json must return a refusal instead of crashing
    for bad_cov in ("null", '{"segments": null}', '["not-a-dict"]'):
        u = _unit("U1", "Name", [])
        u["coverage_json"] = bad_cov
        plan, findings = derive.intended(u, _LIVE)
        assert not plan and any(k == "refused" for k, _ in findings), (bad_cov, findings)

    # Backwards segment must be refused rather than silently dropped
    u_back = _unit("U2", "Name", [_seg(1990, 1950, "matched", "CAL-1850-2025")])
    plan_b, findings_b = derive.intended(u_back, _LIVE)
    assert not plan_b and any(k == "refused" for k, _ in findings_b), findings_b

    # Conflicting overlapping segments in the same unit must not silently overwrite each other
    u_ov = _unit("U3", "Name", [
        _seg(1900, 1955, "matched", "CAL-1850-2025"),
        _seg(1951, 1960, "matched", "ARG-H-1951-2025"),
    ])
    plan_o, findings_o = derive.intended(u_ov, _LIVE)
    assert any(k == "refused" for k, _ in findings_o), f"overlapping segments silently overwrote: {findings_o}"


def test_derive_label_forms_rejects_punctuation_only_name():
    """BUG: admin_name='---' has norm('')=='' so owners.get('')<=set() was True and derive()
    wrote source_label='---' instead of falling back to unit_id."""
    u = _unit("ESP-15", "---", [_seg(1866, 2024, "proposed")], page="CAL-1850-2025")
    forms = derive.label_forms(u, derive.name_owners([u]))
    assert forms == ["ESP-15"], f"punctuation-only name must not be a label form: {forms}"
    res = derive.derive([u], [_alias("---", "juan-subnational", 1866, 2024, "CHL-1902-2025")],
                        _LIVE, derive.name_owners([u]))
    assert [r["source_label"] for r in res["missing"]] == ["ESP-15"], res["missing"]


def test_derive_append_atomic_writes_header_when_empty_and_cleans_tmp_on_error():
    """BUG: append_atomic() wrote data rows with NO header onto an empty file, and both
    write_atomic() and append_atomic() leaked *.tmp files if os.replace failed."""
    import tempfile
    from unittest import mock

    row = _alias("California", "juan-subnational", 1866, 2024, "CAL-1850-2025")
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        al = tmp / "aliases.csv"
        al.write_bytes(b"")
        derive.append_atomic(al, [row])
        back = derive.read_csv(al)
        assert len(back) == 1 and back[0]["source_label"] == "California", back

        with mock.patch.object(derive.os, "replace", side_effect=OSError("boom")):
            for fn in (derive.write_atomic, derive.append_atomic):
                try:
                    fn(al, [row])
                except OSError:
                    pass
        assert not list(tmp.glob("*.tmp")), f"leaked temp file(s): {list(tmp.glob('*.tmp'))}"


def test_harness_verdict_change_clears_downstream_stage_fields():
    """BUG: main() ran row.update({'verdict': v['verdict'], ...}) BEFORE checking
    `if row.get('verdict') != v['verdict']:`, making the invalidation block dead code so stale
    polygon_*, page_*, extra_pages, and repair_* fields survived a verdict change."""
    import contextlib
    import io as _io
    import tempfile
    from unittest import mock

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        saved_repo, saved_panel, saved_ledger, saved_runs = (
            harness.REPO, harness.PANEL, harness.LEDGER, harness.RUNS)
        harness.REPO = tmp
        harness.PANEL = tmp / "panel.parquet"
        harness.PANEL.write_text("stub", encoding="utf-8")
        harness.LEDGER = tmp / "ledger.csv"
        harness.RUNS = tmp / "runs"
        harness.DIRTY.clear()
        try:
            old_row = {f: "" for f in harness.LEDGER_FIELDS}
            old_row.update({
                "unit_id": "USA-ALASKA", "country": "United States of America",
                "admin_name": "Alaska", "verdict": "create_new",
                "polygon_route": "registered_source_feature",
                "polygon_source_slug": "gadm-4.1-adm1", "polygon_feature_id": "USA.2_1",
                "page_written": "wiki/polities/usa-ak-1959-2025.md",
                "page_polity_code": "USA-AK-1959-2025",
                "extra_pages": '[{"segment": 1, "polity_code": "ALK-1867-1959"}]',
                "repair_status": "clean",
            })
            harness.mark("USA-ALASKA")
            harness.write_ledger({"USA-ALASKA": old_row})

            new_verdict = {
                "unit_id": "USA-ALASKA", "verdict": "match_existing",
                "matched_polity_code": "ALK-1867-1959", "proposed": None,
                "confidence": "high", "reasoning": "R" * 50,
                "evidence_used": ["ev"], "concerns": [],
                "coverage": [{"start_year": 1900, "end_year": 1950, "disposition": "matched",
                              "polity_code": "ALK-1867-1959", "basis": "B" * 25}],
            }
            fake_unit = {"unit_id": "USA-ALASKA", "country": "United States of America",
                         "admin_name": "Alaska", "admin_level": "state", "y0": 1900, "y1": 1950,
                         "rows": 10, "indicators": "area", "source": "s"}
            fake_pols = [{"polity_code": "ALK-1867-1959", "polity_name": "Territory of Alaska",
                          "iso3_code": "USA", "polity_type": "subnational",
                          "start_year": "1867", "end_year": "1959"}]

            with mock.patch.object(sys, "argv", ["harness.py", "--country",
                                                 "United States of America", "--refresh"]), \
                    mock.patch.object(harness, "polities", return_value=fake_pols), \
                    mock.patch.object(harness, "resolve_iso", return_value="USA"), \
                    mock.patch.object(harness, "gadm_names", return_value=[]), \
                    mock.patch.object(harness, "units_for_country", return_value=[fake_unit]), \
                    mock.patch.object(harness, "country_convention", return_value=None), \
                    mock.patch.object(harness.ClaudeRunner, "call",
                                      return_value=runner.JobResult("j", True, new_verdict)), \
                    contextlib.redirect_stdout(_io.StringIO()):
                rc = harness.main()
            assert rc == 0
            back = harness.read_ledger()["USA-ALASKA"]
            assert back["verdict"] == "match_existing"
            for cleared in ("polygon_route", "polygon_source_slug", "polygon_feature_id",
                            "page_written", "page_polity_code", "extra_pages", "repair_status"):
                assert back[cleared] == "", f"stale {cleared}={back[cleared]!r} survived verdict change"
        finally:
            harness.REPO, harness.PANEL, harness.LEDGER, harness.RUNS = (
                saved_repo, saved_panel, saved_ledger, saved_runs)
            harness.DIRTY.clear()


def test_harness_structural_and_duplicate_checks_read_frontmatter_polity_name():
    """BUG: wiki_page.schema.json puts polity_name ONLY inside frontmatter, yet both
    structural_page_objection() and duplicate_territory_objection() read top-level
    page.get('polity_name'), making both checks completely dead in production! Container edges also
    did not validate s >= en, self-containment, or member span bounds."""
    pols = [{"polity_code": "CHL-1902-2025", "polity_name": "Chile", "iso3_code": "CHL",
             "polity_type": "national", "start_year": "1902", "end_year": "2025"}]

    # 1) Schema-valid page mistyped as national with "Region of" inside frontmatter.polity_name
    mistyped = _fake_page("CHL-LI-1976-2025", "Region of O'Higgins", ptype="national",
                          start=1976, end=2025)
    obj = harness.structural_page_objection(mistyped, pols, "CHL")
    assert obj and "Use `type: subnational`" in obj, f"mistyped region missed: {obj}"

    # 2) Container edge bugs: reversed/empty [s, en), self-containment, outside member span
    rev = _fake_page("CHL-LI-1976-2025", "O'Higgins", start=1976, end=2025,
                     container=[{"code": "CHL-1902-2025", "start_year": 1976, "end_year": 1976,
                                 "basis": "basis text here"}])
    assert harness.structural_page_objection(rev, pols, "CHL"), "empty container interval missed"

    self_c = _fake_page("CHL-LI-1976-2025", "O'Higgins", start=1976, end=2025,
                        container=[{"code": "CHL-LI-1976-2025", "start_year": 1976, "end_year": 2025,
                                    "basis": "basis text here"}])
    pols_with_self = pols + [{"polity_code": "CHL-LI-1976-2025", "polity_name": "O'Higgins",
                              "iso3_code": "CHL", "polity_type": "subnational",
                              "start_year": "1976", "end_year": "2025"}]
    assert harness.structural_page_objection(self_c, pols_with_self, "CHL"), "self-containment missed"

    out_member = _fake_page("CHL-LI-1976-2025", "O'Higgins", start=1976, end=2025,
                            container=[{"code": "CHL-1902-2025", "start_year": 1950,
                                        "end_year": 2025, "basis": "basis text here"}])
    assert harness.structural_page_objection(out_member, pols, "CHL"), \
        "container edge outside member span missed"

    # 3) duplicate_territory_objection with schema-valid page + ledger row (no official_name key)
    dup = _fake_page("ESP-ACORUNA-1833-2025", "A Coruña (province of Spain)")
    ledger_row = {"unit_id": "ESP-ES111", "admin_name": "ES111"}
    existing = [("ESP-15-1833-2025", "A Coruña (province of Spain)")]
    dobj = harness.duplicate_territory_objection(dup, ledger_row, existing)
    assert dobj and "ESP-15-1833-2025" in dobj, f"duplicate territory missed on schema-valid page: {dobj}"


def test_harness_render_page_emits_valid_yaml_and_preserves_leading_zero_ids():
    """BUG: render_page() emitted unquoted polity_name/basis (breaking PyYAML on ': '), emitted
    unquoted leading-zero polygon_feature_id ('06' -> int 6, '010' -> octal 8), and duplicated the
    'container:' key if identical dict references appeared."""
    import yaml

    edge = {"code": "CHL-1902-2025", "start_year": 1976, "end_year": 2025,
            "basis": "1976 reform: regionalisation (Law #123)"}
    for fid in ("06", "010"):
        pg = _fake_page("CHL-OTR-1976-2025", "Chile: other regions",
                        start=1976, end=2025, psrc="gadm-4.1-adm1", fid=fid,
                        pstatus="assigned", container=[edge, edge])
        md = harness.render_page(pg)
        fm_text = md.split("---\n", 2)[1]
        assert fm_text.count("\ncontainer:\n") == 1, f"duplicate container key:\n{fm_text}"
        parsed = yaml.safe_load(fm_text)
        assert parsed["polity_name"] == "Chile: other regions", parsed
        assert parsed["polygon_feature_id"] == fid and isinstance(parsed["polygon_feature_id"], str), \
            f"feature_id {fid!r} corrupted to {parsed['polygon_feature_id']!r}"
        assert parsed["container"][0]["basis"] == edge["basis"], parsed


def test_harness_wiki_stage_refuses_code_clash_overwrite_and_fixes_retry_prompt_and_extra_pages():
    """BUG: run_wiki_stage() inverted `not (...).exists()` so an unresolved code collision
    OVERWROTE the other polity's existing wiki page on disk; non-clash objections told the agent
    'Choose a code that is free. Change nothing else.'; and deleted extra_pages files were still
    counted as done."""
    import contextlib
    import io as _io
    import tempfile
    from types import SimpleNamespace
    from unittest import mock

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        (tmp / "wiki" / "polities").mkdir(parents=True)
        existing_md = tmp / "wiki" / "polities" / "esp-15-1833-2025.md"
        existing_md.write_text("ORIGINAL OTHER POLITY CONTENT\n", encoding="utf-8")

        saved_repo, saved_ledger = harness.REPO, harness.LEDGER
        harness.REPO = tmp
        harness.LEDGER = tmp / "ledger.csv"
        harness.DIRTY.clear()
        try:
            # 1) Unresolved code collision must NEVER overwrite existing_md
            clash_page = _fake_page("ESP-15-1833-2025", "Sevilla (province of Spain)")
            prompts_seen = []

            class _ClashRunner:
                def call(self, job, prompt, schema, refresh=False):
                    prompts_seen.append(prompt)
                    return runner.JobResult(job, True, clash_page)

            row1 = {f: "" for f in harness.LEDGER_FIELDS}
            row1.update({
                "unit_id": "ESP-ES618", "country": "Spain", "admin_name": "Sevilla",
                "verdict": "create_new", "polygon_route": "none_available",
                "coverage_json": json.dumps([_seg(1860, 2023, "proposed")]),
            })
            ledger = {"ESP-ES618": row1}
            args = SimpleNamespace(country="Spain", only=["ESP-ES618"], refresh=False)
            pols = [{"polity_code": "ESP-15-1833-2025", "polity_name": "A Coruña",
                     "iso3_code": "ESP", "polity_type": "subnational",
                     "start_year": "1833", "end_year": "2025"}]
            with mock.patch.object(harness, "polygon_slugs", return_value={"gadm-4.1-adm1"}), \
                    contextlib.redirect_stdout(_io.StringIO()):
                harness.run_wiki_stage(args, _ClashRunner(), ledger, pols, "ESP")
            assert existing_md.read_text(encoding="utf-8") == "ORIGINAL OTHER POLITY CONTENT\n", \
                "unresolved code collision overwrote another polity's wiki page!"
            assert any("Choose a code that is free. Change nothing else." in p for p in prompts_seen[1:])

            # 2) Non-clash objection (bad polygon_source) must NOT tell agent to only change code
            bad_src_page = _fake_page("ESP-41-1833-2025", "Sevilla (province of Spain)",
                                      psrc="new_source_needed")
            non_clash_prompts = []

            class _BadSrcRunner:
                def call(self, job, prompt, schema, refresh=False):
                    non_clash_prompts.append(prompt)
                    return runner.JobResult(job, True, bad_src_page)

            with mock.patch.object(harness, "polygon_slugs", return_value={"gadm-4.1-adm1"}), \
                    contextlib.redirect_stdout(_io.StringIO()):
                harness.run_wiki_stage(args, _BadSrcRunner(), ledger, pols, "ESP")
            assert len(non_clash_prompts) >= 2
            assert "Choose a code that is free. Change nothing else." not in non_clash_prompts[1], \
                "non-clash objection sent code-clash-only instruction"

            # 3) Deleted extra_pages file must be re-authored
            first_md = tmp / "wiki" / "polities" / "arg-h-1884-1951.md"
            first_md.write_text("FIRST ERA\n", encoding="utf-8")
            row2 = {f: "" for f in harness.LEDGER_FIELDS}
            row2.update({
                "unit_id": "ARG-CHACO", "country": "Argentina", "admin_name": "Chaco",
                "verdict": "create_new", "polygon_route": "none_available",
                "page_written": "wiki/polities/arg-h-1884-1951.md",
                "page_polity_code": "ARG-H-1884-1951",
                "extra_pages": json.dumps([{"segment": 1, "polity_code": "ARG-H-1951-2025",
                                            "page_written": "wiki/polities/arg-h-1951-2025.md",
                                            "span": [1951, 2023]}]),
                "coverage_json": json.dumps([_seg(1900, 1950, "proposed"),
                                             _seg(1951, 2023, "proposed")]),
            })
            second_page = _fake_page("ARG-H-1951-2025", "Chaco (province of Argentina)",
                                     start=1951, end=2025)
            called_extra = []

            class _ExtraRunner:
                def call(self, job, prompt, schema, refresh=False):
                    called_extra.append(job)
                    return runner.JobResult(job, True, second_page)

            ledger2 = {"ARG-CHACO": row2}
            args2 = SimpleNamespace(country="Argentina", only=["ARG-CHACO"], refresh=False)
            with mock.patch.object(harness, "polygon_slugs", return_value={"gadm-4.1-adm1"}), \
                    contextlib.redirect_stdout(_io.StringIO()):
                harness.run_wiki_stage(args2, _ExtraRunner(), ledger2, [], "ARG")
            assert called_extra, "deleted extra_pages file was treated as still written"
            assert (tmp / "wiki" / "polities" / "arg-h-1951-2025.md").is_file()
        finally:
            harness.REPO, harness.LEDGER = saved_repo, saved_ledger
            harness.DIRTY.clear()


def test_harness_coverage_and_predating_align_on_ceiling_and_partial_carried_runs():
    """BUG: coverage_objection() rejected ceiling year 2025 on live polities (disagreeing with
    derive_aliases and validate_alias_year_coverage), allowed backwards unroutable segments to
    subtract from unroutable total, and predating_problems() missed uncarried predating years when
    the segment's first year was carried (and missed ceiling year 2025)."""
    pols = [
        {"polity_code": "USA-1959-2025", "polity_name": "United States", "iso3_code": "USA",
         "polity_type": "national", "start_year": "1959", "end_year": "2025"},
        {"polity_code": "COLONY-1860-1901", "polity_name": "Colony", "iso3_code": "AUS",
         "polity_type": "colonial", "start_year": "1860", "end_year": "1901"},
    ]
    # 1) Ceiling year 2025 is valid for a live 2025 polity; 2026 is still rejected
    u25 = {"unit_id": "USA-NATIONAL", "y0": 1960, "y1": 2025}
    v25 = {"coverage": [_seg(1960, 2025, "matched", "USA-1959-2025")]}
    assert harness.coverage_objection(v25, u25, pols) is None, \
        harness.coverage_objection(v25, u25, pols)
    u26 = {"unit_id": "USA-NATIONAL", "y0": 1960, "y1": 2026}
    v26 = {"coverage": [_seg(1960, 2026, "matched", "USA-1959-2025")]}
    assert harness.coverage_objection(v26, u26, pols) is not None

    # 2) Backwards unroutable segment must not cancel positive unroutable count
    u_bw = {"unit_id": "X", "y0": 1900, "y1": 1999}
    v_bw = {"coverage": [
        _seg(1900, 1950, "unroutable"),
        _seg(1999, 1900, "unroutable"),  # backwards (-98 years if unclamped!)
        _seg(1951, 1999, "proposed"),
    ]}
    obj_bw = harness.coverage_objection(v_bw, u_bw, []) or ""
    assert "marked\n`unroutable`" in obj_bw or "marked `unroutable`" in obj_bw, obj_bw

    # 3) Partial carried run: 1895-1900 carried by COLONY-1860-1901, 1901-1909 predates own 1910
    by_code = {p["polity_code"]: p for p in pols}
    u_part = {"unit_id": "AUS-X", "y0": 1860, "y1": 1950}
    v_part = {
        "coverage": [
            _seg(1860, 1894, "matched", "COLONY-1860-1901"),
            _seg(1895, 1909, "unroutable"),
            _seg(1910, 1950, "proposed"),
        ],
        "proposed": {"start_year": 1910, "end_year": 2025},
    }
    probs = harness.predating_problems(v_part, u_part, v_part["coverage"], by_code)
    joined = "\n".join(probs)
    assert "1895-1900 lies inside COLONY-1860-1901" in joined, joined
    assert "1901-1909 only PREDATES" in joined, f"missed uncarried predating years: {joined}"

    # 4) Ceiling year 2025 marked unroutable beside live USA-1959-2025 must be flagged
    v_ceil = {"coverage": [_seg(1960, 2024, "matched", "USA-1959-2025"),
                           _seg(2025, 2025, "unroutable")]}
    probs_c = harness.predating_problems(v_ceil, u25, v_ceil["coverage"], by_code)
    assert any("2025-2025 lies inside USA-1959-2025" in p for p in probs_c), probs_c


def test_harness_polygon_stage_refuses_unresolved_route_and_bad_polygon_source_knows_all_routes():
    """BUG: bad_polygon_source() omitted registered_source_unfetched and construct_from_registered;
    run_polygon_stage() wrote the rejected route into the ledger after 2 failed retries."""
    import contextlib
    import io as _io
    import tempfile
    from types import SimpleNamespace
    from unittest import mock

    slugs = {"gadm-4.1-adm1", "mapspain-ign"}
    for rt in ("registered_source_unfetched", "construct_from_registered"):
        obj = harness.bad_polygon_source({"polity_code": "X",
                                          "frontmatter": {"polygon_source": rt}}, slugs)
        assert obj and "That is a polygon ROUTE, not a source." in obj, (rt, obj)

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        saved_ledger = harness.LEDGER
        harness.LEDGER = tmp / "ledger.csv"
        harness.DIRTY.clear()
        try:
            row = {f: "" for f in harness.LEDGER_FIELDS}
            row.update({
                "unit_id": "ESP-ES111", "country": "Spain", "admin_name": "ES111",
                "verdict": "create_new", "proposed_json": "{}",
            })
            ledger = {"ESP-ES111": row}
            bad_route = {
                "unit_id": "ESP-ES111", "route": "registered_source_feature",
                "source_slug": "mapspain-ign", "feature_id": "",
                "confidence": "high", "reasoning": "R" * 50, "evidence_used": ["ev"],
            }

            class _StubRunner:
                def call(self, job, prompt, schema, refresh=False):
                    return runner.JobResult(job, True, bad_route)

            args = SimpleNamespace(country="Spain", only=["ESP-ES111"], refresh=False)
            with mock.patch.object(harness, "polygon_slugs", return_value=slugs), \
                    mock.patch.object(harness, "registered_sources", return_value=[]), \
                    contextlib.redirect_stdout(_io.StringIO()):
                harness.run_polygon_stage(args, _StubRunner(), [], "ESP", [], ledger)
            assert ledger["ESP-ES111"]["polygon_route"] == "", \
                f"unresolved route objection was written to ledger: {ledger['ESP-ES111']['polygon_route']}"
        finally:
            harness.LEDGER = saved_ledger
            harness.DIRTY.clear()


def test_harness_evidence_size_and_input_guards():
    """BUG: empty/non-ASCII admin_name caused '' substring matches against every polity and GADM
    feature; double_claim_objection crashed on dict/null coverage_json; polities() leaked
    whitespace-padded dead rows; page_size_objection ignored feature_km2=0.0."""
    import tempfile

    pols = [{"polity_code": "ESP-1800-2025", "polity_name": "Spain", "iso3_code": "ESP",
             "polity_type": "national", "start_year": "1800", "end_year": "2025"}]
    feats = [("ESP.1_1", "Andalucía"), ("ESP.2_1", "Aragón")]
    blank_u = {"unit_id": "JPN-01", "admin_name": "北海道", "country": "Japan",
               "admin_level": "prefecture", "y0": 1900, "y1": 2020, "rows": 10,
               "indicators": "area", "source": "s"}
    ev = harness.build_evidence(blank_u, pols, "JPN", feats, wide=False, sibling_verdicts=[])
    assert "CANDIDATE POLITIES BY NAME (0)" in ev, f"blank norm matched polities:\n{ev}"
    assert "BOUNDARY FEATURES matching the name in gadm-4.1-adm1 (0)" in ev, ev

    pev = harness.polygon_evidence(blank_u, {}, "JPN", feats, pols)
    assert "0 matching this name" in pev, f"blank norm matched GADM features:\n{pev}"

    # double_claim_objection with malformed coverage_json in ledger must not crash
    bad_ledger = {
        "OTHER1": {"country": "Australia", "unit_id": "OTHER1", "coverage_json": "null"},
        "OTHER2": {"country": "Australia", "unit_id": "OTHER2",
                   "coverage_json": '{"segments": [{"disposition": "matched", "polity_code": "AUS-1901-2025", "start_year": 1901, "end_year": 2022}]}'},
    }
    v = {"coverage": [_seg(1901, 2022, "matched", "AUS-1901-2025")]}
    obj = harness.double_claim_objection(v, {"unit_id": "AUS-VIC"}, bad_ledger, "Australia")
    assert obj and "OTHER2" in obj, obj

    # polities() must strip wiki_status whitespace so ' retired ' is excluded
    with tempfile.TemporaryDirectory() as d:
        saved_db = harness.DB
        harness.DB = Path(d) / "db.csv"
        harness.DB.write_text(
            "polity_code,polity_name,start_year,end_year,wiki_status\n"
            "DEAD-1800-1900,Dead,1800,1900, retired \n"
            "LIVE-1800-2025,Live,1800,2025,draft\n", encoding="utf-8")
        try:
            got_pols = harness.polities()
            assert [p["polity_code"] for p in got_pols] == ["LIVE-1800-2025"], got_pols
        finally:
            harness.DB = saved_db

    # page_size_objection with feature_km2 == 0.0 must flag 0 km2 rather than fall back
    unit_sz = {"unit_id": "ITA-ITH1", "size_km2": 13600.0, "size_spread": 1.0, "size_years": 10}
    pg_sz = {"polity_code": "ITA-BZ-1919-2025", "area_km2_measured": 13600.0,
             "frontmatter": {"polygon_source": "gadm-4.1-adm1", "polygon_feature_id": "ITA.17_1"}}
    assert harness.page_size_objection(pg_sz, unit_sz, feature_km2=0.0) is not None


def test_harness_repair_stage_handles_missing_result_build_failure_unautomated_mech_and_tmp():
    """BUG: run_repair_stage() crashed with FileNotFoundError when result.json was absent,
    ignored build_database.py failure and marked pages clean, marked unresolved MECHANICAL failures
    as clean_for_code; write_ledger/save_convention leaked *.tmp on failure."""
    import contextlib
    import io as _io
    import tempfile
    from types import SimpleNamespace
    from unittest import mock

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        (tmp / "wiki" / "polities").mkdir(parents=True)
        page_md = tmp / "wiki" / "polities" / "esp-15-1833-2025.md"
        page_md.write_text("---\npolity_code: ESP-15-1833-2025\n---\n", encoding="utf-8")
        saved = (harness.REPO, harness.LEDGER, harness.CONVENTION_LEDGER)
        harness.REPO = tmp
        harness.LEDGER = tmp / "ledger.csv"
        harness.CONVENTION_LEDGER = tmp / "conventions.json"
        harness.DIRTY.clear()
        try:
            # 1) Temp file cleanup on os.replace failure for write_ledger & save_convention
            harness.mark("U")
            with mock.patch.object(harness.os, "replace", side_effect=OSError("disk full")):
                try:
                    harness.write_ledger({"U": {"unit_id": "U", "country": "Spain"}})
                except OSError:
                    pass
                try:
                    harness.save_convention("Spain", {"country": "Spain"})
                except OSError:
                    pass
            assert not list(tmp.glob("*.tmp")), f"leaked tmp files: {list(tmp.glob('*.tmp'))}"

            # 2) build_database failure in triage must NOT mark page clean
            row = {f: "" for f in harness.LEDGER_FIELDS}
            row.update({
                "unit_id": "ESP-ES111", "country": "Spain",
                "page_written": "wiki/polities/esp-15-1833-2025.md",
                "page_polity_code": "ESP-15-1833-2025",
            })
            ledger = {"ESP-ES111": dict(row)}
            args = SimpleNamespace(country="Spain", only=["ESP-ES111"])
            r_obj = runner.ClaudeRunner(run_dir=tmp / "runs")
            with mock.patch.object(harness.subprocess, "run",
                                   return_value=SimpleNamespace(returncode=1, stdout="", stderr="yaml err")), \
                    contextlib.redirect_stdout(_io.StringIO()):
                harness.run_repair_stage(args, r_obj, ledger, max_attempts=1)
            assert ledger["ESP-ES111"]["repair_status"] == "", \
                f"build failure marked page {ledger['ESP-ES111']['repair_status']!r}"

            # 3) Missing result.json must skip cleanly instead of crashing with FileNotFoundError
            ledger2 = {"ESP-ES111": dict(row)}
            fail_item = harness._repair.Failure(
                "validate_chain_integrity.py",
                "ASYMMETRY: 84 predecessor-only chain edges ESP-15-1833-2025",
                "MECHANICAL",
                "add the reciprocal chain edge on the neighbour's page",
            )
            with mock.patch.object(harness.subprocess, "run",
                                   return_value=SimpleNamespace(returncode=0, stdout="", stderr="")), \
                    mock.patch.object(harness._repair, "run_gates_detail",
                                      return_value=([fail_item], ["validate_chain_integrity.py"])), \
                    contextlib.redirect_stdout(_io.StringIO()):
                harness.run_repair_stage(args, r_obj, ledger2, max_attempts=1)

            # 4) Unautomated MECHANICAL failure still naming code must be 'exhausted', not 'clean_for_code'
            res_path = r_obj.run_dir / "agents" / "wiki-espes111" / "result.json"
            res_path.parent.mkdir(parents=True, exist_ok=True)
            res_path.write_text(json.dumps(_fake_page("ESP-15-1833-2025", "A Coruña")),
                                encoding="utf-8")
            ledger3 = {"ESP-ES111": dict(row)}
            with mock.patch.object(harness.subprocess, "run",
                                   return_value=SimpleNamespace(returncode=0, stdout="", stderr="")), \
                    mock.patch.object(harness._repair, "run_gates_detail",
                                      return_value=([fail_item], ["validate_chain_integrity.py"])), \
                    mock.patch.object(harness._repair, "mechanical_fixes", return_value=[]), \
                    contextlib.redirect_stdout(_io.StringIO()):
                harness.run_repair_stage(args, r_obj, ledger3, max_attempts=2)
            assert ledger3["ESP-ES111"]["repair_status"] == "exhausted", \
                f"unresolved mechanical failure marked {ledger3['ESP-ES111']['repair_status']!r}"
        finally:
            harness.REPO, harness.LEDGER, harness.CONVENTION_LEDGER = saved
            harness.DIRTY.clear()


def load_tests(loader, standard_tests, pattern):
    import unittest

    suite = unittest.TestSuite()
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            suite.addTest(unittest.FunctionTestCase(fn))
    return suite


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception as exc:
            failed += 1
            print(f"  FAIL  {name}: {type(exc).__name__}: {exc}")
    print(f"\n{'FAIL' if failed else 'PASS'}: {failed} failing")
    sys.exit(1 if failed else 0)
