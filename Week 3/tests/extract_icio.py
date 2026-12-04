"""Extract two aggregate sector links from OECD ICIO 2018 edition, reference year 2015."""
import csv
import io
import json
import sys
import zipfile
from pathlib import Path


def extract(archive):
    targets = {"NLD_49T53":"MYS_25", "MYS_25":"VNM_26"}
    links = []
    with zipfile.ZipFile(archive) as bundle, bundle.open("ICIO2018_2015.CSV") as raw:
        reader = csv.DictReader(io.TextIOWrapper(raw,encoding="utf-8-sig"))
        for row in reader:
            origin = row[""]
            if origin in targets:
                target = targets[origin]
                value = float(row[target])
                if value > 0:
                    links.append({"origin":origin,"target":target,"matrix_value":value})
    assert len(links)==2
    return {"publisher":"OECD", "edition":2018,"year":2015,
            "url":"https://stats.oecd.org/wbos/fileview2.aspx?IDFile=9f579ef3-4685-45e4-a0ba-d1acbd9755a6",
            "links":links}


if __name__=="__main__":
    data=extract(sys.argv[1])
    Path("backend/data/icio_context.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    print(data["links"])
