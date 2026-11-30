# Generated from HBDSQuery.g4 by ANTLR 4.13.2
from antlr4 import *
if "." in __name__:
    from .HBDSQueryParser import HBDSQueryParser
else:
    from HBDSQueryParser import HBDSQueryParser

# This class defines a complete generic visitor for a parse tree produced by HBDSQueryParser.

class HBDSQueryVisitor(ParseTreeVisitor):

    # Visit a parse tree produced by HBDSQueryParser#request.
    def visitRequest(self, ctx:HBDSQueryParser.RequestContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#queryStatement.
    def visitQueryStatement(self, ctx:HBDSQueryParser.QueryStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#reportStatement.
    def visitReportStatement(self, ctx:HBDSQueryParser.ReportStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#pathStatement.
    def visitPathStatement(self, ctx:HBDSQueryParser.PathStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#bindStatement.
    def visitBindStatement(self, ctx:HBDSQueryParser.BindStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#createStatement.
    def visitCreateStatement(self, ctx:HBDSQueryParser.CreateStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#updateStatement.
    def visitUpdateStatement(self, ctx:HBDSQueryParser.UpdateStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#deleteStatement.
    def visitDeleteStatement(self, ctx:HBDSQueryParser.DeleteStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#includeStatement.
    def visitIncludeStatement(self, ctx:HBDSQueryParser.IncludeStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#excludeStatement.
    def visitExcludeStatement(self, ctx:HBDSQueryParser.ExcludeStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#associateStatement.
    def visitAssociateStatement(self, ctx:HBDSQueryParser.AssociateStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#associateObjectsStatement.
    def visitAssociateObjectsStatement(self, ctx:HBDSQueryParser.AssociateObjectsStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#dissociateStatement.
    def visitDissociateStatement(self, ctx:HBDSQueryParser.DissociateStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#report.
    def visitReport(self, ctx:HBDSQueryParser.ReportContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#projection.
    def visitProjection(self, ctx:HBDSQueryParser.ProjectionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#rowSource.
    def visitRowSource(self, ctx:HBDSQueryParser.RowSourceContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#sortKey.
    def visitSortKey(self, ctx:HBDSQueryParser.SortKeyContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#measure.
    def visitMeasure(self, ctx:HBDSQueryParser.MeasureContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#rowBinding.
    def visitRowBinding(self, ctx:HBDSQueryParser.RowBindingContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#rowLiteral.
    def visitRowLiteral(self, ctx:HBDSQueryParser.RowLiteralContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#declaredValue.
    def visitDeclaredValue(self, ctx:HBDSQueryParser.DeclaredValueContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#displayLabel.
    def visitDisplayLabel(self, ctx:HBDSQueryParser.DisplayLabelContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#calendarDays.
    def visitCalendarDays(self, ctx:HBDSQueryParser.CalendarDaysContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#predicate.
    def visitPredicate(self, ctx:HBDSQueryParser.PredicateContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#conjunction.
    def visitConjunction(self, ctx:HBDSQueryParser.ConjunctionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#predicateTerm.
    def visitPredicateTerm(self, ctx:HBDSQueryParser.PredicateTermContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#comparison.
    def visitComparison(self, ctx:HBDSQueryParser.ComparisonContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#shortestPath.
    def visitShortestPath(self, ctx:HBDSQueryParser.ShortestPathContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#typedCreation.
    def visitTypedCreation(self, ctx:HBDSQueryParser.TypedCreationContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#shortCreation.
    def visitShortCreation(self, ctx:HBDSQueryParser.ShortCreationContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#target.
    def visitTarget(self, ctx:HBDSQueryParser.TargetContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#memberKind.
    def visitMemberKind(self, ctx:HBDSQueryParser.MemberKindContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#fields.
    def visitFields(self, ctx:HBDSQueryParser.FieldsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#assignment.
    def visitAssignment(self, ctx:HBDSQueryParser.AssignmentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#fieldName.
    def visitFieldName(self, ctx:HBDSQueryParser.FieldNameContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#dataValue.
    def visitDataValue(self, ctx:HBDSQueryParser.DataValueContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#arrayValue.
    def visitArrayValue(self, ctx:HBDSQueryParser.ArrayValueContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#recordValue.
    def visitRecordValue(self, ctx:HBDSQueryParser.RecordValueContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#entry.
    def visitEntry(self, ctx:HBDSQueryParser.EntryContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#entityKind.
    def visitEntityKind(self, ctx:HBDSQueryParser.EntityKindContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#resultType.
    def visitResultType(self, ctx:HBDSQueryParser.ResultTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#expression.
    def visitExpression(self, ctx:HBDSQueryParser.ExpressionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#intersection.
    def visitIntersection(self, ctx:HBDSQueryParser.IntersectionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#chain.
    def visitChain(self, ctx:HBDSQueryParser.ChainContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#step.
    def visitStep(self, ctx:HBDSQueryParser.StepContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#operation.
    def visitOperation(self, ctx:HBDSQueryParser.OperationContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#namedArgument.
    def visitNamedArgument(self, ctx:HBDSQueryParser.NamedArgumentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#wildcardArgument.
    def visitWildcardArgument(self, ctx:HBDSQueryParser.WildcardArgumentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#selectionArgument.
    def visitSelectionArgument(self, ctx:HBDSQueryParser.SelectionArgumentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#scalarArgument.
    def visitScalarArgument(self, ctx:HBDSQueryParser.ScalarArgumentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#structuredArgument.
    def visitStructuredArgument(self, ctx:HBDSQueryParser.StructuredArgumentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#namedSelection.
    def visitNamedSelection(self, ctx:HBDSQueryParser.NamedSelectionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#referenceSelection.
    def visitReferenceSelection(self, ctx:HBDSQueryParser.ReferenceSelectionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#allSelection.
    def visitAllSelection(self, ctx:HBDSQueryParser.AllSelectionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#emptySelection.
    def visitEmptySelection(self, ctx:HBDSQueryParser.EmptySelectionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#boundSelection.
    def visitBoundSelection(self, ctx:HBDSQueryParser.BoundSelectionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#groupedSelection.
    def visitGroupedSelection(self, ctx:HBDSQueryParser.GroupedSelectionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#reference.
    def visitReference(self, ctx:HBDSQueryParser.ReferenceContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#designation.
    def visitDesignation(self, ctx:HBDSQueryParser.DesignationContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#hyperclassEndpoint.
    def visitHyperclassEndpoint(self, ctx:HBDSQueryParser.HyperclassEndpointContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#classOrObjectEndpoint.
    def visitClassOrObjectEndpoint(self, ctx:HBDSQueryParser.ClassOrObjectEndpointContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#literal.
    def visitLiteral(self, ctx:HBDSQueryParser.LiteralContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#atom.
    def visitAtom(self, ctx:HBDSQueryParser.AtomContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by HBDSQueryParser#word.
    def visitWord(self, ctx:HBDSQueryParser.WordContext):
        return self.visitChildren(ctx)



del HBDSQueryParser