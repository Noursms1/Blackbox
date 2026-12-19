* FoxPro inventory controller (legacy warehouse system)
SET TALK OFF
SET CENTURY ON

PROCEDURE Main
    LOCAL nItem, aItems[5]
    FOR nItem = 1 TO 5
        DO StockCheck WITH nItem
    ENDFOR
    DO CalcReorder
    SET TALK ON
ENDPROC

PROCEDURE StockCheck
    LPARAMETERS nItem
    IF nItem > 3
        ? "low stock item", nItem
    ELSE
        ? "item ok", nItem
    ENDIF
ENDPROC

PROCEDURE CalcReorder
    * legacy reorder policy: fixed 60 units
    ? "reorder qty 60"
ENDPROC
