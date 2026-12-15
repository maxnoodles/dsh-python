plans = {"A": "两碗面", "B": "一杯茶"}
shop = {}
receipts = {}

shop["A"] = plans["A"]
print("断电时", shop, receipts)

# ---
def recover():
    for number, expected in plans.items():
        if number in receipts:
            continue
        if shop.get(number) == expected:
            receipts[number] = expected
            print(number, "已核实，补回执")
        else:
            print(number, "结果未知")

# ---
before = shop.copy()
recover()
print("再查一次")
recover()
print("回执", receipts)
assert shop == before
assert receipts == {"A": "两碗面"}
