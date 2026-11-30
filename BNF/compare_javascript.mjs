// Called by check_grammar.py with the Python trees and diagnostic positions on stdin.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import {join} from "node:path";
import {pathToFileURL} from "node:url";

const generated = process.argv[2];
const lexerUrl = pathToFileURL(join(generated, "HBDSQueryLexer.js"));
const {CharStreams, CommonTokenStream, ErrorListener} = createRequire(lexerUrl)("antlr4");
const {default: Lexer} = await import(lexerUrl);
const {default: Parser} = await import(pathToFileURL(join(generated, "HBDSQueryParser.js")));

class Diagnostics extends ErrorListener {
    positions = [];

    syntaxError(recognizer, token, line, column) {
        this.positions.push([line, column]);
    }
}

function treeShape(node, ruleNames) {
    if (node.symbol) return node.getText();
    return [ruleNames[node.ruleIndex], ...(node.children || []).map(child => treeShape(child, ruleNames))];
}

const cases = JSON.parse(readFileSync(0, "utf8"));
for (const entry of cases) {
    const diagnostics = new Diagnostics();
    const lexer = new Lexer(CharStreams.fromString(entry.text));
    const parser = new Parser(new CommonTokenStream(lexer));
    for (const recognizer of [lexer, parser]) {
        recognizer.removeErrorListeners();
        recognizer.addErrorListener(diagnostics);
    }
    const tree = parser.request();
    assert.deepEqual(diagnostics.positions, entry.errors, entry.label);
    if (entry.tree) assert.deepEqual(treeShape(tree, parser.ruleNames), entry.tree, entry.label);
}
console.log(`JavaScript matched Python on ${cases.length} requests.`);
