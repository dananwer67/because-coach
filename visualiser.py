"""visualiser.py - runs a SELECT query one stage at a time, in the order SQL really executes it.

SQL is written  SELECT ... FROM ... WHERE ... GROUP BY ... HAVING ... ORDER BY ... LIMIT
but it runs     FROM/JOIN -> WHERE -> GROUP BY -> HAVING -> SELECT -> ORDER BY -> LIMIT

For each stage we build a smaller query (with sqlglot) that shows the table at that point,
run it on a fresh in-memory SQLite database, and return the result as a pandas DataFrame.
"""
import sqlite3
from dataclasses import dataclass, field

import pandas as pd
import sqlglot
from sqlglot import exp

DIALECT = "sqlite"
KEPT, REMOVED = "✓ kept", "✗ removed"


@dataclass
class Step:
    clause: str        # e.g. "WHERE"
    title: str         # short heading shown to the student
    explanation: str   # one or two plain sentences
    code: str          # the part of the query this step runs
    table: pd.DataFrame
    status_column: str | None = None  # column showing which rows are kept/removed, if any
    notes: list = field(default_factory=list)  # gotchas worth pointing out at this step


class VisualiserError(Exception):
    """A query we can't (or won't) visualise. The message is safe to show to students."""


def parse_select(query):
    """Parse one SELECT statement. Anything else is rejected."""
    try:
        statements = [s for s in sqlglot.parse(query, read=DIALECT) if s is not None]
    except sqlglot.errors.ParseError as e:
        raise VisualiserError(f"That query has a syntax error: {str(e).splitlines()[0]}") from None
    if len(statements) != 1:
        raise VisualiserError("Please enter exactly one query.")
    select = statements[0]
    if not isinstance(select, exp.Select):
        raise VisualiserError("The visualiser only works with a single SELECT query (no UNION, INSERT, UPDATE or DELETE).")
    if not select.args.get("from_"):
        raise VisualiserError("The query needs a FROM clause.")
    return select


def run(setup_sql, query):
    """Run a query on a brand-new in-memory database built from setup_sql."""
    con = sqlite3.connect(":memory:")
    try:
        con.executescript(setup_sql)
        cursor = con.execute(query)
        columns = [d[0] for d in cursor.description]
        return pd.DataFrame(cursor.fetchall(), columns=columns)
    except sqlite3.Error as e:
        raise VisualiserError(f"SQLite couldn't run this query: {e}") from None
    finally:
        con.close()


def table_columns(setup_sql, table_name):
    """The column names of one table in the dataset."""
    con = sqlite3.connect(":memory:")
    try:
        con.executescript(setup_sql)
        return [row[1] for row in con.execute(f"PRAGMA table_info({table_name})")]
    finally:
        con.close()


def labelled_columns(setup_sql, select):
    """For queries with a JOIN: every column of every table, labelled like c.customer,
    so two columns with the same name (one from each table) can't be confused."""
    tables = [select.args["from_"].this] + [j.this for j in select.args.get("joins") or []]
    columns = []
    for table in tables:
        if not isinstance(table, exp.Table):
            return [exp.Star()]  # e.g. a subquery: fall back to SELECT *
        prefix = table.alias_or_name
        for col in table_columns(setup_sql, table.name):
            columns.append(exp.alias_(exp.column(col, table=prefix), f"{prefix}.{col}", quoted=True))
    return columns


def strip(select, *keys):
    """A copy of the query with the given clauses removed."""
    q = select.copy()
    for key in keys:
        q.set(key, None)
    return q


def star(select, all_columns):
    """A copy of the query that shows every column."""
    q = select.copy()
    q.set("expressions", [c.copy() for c in all_columns])
    q.set("distinct", None)
    return q


def sql(node):
    return node.sql(dialect=DIALECT)


def status_case(condition):
    """CASE WHEN condition THEN 'kept' ELSE 'removed' END (NULL counts as removed, like real SQL)."""
    return exp.Case(ifs=[exp.If(this=condition.copy(), true=exp.Literal.string(KEPT))],
                    default=exp.Literal.string(REMOVED))


COMPARISONS = (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.EQ, exp.NEQ)


def text_vs_number_notes(condition, table):
    """Warn when a text column is compared with a number (SQLite says any text > any number)."""
    notes = []
    for comp in condition.find_all(*COMPARISONS):
        sides = [comp.this, comp.expression]
        cols = [x for x in sides if isinstance(x, exp.Column)]
        nums = [x for x in sides if isinstance(x, exp.Literal) and not x.is_string]
        if len(cols) == 1 and len(nums) == 1:
            col = cols[0].name
            match = [c for c in table.columns if c == col or str(c).endswith("." + col)]
            if match and table[match[0]].dropna().map(lambda v: isinstance(v, str)).all() and len(table[match[0]].dropna()):
                notes.append(
                    f"`{col}` holds text (like '{table[match[0]].dropna().iloc[0]}'), but it's compared with the number "
                    f"{nums[0].sql()}. SQLite treats any text as bigger than any number, so this comparison "
                    f"doesn't mean what it looks like. Most other databases would give an error here.")
    return notes


def ungrouped_column_notes(select, table):
    """Warn when SELECT mixes an aggregate with a column that isn't grouped (SQLite picks an arbitrary row)."""
    a = select.args
    if not any(e.find(exp.AggFunc) for e in a["expressions"]):
        return []
    grouped = {sql(k) for k in (a["group"].expressions if a.get("group") else [])}
    grouped_names = {k.split(".")[-1] for k in grouped}
    notes = []
    for e in a["expressions"]:
        if e.find(exp.AggFunc):
            continue
        for col in e.find_all(exp.Column):
            if sql(col) not in grouped and col.name not in grouped_names:
                where = "GROUP BY" if a.get("group") else "a GROUP BY (there isn't one)"
                example = f" (here '{table.iloc[0][col.name]}')" if col.name in table.columns and len(table) else ""
                notes.append(
                    f"`{sql(col)}` isn't in {where} and isn't inside an aggregate like COUNT or SUM. "
                    f"All the rows in a group are squashed into one, so which {col.name} should be shown? "
                    f"SQLite just picks one from an arbitrary row{example}. Most databases, like PostgreSQL, reject this query.")
    return notes


def build_steps(setup_sql, query):
    """Return the list of Steps for a SELECT query."""
    select = parse_select(query)
    a = select.args
    steps = []
    everything_after_from = ("where", "group", "having", "order", "limit")

    # A very common mistake, and the reason this app exists: an aggregate inside WHERE.
    if a.get("where") and a["where"].find(exp.AggFunc):
        agg = sql(a["where"].find(exp.AggFunc))
        raise VisualiserError(
            f"This query uses {agg} inside WHERE, so SQLite rejects it. WHERE runs before GROUP BY, "
            f"so when WHERE checks each row, there are no groups yet and nothing for {agg} to count. "
            f"To filter on {agg} per group, use GROUP BY with HAVING instead.")

    # Run the student's full query first, so any error is reported on THEIR query, not ours.
    run(setup_sql, query)

    all_columns = labelled_columns(setup_sql, select) if a.get("joins") else [exp.Star()]

    # 1. FROM / JOIN
    from_sql = sql(a["from_"])
    join_sql = " ".join(sql(j) for j in (a.get("joins") or []))
    q_from = star(strip(select, *everything_after_from), all_columns)
    if a.get("joins"):
        explanation = ("SQL starts by building one combined table from the tables in FROM and JOIN. "
                       "For an INNER JOIN, only rows that match in both tables are kept.")
        title = "Combine the tables"
    else:
        explanation = "SQL starts with every row of the table named in FROM."
        title = "Start with the table"
    steps.append(Step("FROM", title, explanation, f"{from_sql} {join_sql}".strip(), run(setup_sql, sql(q_from))))

    # 2. WHERE: show every row with a kept/removed marker
    if a.get("where"):
        condition = a["where"].this
        q = strip(select, *everything_after_from)
        q.set("expressions", [c.copy() for c in all_columns] + [exp.alias_(status_case(condition), "WHERE result", quoted=True)])
        steps.append(Step(
            "WHERE", "Filter individual rows",
            "WHERE checks each row on its own, before any grouping. Rows where the condition isn't true are removed. "
            "Groups don't exist yet, so WHERE can't use COUNT, SUM or other aggregates.",
            sql(a["where"]), table := run(setup_sql, sql(q)), "WHERE result",
            notes=text_vs_number_notes(condition, table)))

    group = a.get("group")
    # 3. GROUP BY: show the remaining rows sorted into their groups
    if group:
        keys = group.expressions
        label = keys[0].copy() if len(keys) == 1 else exp.Concat(
            expressions=[part for i, k in enumerate(keys) for part in ([k.copy()] if i == 0 else [exp.Literal.string(" | "), k.copy()])])
        q = strip(select, "group", "having", "order", "limit")
        q.set("expressions", [exp.alias_(label, "group", quoted=True)] + [c.copy() for c in all_columns])
        q.set("distinct", None)
        q.set("order", exp.Order(expressions=[exp.Ordered(this=k.copy()) for k in keys]))
        table = run(setup_sql, sql(q))
        n_groups = table["group"].nunique(dropna=False) if len(table) else 0
        steps.append(Step(
            "GROUP BY", "Sort rows into groups",
            f"GROUP BY puts rows with the same {', '.join(sql(k) for k in keys)} together. "
            f"These {len(table)} rows form {n_groups} group(s). From here on, each group becomes one row.",
            sql(group), table))

    # 4. HAVING: one row per group, with the aggregates HAVING uses and a kept/removed marker
    if a.get("having"):
        condition = a["having"].this
        aggregates = []
        for agg in condition.find_all(exp.AggFunc):
            if sql(agg) not in [sql(x) for x in aggregates]:
                aggregates.append(agg)
        columns = [k.copy() for k in group.expressions] if group else []
        columns += [exp.alias_(agg.copy(), sql(agg), quoted=True) for agg in aggregates]
        columns.append(exp.alias_(status_case(condition), "HAVING result", quoted=True))
        q = strip(select, "having", "order", "limit")
        q.set("expressions", columns)
        q.set("distinct", None)
        if group:
            explanation = ("HAVING runs after grouping, so it can use aggregates like COUNT on each group. "
                           "Groups where the condition isn't true are removed.")
        else:
            explanation = ("There's no GROUP BY, so the whole table counts as ONE group. HAVING checks that single "
                           "group: it either keeps everything or removes everything.")
        steps.append(Step(
            "HAVING", "Filter whole groups", explanation,
            sql(a["having"]), table := run(setup_sql, sql(q)), "HAVING result",
            notes=text_vs_number_notes(condition, table)))

    # 5. SELECT: choose (and calculate) the output columns
    q_select = strip(select, "order", "limit")
    has_aggregate = any(e.find(exp.AggFunc) for e in a["expressions"])
    if group:
        explanation = "Only now does SELECT run: it picks the columns to show and calculates aggregates for each group."
    elif has_aggregate:
        explanation = ("Only now does SELECT run. There's no GROUP BY, so aggregates like COUNT treat all remaining "
                       "rows as one group, giving a single row.")
    else:
        explanation = "Only now does SELECT run: it picks which columns to show for each remaining row."
    if a.get("distinct"):
        explanation += " DISTINCT then removes duplicate rows."
    select_list = ", ".join(sql(e) for e in a["expressions"])
    table = run(setup_sql, sql(q_select))
    steps.append(Step("SELECT", "Choose the columns", explanation,
                      f"SELECT {'DISTINCT ' if a.get('distinct') else ''}{select_list}", table,
                      notes=ungrouped_column_notes(select, table)))

    # 6. ORDER BY
    if a.get("order"):
        steps.append(Step(
            "ORDER BY", "Sort the result",
            "ORDER BY sorts the finished rows. DESC means largest first; ASC (the default) means smallest first. "
            "It runs after SELECT, which is why it can use a column alias like total.",
            sql(a["order"]), run(setup_sql, sql(strip(select, "limit")))))

    # 7. LIMIT
    if a.get("limit"):
        steps.append(Step(
            "LIMIT", "Keep only the first rows",
            "LIMIT runs last of all: it keeps only the first rows of the already sorted result.",
            sql(a["limit"]), run(setup_sql, sql(select))))

    return steps


def written_order(query):
    """The clauses in the order they appear in the query, e.g. ['SELECT', 'FROM', 'WHERE']."""
    select = parse_select(query)
    order = ["SELECT", "FROM"]
    for key, name in [("where", "WHERE"), ("group", "GROUP BY"), ("having", "HAVING"), ("order", "ORDER BY"), ("limit", "LIMIT")]:
        if select.args.get(key):
            order.append(name)
    return order
