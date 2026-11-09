import requests
import re
import json

resp = requests.get("https://transit.yahoo.co.jp/diainfo/area/3", headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
resp.encoding = "utf-8"
trs = re.findall(r'<tr.*?>(.*?)</tr>', resp.text, re.DOTALL)
for tr in trs:
    tds = re.findall(r'<td.*?>(.*?)</td>', tr, re.DOTALL)
    if len(tds) >= 2:
        name = re.sub(r'<.*?>', '', tds[0]).strip()
        status = re.sub(r'<.*?>', '', tds[1]).strip()
        if name and status:
            print(ascii(name), ":", ascii(status))




