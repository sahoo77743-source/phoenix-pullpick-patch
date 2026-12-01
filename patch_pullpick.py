#!/usr/bin/env python3
"""Pullback entries need quality 70, bias 0.60 with the trade, a holding hour EMA, and a closed hour candle."""
import os
import shutil
import py_compile

TARGET = "main.py"
BACKUP = "main.py.bak_pullpick"

HELPER_OLD = '''    except Exception:
        return None


async def confirm_closed_15m(symbol: str, side: str) -> Dict[str, Any]:
'''
HELPER_NEW = '''    except Exception:
        return None


async def pullback_entry_ready(symbol: str, side: str) -> Optional[str]:
    """None when the last closed hour moved with the trade and still holds the hour EMA."""
    side_u = str(side).upper()
    if side_u not in ("BUY", "SELL"):
        return "side"
    try:
        k1 = await get_futures_klines_cached(symbol=symbol, interval="1h", limit=40, closed_only=True)
        if not k1 or len(k1) < 25:
            return "no_hour"
        opened = float(k1[-1][1])
        closed = float(k1[-1][4])
        if side_u == "BUY" and not (closed > opened):
            return "hour_close"
        if side_u == "SELL" and not (closed < opened):
            return "hour_close"
        holds = await hour_ema_state(symbol, side_u, closed)
        if holds is not True:
            return "hour_ema"
        return None
    except Exception:
        return "hour_error"


async def confirm_closed_15m(symbol: str, side: str) -> Dict[str, Any]:
'''

GATE_OLD = '''            bias_label = str(bias.get("bias") or "").upper()
            bias_str = float(bias.get("strength") or 0)
            min_any = float(getattr(config, "BIAS_MIN_STRENGTH_ANY", 0.40))
'''
GATE_NEW = '''            bias_label = str(bias.get("bias") or "").upper()
            bias_str = float(bias.get("strength") or 0)
            min_any = float(getattr(config, "BIAS_MIN_STRENGTH_ANY", 0.40))
            if is_mrs and not signal.get("quiet_mover") and not signal.get("quiet_fade"):
                q_pull = float(quality.get("score") or 0)
                if q_pull < 70.0:
                    strategy.logger.info(f"🚫 PULLBACK QUALITY {symbol} | {q_pull:.1f} < 70")
                    lane_skip_reject(symbol, 1200, "pullback quality")
                    release_pending_claim(symbol, claimed)
                    return False
                side_u = str(signal.get("side") or "").upper()
                if bias_label != side_u or bias_str < 0.60:
                    strategy.logger.info(
                        f"🚫 PULLBACK BIAS {symbol} | {side_u} bias={bias_label} {bias_str:.2f} < 0.60"
                    )
                    lane_skip_reject(symbol, 1200, "pullback bias")
                    release_pending_claim(symbol, claimed)
                    return False
                hour_why = await pullback_entry_ready(symbol, side_u)
                if hour_why:
                    strategy.logger.info(f"🚫 PULLBACK HOUR {symbol} | {side_u} {hour_why}")
                    lane_skip_reject(symbol, 1200, "pullback hour")
                    release_pending_claim(symbol, claimed)
                    return False
'''


def fail(msg):
    shutil.copy2(BACKUP, TARGET)
    print(msg)
    print(f"restored from {BACKUP} — bot file was not changed")


def main():
    if not os.path.exists(TARGET):
        print(f"STOPPED missing {TARGET}")
        return
    shutil.copy2(TARGET, BACKUP)
    text = open(TARGET, encoding="utf-8").read().replace("\r\n", "\n").replace("\r", "\n")
    if "async def pullback_entry_ready(" in text:
        fail("STOPPED pullback entry gate is already in this file")
        return
    if text.count(HELPER_OLD) != 1:
        fail(f"STOPPED helper count={text.count(HELPER_OLD)}")
        return
    if text.count(GATE_OLD) != 1:
        fail(f"STOPPED gate count={text.count(GATE_OLD)}")
        return
    text = text.replace(HELPER_OLD, HELPER_NEW, 1).replace(GATE_OLD, GATE_NEW, 1)
    open(TARGET, "w", encoding="utf-8").write(text)
    try:
        py_compile.compile(TARGET, doraise=True)
    except Exception as e:
        fail(f"STOPPED compile: {e}")
        return
    print("DONE pieces=2")
    print(f"backup={BACKUP}")


if __name__ == "__main__":
    main()
