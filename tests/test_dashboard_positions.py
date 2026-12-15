"""★ 12-09 대장 '보유 포지션 정리' — 은퇴 봇 유령 줄 빼기·daybot은 상태 파일 수량·지금 시세로 손익."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "interface"))


class T(unittest.TestCase):
    def test_rows(self):
        try:
            import dashboard as D
        except Exception as e:
            self.skipTest(str(e))
        master = [{"bot_type": "nbot", "code": "005930", "entry_price": 0, "qty": 4},
                  {"bot_type": "sbo2", "code": "105560", "entry_price": 175525, "qty": 4},
                  {"bot_type": "sbot", "code": "000100", "stock_name": "유한양행", "entry_price": 80000, "qty": 10, "current_price": 79000},
                  {"bot_type": "daybot", "code": "329180", "entry_price": 254000, "qty": 4, "current_price": 254000}]
        st = {"positions": {"329180": {"entry_price": 254000.0, "qty": 3, "buy_tag": "swing"}}, "code_name_map": {"329180": "HD현대중공업"}}
        r = D.positions_rows(master, st, {"329180": {"price": 266000}, "000100": {"price": 80800}})
        self.assertEqual([(x["bot_type"], x["code"]) for x in r], [("sbot", "000100"), ("daybot", "329180")])
        d = r[1]
        self.assertEqual((d["qty"], d["stock_name"], d["current_price"], d["profit_krw"]), (3, "HD현대중공업", 266000, 36000))
        self.assertEqual(r[0]["profit_rate"], 1.0)
        ss = {"last_status": {"positions_detail": {"000100": {"name": "유한양행", "entry_price": 81253, "current": 79000, "qty": 13}}}}
        r = D.positions_rows(master, st, {"000100": {"price": 81253}}, ss)
        self.assertEqual((r[0]["entry_price"], r[0]["qty"], r[0]["profit_krw"]), (81253, 13, 0))      # sbot은 자기 상태 파일 평단

    def test_picks_codes(self):            # ★ 12-13 고무공·반도체·반작용 카드 지금 등락 대상 종목
        try:
            import dashboard as D
        except Exception as e:
            self.skipTest(str(e))
        d = {"rubber": [{"code": "425420"}], "semi": {"good": [{"code": "084370"}], "swap": [{"code": "457370"}], "watch": []},
             "counter": {"good": [{"code": "084370"}, {"code": ""}]}}
        self.assertEqual(D.picks_codes(d), ["425420", "084370", "457370"])

    def test_multi_price_krx_fallback(self):   # ★ 12-15 프리장·애프터에 NXT 없는 종목은 KRX로 채움(리나 화면 17종목 빈칸)
        try:
            import dashboard as D
        except Exception as e:
            self.skipTest(str(e))
        calls = []

        class Api:
            def get_multi_price(self, codes, pause=0, market="J"):
                calls.append((market, tuple(codes)))
                if market == "NX":
                    return {"005930": {"price": 100}, "000001": {"price": 0}}
                return {c: {"price": 50} for c in codes}
        q = D.multi_price(Api(), ["005930", "000001", "000002"], "NX")
        self.assertEqual({c: v["price"] for c, v in q.items()}, {"005930": 100, "000001": 50, "000002": 50})
        self.assertEqual(calls[1], ("J", ("000001", "000002")))
        calls.clear(); D.multi_price(Api(), ["005930"], "J")
        self.assertEqual(len(calls), 1)                                   # 정규장엔 한 번만

if __name__ == "__main__":
    unittest.main()
