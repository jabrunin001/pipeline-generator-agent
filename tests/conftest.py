from types import SimpleNamespace


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def tool_block(name, input, id="tu_1"):
    return SimpleNamespace(type="tool_use", name=name, input=input, id=id)


def response(blocks, stop_reason="tool_use"):
    return SimpleNamespace(content=blocks, stop_reason=stop_reason)


class FakeLLM:
    """Returns scripted responses in order, ignoring the request contents."""

    def __init__(self, scripted):
        self._scripted = list(scripted)
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        if not self._scripted:
            # No more scripted turns: end cleanly with an empty text turn.
            return response([text_block("done")], stop_reason="end_turn")
        return self._scripted.pop(0)


GOOD_SQL = """
select
  cast(replace(id, 'T', '') as bigint)              as trade_id,
  sym                                                as symbol,
  cast(nullif(qty_sats, '') as double) / 100000000.0 as quantity_btc,
  cast(price_usd as double)                          as price_usd,
  cast(ts as timestamp)                              as executed_at,
  venue
from {{ ref('raw_trades') }}
where nullif(qty_sats, '') is not null
""".strip()

# executed_at left as a string -> column_type test fails.
BAD_SQL = """
select
  cast(replace(id, 'T', '') as bigint)              as trade_id,
  sym                                                as symbol,
  cast(nullif(qty_sats, '') as double) / 100000000.0 as quantity_btc,
  cast(price_usd as double)                          as price_usd,
  ts                                                 as executed_at,
  venue
from {{ ref('raw_trades') }}
where nullif(qty_sats, '') is not null
""".strip()
