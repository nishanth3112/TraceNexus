from trace_nexus.services.features import FEATURES, address_features, describe

A = "0x" + "a" * 40
B = "0x" + "b" * 40
ETH = 10**18


def tx(frm, to, value, ts, is_error="0", data="0x"):
    return {"from": frm, "to": to, "value": str(value), "timeStamp": str(ts),
            "isError": is_error, "input": data, "contractAddress": ""}  # fmt: skip


def transfer(frm, to, value, ts, token="0x" + "d" * 40):
    return {
        "from": frm,
        "to": to,
        "value": str(value),
        "timeStamp": str(ts),
        "contractAddress": token,
    }


def test_empty_history_is_all_zero():
    features = address_features(A, [], [])
    assert list(features) == list(FEATURES)
    assert all(v == 0 for v in features.values())


def test_features_from_history():
    txs = [
        tx(B, A, 2 * ETH, 1000),
        tx(A, B, ETH, 2000),  # left 1,000 s after ETH arrived: pass-through
        tx(A, B, ETH, 2000 + 2 * 86400),  # 2 days later: not pass-through
        tx(A, "", 0, 3 * 86400, is_error="1", data="0x6080"),  # failed contract creation
    ]
    transfers = [transfer(B, A, 0, 5000), transfer(B, A, 10, 6000, token="0x" + "e" * 40)]
    f = address_features(A.upper().replace("0X", "0x"), txs, transfers)
    assert f["n_txs"] == 4 and f["n_token_transfers"] == 2
    assert f["unique_counterparties"] == 1
    assert f["incoming_share"] == 3 / 6
    assert f["failed_share"] == 1 / 3
    assert f["contract_call_share"] == 1 / 3
    assert f["eth_received"] == 2 and f["eth_sent"] == 2
    assert f["zero_value_token_share"] == 0.5
    assert f["distinct_tokens"] == 2
    assert f["pass_through_share"] == 0.5
    assert round(f["active_days"], 3) == round((3 * 86400 - 1000) / 86400, 3)


def test_describe():
    assert describe("zero_value_token_share", 0.38) == "38% of token transfers are zero-value"
