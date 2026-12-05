import requests
import csv
import time
import random

# ========== 配置区域 ==========
START_UBYID = 2000          # 起始 ubyid
END_UBYID = 3000         # 结束 ubyid（自己改）
OUTPUT_CSV = "numka_ownname.csv"
# =============================

url = "http://hntyyzpay.daoshaoshan.com/ashx/getServiceCharge.ashx"
results = []

# 打开文件，写入表头
with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=["ubyid", "numka", "ownname"])
    writer.writeheader()

    for ubyid in range(START_UBYID, END_UBYID + 1):
        params = {
            "ubyid": ubyid,
            "pageindex": 1,
            "num": 100,
            "conn": "hntyyz"
        }

        try:
            resp = requests.get(url, params=params, timeout=10)
            data = resp.json()
        except Exception as e:
            print(f"ubyid={ubyid} 请求失败: {e}")
            time.sleep(random.uniform(1, 3))
            continue

        # 接口返回的是数组
        if not isinstance(data, list) or len(data) == 0:
            time.sleep(random.uniform(0.5, 2))
            continue

        # 只取第一条有效的 numka + ownname
        found = False
        for item in data:
            numka = str(item.get("numka", "")).strip()
            ownname = str(item.get("ownname", "")).strip()

            if numka and ownname:          # 两个都不为空才要
                results.append({
                    "ubyid": ubyid,
                    "numka": numka,
                    "ownname": ownname
                })
                # 边跑边写
                writer.writerow({"ubyid": ubyid, "numka": numka, "ownname": ownname})
                print(f"ubyid={ubyid} → {numka} | {ownname}")
                found = True
                break                      # 取到第一个就跳出
        
        if not found:
             pass # 没找到有效数据，不写行

        # 随机延迟 0.2 ~ 1.2 秒
        delay = random.uniform(0.2, 1.2)
        time.sleep(delay)

print(f"\n完成！共获取到 {len(results)} 条有效对应关系，已保存到 {OUTPUT_CSV}")