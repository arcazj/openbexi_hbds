# HBDS reports and shortest paths

`QUERY SELECT` builds a table from HBDS selections and functor chains. `QUERY SHORTEST PATH` returns an ordered route between two objects. Execute both OpenBEXI extensions through the Python service, CLI or HTTP. [HBDServlet guide](HBDServlet.md)

## Answers for Hyperclass Mail Carrier With Links

The [worked query packet](examples/mail_reports.hbq) contains these seven statements in order. The expected answers below come from the saved model's object attributes, link declarations and realized object links.

| Question | Expected answer |
| --- | --- |
| Who received at least two normal-priority letters above 0.12 kg during January–March 2026? | 13 people. Twelve received two qualifying letters each and one received three. |
| Which letters took more than three calendar days to arrive? | 35 letters took four days. TR-L006 is one. A letter without a receipt date has no elapsed delivery time. |
| Who both dispatched and received the same letter? | Zero people in the saved population. The query follows the dispatch assignment back to its holder and the receipt forward to its recipient for each individual letter. |
| Who received the greatest total letter weight over all dates? | Leo Grant (0.55 kg), Ronan Kelly (0.54 kg), Hana Sato, Ines Rocha and Louise Perrin (0.39 kg each). Lucia Costa also totals 0.39 kg. The specified name order puts her sixth. |
| What are the tracking code, recipient name and date for each receipt? | 153 rows for 144 received letters. Nine letters have two distinct recipient links. Binding the receipt itself preserves both occurrences. |
| What is a shortest route between TR-L052 and TR-L151 using receipt links? | Two hops through Arjun Rao. The first follows `receives` forward and the second follows a different `receives` link backward. |
| What is the median weight of all letters? | 0.105 kg across 180 letters. |

**Whose surname starts with J, and who has never received a non-fragile or uninsured package?** The saved Mail model returns **Malik Johnson**, who has no package receipts. The query combines packages marked `Fragile = FALSE` with packages whose insurance amount is zero, follows their receipt links, and subtracts those recipients from all people. Someone who has received only fragile, insured packages also qualifies. [Runnable exclusion query](examples/mail_package_exclusions.hbq)

## Bind, filter and group

- **Bind a row.** Each comma-separated `FROM selection AS $variable` expands once for every row to its left. Sources can use earlier bindings or request-level `BIND` selections. Each member of a selection contributes one row in that context. Reject forward references, repeated binding names and scalar sources. A source with no matches contributes zero rows.
- **Read an attribute.** `$letter."Weight"` reads the value of the effective declaration on that letter, including inherited values. If several declarations share a name, qualify the owner with `VALUE($letter, HYPER "Mail"."Weight")` or supply its declaration through `REF`. An unassigned effective attribute is missing. A stored null is a separate value state. An unknown or ambiguous declaration is a binding error.
- **Apply a predicate.** Compare compatible scalar values with `=`, `!=`, `<`, `<=`, `>` and `>=`. References support equality by typed identity, including orientation for link views. Range endpoints in `BETWEEN` are inclusive. `NOT` binds before `AND`, then `OR`. Comparisons involving a null or missing value produce unknown. Use three-valued Boolean logic and retain only true rows. `IS NULL` and `IS MISSING` test the two states independently.
- **Compare dates.** `DAYS_BETWEEN(start, end)` subtracts the start calendar date from the end calendar date. Both operands use real ISO dates in `YYYY-MM-DD` form. Reversed dates yield a negative day count. Null or missing operands propagate unknown in a comparison. An invalid date is a value error. The fixed-width ISO dates stored on Mail also support chronological range comparisons.
- **Group by identity.** `GROUP BY $person` forms one group per person ID, even when two people share a display name. `COUNT(*)` counts rows. `COUNT(value)` counts assigned non-null values and `COUNT(DISTINCT $letter)` counts distinct letter IDs. `SUM` preserves repeated contributions from distinct rows. `MEDIAN` orders numeric values and averages the two middle values for an even count. Numeric aggregates skip missing and null values and require compatible domains and units. The median requires ordered real values.
- **Filter a group.** `WHERE` runs before aggregation. `HAVING` tests each completed group and can repeat a projected aggregate. Global aggregation over an empty input yields one row with a count of zero and null for sum or median. Grouped empty input yields zero rows. Reject aggregates in `WHERE`, nested aggregates, and projections that depend on ungrouped bindings in an aggregate report.
- **Return rows.** Use `AS` to name a column. By default a bare binding uses its variable name without `$`, an attribute uses its field name, and a computed expression uses its expression text. Aliases must produce unique column names. `LABEL($person)` returns display text while `$person` retains the identity used for highlighting. Apply `SELECT DISTINCT` to complete projected rows, then `ORDER BY` projected column names, then `LIMIT`. Numeric sort uses numeric values. A TAD sort key uses typed identity. Null and missing keys sort after known values. For reproducible top-five membership, include an explicit tie-breaker such as recipient name followed by identity.

For total weight per person, traversing a letter to the set of its recipient objects contributes that letter once per recipient. For receipt evidence, bind the object link before following `OFIN`. Two parallel receipts then retain distinct link IDs even when their endpoint labels match.

## Find a shortest path

```text
QUERY SHORTEST PATH FROM "TR-L052"["Letter"] TO "TR-L151"["Letter"]
VIA HYPER "Mail" "receives" "Person" DIRECTION EITHER MAX HOPS 4;
```

Resolve each endpoint to exactly one object in the selected revision. Omit `VIA` to follow any realized object link. Supply a comma-separated list to follow any of those relationship declarations. A typed reference or a qualified declaration disambiguates equal names. The default direction is `OUTGOING`. `INCOMING` traverses against stored direction and `EITHER` permits either direction at each hop.

Minimize the number of links. Return ordered object identities and the identity and traversal direction of each link. Among equally short routes, choose the first by lexicographic sequence of link ID, traversal direction and next object ID. A breadth-first search with neighbors ordered on those keys implements this rule and terminates on cycles. An object reaches itself in zero hops. Distinct endpoints with no qualifying route yield an empty result. `MAX HOPS n` restricts the search to routes of at most `n` links. A resource limit or unavailable instance data must produce an explicit error so it can be distinguished from a completed search.
