"""④ Duality 의 순수 함수 — DB · 서버 없이(2026-12-25)."""
import pytest

from app import duality
from app.sqlsafe import one_of


def _snap(orders, items):
    return {"DEMO_DV_ORDERS": {"pk": "ORDER_ID", "rows": orders}, "DEMO_DV_ORDER_ITEMS": {"pk": "ITEM_ID", "rows": items}}


ORDER = {"ORDER_ID": 1, "STATUS": "SHIPPED"}
ITEM = {"ITEM_ID": 11, "ORDER_ID": 1, "QUANTITY": 2}


def test_바뀐_컬럼만_updated_로_나온다():
    changes = duality.diff_snapshots(_snap([ORDER], [ITEM]), _snap([ORDER], [{**ITEM, "QUANTITY": 3}]))
    assert changes == [{"table": "DEMO_DV_ORDER_ITEMS", "pk": 11, "kind": "updated", "column": "QUANTITY", "before": 2, "after": 3}]


def test_달라진_것이_없으면_비어_있다():
    assert duality.diff_snapshots(_snap([ORDER], [ITEM]), _snap([ORDER], [ITEM])) == []


def test_생긴_행과_지워진_행():
    new = {"ITEM_ID": 12, "ORDER_ID": 1, "QUANTITY": None}
    changes = duality.diff_snapshots(_snap([ORDER], [ITEM]), _snap([ORDER], [new]))
    assert [(c["pk"], c["kind"]) for c in changes] == [(11, "deleted"), (12, "inserted")]
    assert changes[0]["before"] == "order_id=1, quantity=2" and changes[0]["after"] is None
    assert changes[1]["after"] == "order_id=1, quantity=NULL"


def test_문서_삭제는_두_테이블의_행이_모두_deleted():
    changes = duality.diff_snapshots(_snap([ORDER], [ITEM]), _snap([], []))
    assert [(c["table"], c["kind"]) for c in changes] == [("DEMO_DV_ORDERS", "deleted"), ("DEMO_DV_ORDER_ITEMS", "deleted")]


def test_view_name_은_목록만_받는다():
    assert one_of("orders_dv", duality.DUALITY_VIEW_DDLS) == "ORDERS_DV"
    for bad in ("USER_TABLES", "orders_dv; DROP TABLE x", ""):
        with pytest.raises(ValueError):
            one_of(bad, duality.DUALITY_VIEW_DDLS)


def test_문서_ID_는_숫자만():
    assert duality.parse_doc_id(" 900 ") == 900
    for bad in ("", "abc", "1 OR 1=1", "-1", None):
        with pytest.raises(ValueError):
            duality.parse_doc_id(bad)


def test_중첩_뷰의_관계형_SQL_은_테이블_넷을_JOIN_한다():
    sql, tables = duality.relational_query("ORDERS_DV", 999)
    assert tables == 4 and sql.count("JOIN ") == 3 and "FETCH FIRST 50 ROWS ONLY" in sql
    assert duality.relational_query("CUSTOMERS_DV", 0)[1] == 1


def test_조회_SQL_은_문서_하나의_행만_읽는다():
    queries = duality.snapshot_queries("ORDERS_DV")
    assert [t for t, _, _ in queries] == ["DEMO_DV_ORDERS", "DEMO_DV_ORDER_ITEMS"]
    assert all("order_id = :id" in sql for _, _, sql in queries)


def test_ETag_시뮬레이션이_쓰는_값():
    assert duality.etag_plan("ORDERS_DV", {"status": "SHIPPED"}) == ("status", "PACKING", "CANCELLED")
    assert duality.etag_plan("ORDERS_DV", {"status": "PACKING"})[1] == "SHIPPED"
    assert duality.etag_plan("CUSTOMERS_DV", {"creditLimit": 1500}) == ("creditLimit", 1501, 2499)


def test_딕셔너리의_참_거짓():
    assert duality.flag(True) and duality.flag("YES")
    assert not duality.flag(False) and not duality.flag("NO") and not duality.flag(None)
