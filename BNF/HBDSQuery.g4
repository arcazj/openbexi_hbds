grammar HBDSQuery;

options { caseInsensitive = true; }

// The selected HBDS structure and revision are supplied by the caller.
request
    : (statement SEMI)+ EOF
    ;

statement
    : QUERY expression                                    # queryStatement
    | QUERY report                                        # reportStatement
    | QUERY shortestPath                                  # pathStatement
    | BIND VAR AS resultType ASSIGN expression             # bindStatement
    | CREATE creation (AS VAR)?                            # createStatement
    | UPDATE entityKind target SET fields                  # updateStatement
    | DELETE entityKind target                             # deleteStatement
    | INCLUDE member=target INTO container=target          # includeStatement
    | EXCLUDE member=target OUTOF container=target         # excludeStatement
    | ASSOC target WITH target (OBJECTS WITH memberKind)?  # associateStatement
    | ASSOC OBJECTS OF target WITH memberKind              # associateObjectsStatement
    | DISSOC target FROM (target | ALL)                    # dissociateStatement
    ;

// Each FROM source may use bindings introduced by a preceding source.
report
    : SELECT DISTINCT? projection (COMMA projection)*
      FROM rowSource (COMMA rowSource)*
      (WHERE rowFilter=predicate)?
      (GROUP BY scalarValue (COMMA scalarValue)*)?
      (HAVING groupFilter=predicate)?
      (ORDER BY sortKey (COMMA sortKey)*)?
      (LIMIT UINT)?
    ;

projection
    : measure (AS fieldName)?
    ;

rowSource
    : expression AS VAR
    ;

sortKey
    : fieldName (ASC | DESC)?
    ;

measure
    : scalarValue
    | COUNT LPAREN (STAR | DISTINCT? scalarValue) RPAREN
    | (SUM | MEDIAN) LPAREN scalarValue RPAREN
    ;

// Quoted strings in row expressions are literal values. $object."attribute"
// reads its effective value. A bare $object retains its typed identity.
scalarValue
    : VAR (DOT attribute=TEXT)?                            # rowBinding
    | literal                                              # rowLiteral
    | VALUE LPAREN VAR COMMA target RPAREN                 # declaredValue
    | LABEL LPAREN scalarValue RPAREN                      # displayLabel
    | DAYS_BETWEEN LPAREN scalarValue COMMA scalarValue RPAREN # calendarDays
    ;

predicate
    : conjunction (OR conjunction)*
    ;

conjunction
    : predicateTerm (AND predicateTerm)*
    ;

predicateTerm
    : NOT predicateTerm
    | LPAREN predicate RPAREN
    | measure (comparison measure | BETWEEN measure AND measure | IS NOT? (NULL | MISSING))
    ;

comparison
    : EQUAL | NE | LT | LE | GT | GE
    ;

// One minimum-hop route over realized object links in the active snapshot.
shortestPath
    : SHORTEST PATH FROM startObject=target TO endObject=target
      (VIA target (COMMA target)*)?
      (DIRECTION (OUTGOING | INCOMING | EITHER))?
      (MAX HOPS UINT)?
    ;

creation
    : entityKind (designation (SET fields)? | SET fields)  # typedCreation
    | TEXT (DOT TEXT | TEXT TEXT | LBRACK TEXT RBRACK)?    # shortCreation
    ;

// Edit exactly one existing identity. The binder also checks a variable's cardinality.
target
    : designation | reference | VAR
    ;

memberKind
    : CLASSES | HYPERCLASSES
    ;

fields
    : assignment (COMMA assignment)*
    ;

assignment
    : fieldName EQUAL dataValue
    ;

fieldName
    : word | TEXT
    ;

dataValue
    : literal | reference | VAR | collectionValue
    ;

collectionValue
    : LBRACK (dataValue (COMMA dataValue)*)? RBRACK        # arrayValue
    | LBRACE (entry (COMMA entry)*)? RBRACE                # recordValue
    ;

entry
    : fieldName COLON dataValue
    ;

// The 18 TADs and four additional stored entity kinds in hbds_typed_graph.py.
entityKind
    : TAD_KIND | EXTRA_KIND | SET
    ;

resultType
    : LIST LT word GT
    | VALUES
    | SCALAR
    ;

// Fold operators at the same level from left to right.
expression
    : intersection ((UNION | EXCEPT) intersection)*
    ;

intersection
    : chain (INTER chain)*
    ;

chain
    : primary step*
    ;

step
    : APOSTROPHE operation (LPAREN argument (COMMA argument)* RPAREN)?
    ;

operation
    : word (DOT word)?
    ;

argument
    : word EQUAL dataValue                                # namedArgument
    | STAR                                                # wildcardArgument
    | expression                                          # selectionArgument
    | atom                                                # scalarArgument
    | collectionValue                                     # structuredArgument
    ;

primary
    : designation                                         # namedSelection
    | reference                                           # referenceSelection
    | ALL LPAREN kind=word RPAREN                         # allSelection
    | EMPTY LPAREN kind=word RPAREN                       # emptySelection
    | VAR                                                 # boundSelection
    | LPAREN expression RPAREN                            # groupedSelection
    ;

reference
    : lookup=(REF | NAMED) LPAREN kind=word COMMA key=TEXT RPAREN
    ;

// A link designation carries both endpoints. The binder checks their TAD kinds.
designation
    : origin=endpoint (DOT attribute=TEXT | relation=TEXT destination=endpoint)?
    ;

endpoint
    : HYPER name=TEXT                                     # hyperclassEndpoint
    | name=TEXT (LBRACK owner=TEXT RBRACK)?               # classOrObjectEndpoint
    ;

literal
    : TEXT
    | atom
    ;

atom
    : UINT | NUMBER | TRUE | FALSE | NULL | COLON word
    ;

// A word after an apostrophe, in a kind slot, or before '=' is resolved by
// context. A new catalog operation can even share a spelling with a keyword.
word
    : NAME | QUERY | BIND | AS | LIST | VALUES | SCALAR | UNION | EXCEPT
    | INTER | HYPER | REF | NAMED | ALL | EMPTY | TRUE | FALSE | NULL
    | CREATE | UPDATE | DELETE | ASSOC | DISSOC | WITH | FROM | OBJECTS
    | OF | CLASSES | HYPERCLASSES | INCLUDE | EXCLUDE | INTO | OUTOF | entityKind
    | SELECT | DISTINCT | WHERE | GROUP | BY | HAVING | ORDER | ASC | DESC | LIMIT
    | COUNT | SUM | MEDIAN | VALUE | LABEL | DAYS_BETWEEN | OR | AND | NOT | BETWEEN | IS | MISSING
    | SHORTEST | PATH | TO | VIA | DIRECTION | OUTGOING | INCOMING | EITHER | MAX | HOPS
    ;

QUERY      : 'QUERY';
BIND       : 'BIND';
AS         : 'AS';
LIST       : 'LIST';
VALUES     : 'VALUES';
SCALAR     : 'SCALAR';
UNION      : 'UNION';
EXCEPT     : 'EXCEPT';
INTER      : 'INTER';
HYPER      : 'HYPER';
REF        : 'REF';
NAMED      : 'NAMED';
ALL        : 'ALL';
EMPTY      : 'EMPTY';
TRUE       : 'TRUE';
FALSE      : 'FALSE';
NULL       : 'NULL';
CREATE     : 'CREATE';
UPDATE     : 'UPDATE';
DELETE     : 'DELETE';
SET        : 'SET';
ASSOC      : 'ASSOC';
DISSOC     : 'DISSOC';
WITH       : 'WITH';
FROM       : 'FROM';
OBJECTS    : 'OBJECTS';
OF         : 'OF';
CLASSES    : 'CLASSES';
HYPERCLASSES : 'HYPERCLASSES';
INCLUDE    : 'INCLUDE';
EXCLUDE    : 'EXCLUDE';
INTO       : 'INTO';
OUTOF      : 'OUTOF';
SELECT     : 'SELECT';
DISTINCT   : 'DISTINCT';
WHERE      : 'WHERE';
GROUP      : 'GROUP';
BY         : 'BY';
HAVING     : 'HAVING';
ORDER      : 'ORDER';
ASC        : 'ASC';
DESC       : 'DESC';
LIMIT      : 'LIMIT';
COUNT      : 'COUNT';
SUM        : 'SUM';
MEDIAN     : 'MEDIAN';
VALUE      : 'VALUE';
LABEL      : 'LABEL';
DAYS_BETWEEN : 'DAYS_BETWEEN';
OR         : 'OR';
AND        : 'AND';
NOT        : 'NOT';
BETWEEN    : 'BETWEEN';
IS         : 'IS';
MISSING    : 'MISSING';
SHORTEST   : 'SHORTEST';
PATH       : 'PATH';
TO         : 'TO';
VIA        : 'VIA';
DIRECTION  : 'DIRECTION';
OUTGOING   : 'OUTGOING';
INCOMING   : 'INCOMING';
EITHER     : 'EITHER';
MAX        : 'MAX';
HOPS       : 'HOPS';

TAD_KIND
    : 'CLASS' | 'CLASSATTRIBUTE' | 'CLASSLINK' | 'OBJECT' | 'OBJECTATTRIBUTE' | 'OBJECTLINK'
    | 'HYPERCLASS' | 'HYPERATTRIBUTE' | 'HYPERLINK'
    | 'CLASSEMBRYON' | 'ATTRIBUTEEMBRYON' | 'LINKEMBRYON'
    | 'HYPERCLASSEMBRYON' | 'HYPERATTRIBUTEEMBRYON' | 'HYPERLINKEMBRYON'
    | 'PROTOTYPE' | 'STRUCTURE' | 'OSTRUCTURE'
    ;
EXTRA_KIND : 'MIXEDLINK' | 'RELATION' | 'PROPERTY';

ASSIGN     : ':=';
COLON      : ':';
APOSTROPHE : '\'';
SEMI       : ';';
DOT        : '.';
COMMA      : ',';
EQUAL      : '=';
STAR       : '*';
LPAREN     : '(';
RPAREN     : ')';
LBRACK     : '[';
RBRACK     : ']';
LBRACE     : '{';
RBRACE     : '}';
NE         : '!=';
LE         : '<=';
GE         : '>=';
LT         : '<';
GT         : '>';

VAR        : '$' ID_START ID_CONTINUE*;
NAME       : ID_START ID_CONTINUE*;
UINT       : UNSIGNED_INTEGER;
NUMBER     : '-'? (UNSIGNED_INTEGER ('.' DIGIT+)? | '.' DIGIT+) ('E' [+-]? DIGIT+)?;
TEXT       : '"' ('""' | ~["\r\n])* '"';

fragment ID_START    : [A-Z_];
fragment ID_CONTINUE : ID_START | DIGIT;
fragment DIGIT       : [0-9];
fragment UNSIGNED_INTEGER : '0' | [1-9] DIGIT*;

LINE_COMMENT : '--' ~[\r\n]* -> skip;
WHITESPACE   : [ \t\r\n]+ -> skip;
// Make unrecognized input visible to the parser, including at the end of a query.
INVALID_CHAR : .;
