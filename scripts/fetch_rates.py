import csv, datetime, io, json, re, sys, time, urllib.request

UA = "Mozilla/5.0 (compatible; 92-rates-bot; +https://github.com/alphawolf13/92-rates)"
NUM = re.compile(r"\d+(\.\d+)?")


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8-sig", errors="replace")


def try_source(name, fn, tries=3):
    for attempt in range(1, tries + 1):
        try:
            result = fn()
            print(f"{name}: OK on attempt {attempt}: {result}")
            return result
        except Exception as e:
            print(f"{name}: attempt {attempt} failed: {e}")
            if attempt < tries:
                time.sleep(attempt * 15)
    return None


def freddie():
    # Freddie Mac's own weekly PMMS file: both rates in one download.
    text = download("https://www.freddiemac.com/pmms/docs/PMMS_history.csv")
    rows = list(csv.DictReader(io.StringIO(text)))
    good = []
    for r in rows:
        d, v30, v15 = (r.get("date") or "").strip(), (r.get("pmms30") or "").strip(), (r.get("pmms15") or "").strip()
        if NUM.fullmatch(v30) and NUM.fullmatch(v15):
            good.append((datetime.datetime.strptime(d, "%m/%d/%Y").date(), v30, v15))
    if not good:
        raise ValueError("no usable rows; first bytes: " + text[:120].replace("\n", " "))
    good.sort()
    return good[-1]


def fred():
    # Backup: St. Louis Fed copy of the same series (two downloads).
    def series(sid):
        text = download(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}")
        good = [(r[0].strip(), r[1].strip()) for r in csv.reader(io.StringIO(text))
                if len(r) >= 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[0].strip()) and NUM.fullmatch(r[1].strip())]
        if not good:
            raise ValueError(f"{sid}: no usable rows; first bytes: " + text[:120].replace("\n", " "))
        return good[-1]
    d30, v30 = series("MORTGAGE30US")
    time.sleep(5)
    _, v15 = series("MORTGAGE15US")
    return datetime.date.fromisoformat(d30), v30, v15


result = try_source("Freddie Mac", freddie) or try_source("FRED", fred)
if not result:
    print("::error::Neither Freddie Mac nor FRED returned usable rates. rates.json left unchanged.")
    sys.exit(1)

day, v30, v15 = result
# Guard against a garbage value ever reaching the calculator.
for label, v in (("30yr", v30), ("15yr", v15)):
    if not 1 <= float(v) <= 20:
        print(f"::error::{label} rate {v} looks wrong. rates.json left unchanged.")
        sys.exit(1)

now = datetime.datetime.now(datetime.timezone.utc)
body = (
    "{\n"
    f'  "rate30": {float(v30):.2f},\n'
    f'  "rate15": {float(v15):.2f},\n'
    f'  "asOf": {json.dumps(day.strftime("%b ") + str(day.day) + day.strftime(", %Y"))},\n'
    f'  "asOfISO": "{day.isoformat()}",\n'
    '  "source": "Freddie Mac PMMS",\n'
    f'  "updated": "{now.strftime("%Y-%m-%dT%H:%M:%SZ")}"\n'
    "}\n"
)
json.loads(body)  # refuse to write anything that isn't valid JSON
with open("rates.json", "w", encoding="utf-8") as f:
    f.write(body)
print("Wrote:\n" + body)
