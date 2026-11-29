# Functor qualification fixtures

These fixtures are synthetic, independently reasoned examples. They contain no
production observations, private identities, or credentials. They are separate
from the application's `test_models/` rendering scenarios.

- `structural.json`: homonymous classes and attributes; a legacy scalar attribute;
  directed parallel links, reverse relations, self-links, mixed endpoints; nested
  hyperclasses, a shared descendant, and an ordinary intermediate container.
- `expectations.json`: hand-specified identities and counts for all 21 implemented
  canonical operations, including multiple, singleton, empty, duplicate and
  omitted selections. The production evaluator never computes these expectations.
- `semantic.json`: a diamond of explicit hyperclass memberships, an ordinary
  superclass, a conflicting visual parent, hyperattributes and one realized
  hyperlink. Its effective semantic classifications deliberately differ from the
  direct classifications maintained by the separate object traversal index.
- `objects.json`: a many-to-many traversal example with parallel incoming paths,
  a homogeneous class relation and explicit direct hyperclass memberships.

Semantic basis: supplied HBDS chapter 10.1 PDF pp.31-36; chapter 10.2 pp.8-12,
27-29, 33, 49-50; chapter 10.4 pp.8-12. The PDFs remain local and are not copied
here. Exact operation citations are retained in `coverage/functors.json`.

Historical operations and engineering adapters are distinguished by the existing
support matrix and OpenAPI semantics document. In particular, structural ATT/HATT
return declarations; effective inherited attributes retain the original definition
ID through the semantic API. This does not implement IATT/ILINK correspondence.

Cases construct large/deep boundary inputs in memory rather than committing
megabyte fixtures. Temporary copies used for negative cases are never saved back
into these fixtures or user models.
