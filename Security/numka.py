
import requests, csv, time, random, sys, os

ids = set()
for p in sys.argv[1].split(","):
    if "-" in p:
        a, b = map(int, p.split("-"))
        ids.update(range(a, b + 1))
    else:
        ids.add(int(p))

SAVE_CSV = len(sys.argv) < 3 or sys.argv[2].lower() != "false"
OUTPUT_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "numka_ownname.csv")

url = "http://hntyyzpay.daoshaoshan.com/ashx/getServiceCharge.ashx"
results = []

f = open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") if SAVE_CSV else None
writer = csv.DictWriter(f, fieldnames=["ubyid", "numka", "ownname"]) if f else None

if writer:
    writer.writeheader()
    
try:
    for ubyid in sorted(ids):
        try:
            data = requests.get(url, params={
                "ubyid": ubyid,
                "pageindex": 1,
                "num": 100,
                "conn": "hntyyz"
            }, timeout=10).json()

            if isinstance(data, list):
                for item in data:
                    numka = str(item.get("numka", "")).strip()
                    ownname = str(item.get("ownname", "")).strip()

                    if numka and ownname:
                        row = {"ubyid": ubyid, "numka": numka, "ownname": ownname}
                        results.append(row)
                        print(f"{ubyid} → {numka} | {ownname}")

                        if writer:
                            writer.writerow(row)
                            f.flush()
                        break

        except Exception as e:
            print(f"{ubyid} 请求失败: {e}")

        time.sleep(random.uniform(0.2, 1.2))

finally:
    if f:
        f.close()

print(f"\n完成，共获取 {len(results)} 条")
