"""The three families, with their negatives.

Each family is reported only when the source, the operation and the result are
all on the path. A bare `&`, `/` or `ROUND` is not a finding, so every family
here has a negative test beside its positive one.
"""

from __future__ import annotations

from blackbox.families import (
    rounding_before_calculation,
    sql_construction,
    unguarded_division,
)

ASP = """<%
Dim sqlText, customerCode
customerCode = Request.QueryString("customer")
sqlText = "SELECT * FROM Sales WHERE CustomerCode = '" & customerCode & "'"
Set rs = ExecuteQuery(sqlText)
%>
"""

ASP_PARAMETERISED = """<%
Dim cmd
Set cmd = Server.CreateObject("ADODB.Command")
cmd.CommandText = "SELECT * FROM Sales WHERE CustomerCode = ?"
cmd.Parameters.Append cmd.CreateParameter("c", 200, 1, 50, Request.QueryString("customer"))
%>
"""

ASP_OUTPUT_ONLY = """<%
Response.Write "<p>Gross profit: " & CStr(profit) & "</p>"
%>
"""

VB6_RETURNED = """Attribute VB_Name = "modFilter"
Option Explicit
Public Function BuildCustomerFilter(ByVal CustomerCode As String) As String
    BuildCustomerFilter = "CustomerCode = '" & CustomerCode & "'"
End Function
"""

VB6_STATIC = """Attribute VB_Name = "modSafe"
Option Explicit
Public Sub Save()
    ExecuteSQL("INSERT INTO StockMoves(ProductID) VALUES(1)")
End Sub
"""

DIVISION = """<%
Dim revenue, profit, margin
margin = (profit / revenue) * 100
%>
"""

DIVISION_GUARDED = """<%
Dim revenue, profit, margin
If revenue <> 0 Then
    margin = (profit / revenue) * 100
End If
%>
"""

DIVISION_COBOL = """       COMPUTE WS-PROFIT = WS-REVENUE - WS-COGS
           IF WS-REVENUE NOT = ZERO
               COMPUTE WS-MARGIN =
                   (WS-PROFIT / WS-REVENUE) * 100
           END-IF
"""

DIVISION_LITERAL = """<%
Dim profit, margin
margin = (profit / 100) * 100
%>
"""

ROUNDING = """lnRevenue = ROUND(lnQty * lnPrice, 2)
lnProfit = lnRevenue - lnCOGS
"""

ROUNDING_OUTPUT_ONLY = """lnRevenue = ROUND(lnQty * lnPrice, 2)
? "Revenue:", lnRevenue
"""


def test_sql_from_a_request_value_reaching_a_query_call():
    findings = sql_construction("sales.asp", "Classic ASP", ASP)
    assert len(findings) == 1
    finding = findings[0]
    assert finding["line"] == 4
    roles = [item["role"] for item in finding["trace"]]
    assert roles == ["source", "statement", "query call"]
    assert finding["trace"][0]["line"] == 3
    assert finding["trace"][2]["line"] == 5
    assert "reaches a query call" in finding["claim"]
    assert finding["severity"] == "high"


def test_a_parameterised_statement_is_not_reported():
    assert sql_construction("safe.asp", "Classic ASP", ASP_PARAMETERISED) == []


def test_a_concatenation_without_a_statement_is_not_reported():
    assert sql_construction("out.asp", "Classic ASP", ASP_OUTPUT_ONLY) == []


def test_a_static_statement_is_not_reported():
    assert sql_construction("modSafe.bas", "Visual Basic 6 Module", VB6_STATIC) == []


def test_a_predicate_returned_from_a_parameter_is_reported_with_its_limit():
    findings = sql_construction("modFilter.bas", "Visual Basic 6 Module", VB6_RETURNED)
    assert len(findings) == 1
    finding = findings[0]
    # The parameter is the source and the return is the result; the query that
    # consumes the filter is outside this file, and the claim says so.
    assert "outside this file" in finding["claim"]
    assert finding["confidence"] == 0.6
    assert [item["role"] for item in finding["trace"]] == [
        "source",
        "statement",
        "returned to the caller",
    ]


def test_a_division_with_no_zero_check_is_reported_with_its_divisor():
    findings = unguarded_division("report.asp", "Classic ASP", DIVISION)
    assert len(findings) == 1
    assert findings[0]["line"] == 3
    assert "`revenue`" in findings[0]["claim"]


def test_a_guarded_division_is_not_reported():
    assert unguarded_division("report.asp", "Classic ASP", DIVISION_GUARDED) == []


def test_a_cobol_zero_check_is_not_reported():
    assert unguarded_division("INVOICE.CBL", "COBOL", DIVISION_COBOL) == []


def test_a_literal_divisor_is_not_reported():
    assert unguarded_division("report.asp", "Classic ASP", DIVISION_LITERAL) == []


def test_rounding_before_a_calculation_names_the_order():
    findings = rounding_before_calculation("INVOICE.PRG", "Visual FoxPro", ROUNDING)
    assert len(findings) == 1
    finding = findings[0]
    assert finding["line"] == 1
    assert [item["role"] for item in finding["trace"]] == [
        "rounding",
        "later calculation",
    ]
    assert finding["trace"][1]["line"] == 2
    assert "rounded value rather than the exact one" in finding["consequence"]


def test_rounding_that_is_only_displayed_is_not_reported():
    assert (
        rounding_before_calculation("INVOICE.PRG", "Visual FoxPro", ROUNDING_OUTPUT_ONLY)
        == []
    )
