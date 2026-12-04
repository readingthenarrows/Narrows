"""Parser checks on Drewry release wording (2024 and 2026 templates).

The sentences copy the structure of real weekly releases, but every figure is invented:
no Drewry value is stored in this public repository."""
from narrows.sources.drewry_press import parse_date, parse_release

NOV_2024 = (
    "Our detailed assessment for Thursday, 07 November 2024 indicates that the Drewry WCI composite index increased 5% "
    "to $2,910 per feu. Freight rates from Shanghai to Genoa jumped 12% or $402 to $3,750 per feu, and those from "
    "Shanghai to Rotterdam surged 9% or $280 to $3,391 per feu. Similarly, rates from New York to Rotterdam increased "
    "2% or $14 to $820 per feu. Meanwhile, rates from Rotterdam to Shanghai decreased 4% or $21 to $505 per feu and "
    "those from Rotterdam to New York fell 1% or $30 to $2,410 per feu. Likewise, those from Shanghai to Los Angeles "
    "dipped 1% or $45 to $4,500 per feu. Rates from Los Angeles to Shanghai and Shanghai to New York remained stable."
)
APR_2024 = (
    "Drewry's World Container Index decreased by 2% to $2,640 per 40ft container this week. Our detailed assessment "
    "for Thursday, 11 April 2024 indicates that the composite index decreased by 2% to $2,640 per 40ft container. "
    "The average composite index for the year-to-date is $3,100 per 40ft container, which is $400 higher than the "
    "10-year average rate of $2,700. Freight rates from Shanghai to New York decreased 3% or $150 to $4,300 per feu. "
    "Also, rates from Shanghai to Rotterdam and Rotterdam to New York fell 1% to $2,900 and $2,100 per 40ft box "
    "respectively. While rates on Los Angeles to Shanghai increased 1% or $6 to $650 per 40ft container."
)


def values(text):
    return {(v["route"], v["kind"]): v["value"] for v in parse_release(text)}


def test_dates():
    assert parse_date(NOV_2024) == "2024-11-07"
    assert parse_date(APR_2024) == "2024-04-11"
    assert parse_date("assessment for Thursday, 08 November 2024") is None  # not a Thursday


def test_nov_2024():
    v = values(NOV_2024)
    assert v[("composite", "direct")] == 2910
    assert v[("shanghai_genoa", "direct")] == 3750 and v[("shanghai_genoa", "prev_week")] == 3348
    assert v[("new_york_rotterdam", "prev_week")] == 806
    assert v[("rotterdam_shanghai", "prev_week")] == 526
    assert ("shanghai_new_york", "direct") not in v  # "remained stable": no figure, nothing invented


def test_apr_2024_shared_verb():
    v = values(APR_2024)
    assert v[("composite", "direct")] == 2640
    assert v[("shanghai_rotterdam", "direct")] == 2900 and v[("rotterdam_new_york", "direct")] == 2100
    assert v[("shanghai_new_york", "direct")] == 4300 and v[("shanghai_new_york", "prev_week")] == 4450
    assert v[("los_angeles_shanghai", "prev_week")] == 644

SEP_2026 = (
    "Our detailed assessment for Thursday, 24 Sep 2026 • The Drewry World Container Index (WCI), the benchmark widely "
    "referenced by procurement teams, decreased 2% to $4,100 per 40ft container, due to a decrease in rates on the "
    "Asia-Europe trade route. • On the Transpacific trade, rates from Shanghai to Los Angeles increased 3% to $7,200 per "
    "40ft container, while those from Shanghai to New York remained stable at $9,800 per 40ft container. Despite capacity "
    "reductions, Drewry expects rates to decrease next week. • On the Asia–Europe trade route, rates fell 6% to $3,500 "
    "per 40ft container from Shanghai to Genoa and 5% to $3,200 per 40ft container from Shanghai to Rotterdam"
)


def test_2026_bullets_value_before_route():
    v = {(x["route"], x["kind"]): (x["value"], x["pct"]) for x in parse_release(SEP_2026)}
    assert parse_date(SEP_2026) == "2026-09-24"
    assert v[("composite", "direct")] == (4100, -2.0)
    assert v[("shanghai_genoa", "direct")] == (3500, -6.0)
    assert v[("shanghai_rotterdam", "direct")] == (3200, -5.0)
    assert v[("shanghai_los_angeles", "direct")] == (7200, 3.0)
    assert v[("shanghai_new_york", "direct")][0] == 9800


def test_pct_on_old_wording():
    v = {(x["route"], x["kind"]): x["pct"] for x in parse_release(NOV_2024)}
    assert v[("shanghai_genoa", "direct")] == 12.0 and v[("rotterdam_shanghai", "direct")] == -4.0
