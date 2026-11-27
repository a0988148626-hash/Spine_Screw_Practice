"""
下載 VerSe'19 validation（subject-based BIDS 版面）到本地，供 batch_run.py／
batch_run_slip.py 直接使用。

資料來源：OSF 專案 VerSe 2019（https://osf.io/nqjyw），子專案「VerSe 2019
(subject based data structure)」（OSF id jtfa5），底下的 dataset-verse19validation
資料夾（rawdata/ + derivatives/，37 個 subject）。

授權：CC BY-SA 4.0（見該專案 license.txt／readme.txt）。使用這份資料時，依官方
readme.txt 要求，須在衍生著作（論文、產品說明等）中引用以下三篇論文：
    1. Löffler et al. Radiology: AI, 2020. https://doi.org/10.1148/ryai.2020190138
    2. Liebl, Schinz et al. Sci Data 8, 284 (2021). https://doi.org/10.1038/s41597-021-01060-0
    3. Sekuboyina et al. Med Image Anal. 73:102166 (2021). https://doi.org/10.1016/j.media.2021.102166

只下載 *_ct.nii.gz（CT 影像）與 *_seg-vert_msk.nii.gz（椎體分割標註），略過
*_snp.png（預覽圖）與 *_ctd.json（質心座標，目前程式未用到）。

用法：
    python tools/download_verse.py --out data/verse
"""

import argparse
import json
import time
import urllib.request
from pathlib import Path

API_ROOT = "https://api.osf.io/v2/nodes/jtfa5/files/osfstorage/"
VALIDATION_FOLDER_ID = "5ffcb524ba0109031c8931fa"  # dataset-verse19validation
WANTED_SUFFIXES = ("_ct.nii.gz", "_seg-vert_msk.nii.gz")


def api_get(url, retries=5):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as exc:
            if attempt == retries - 1:
                raise
            print(f"  [重試 {attempt + 1}/{retries}] {url}：{exc}")
            time.sleep(3 * (attempt + 1))


def list_folder(folder_id):
    url = f"{API_ROOT}{folder_id}/?page%5Bsize%5D=100"
    entries = []
    while url:
        data = api_get(url)
        entries.extend(data["data"])
        url = data["links"].get("next")
    return entries


def folder_id_from_href(href):
    return href.rstrip("/").rsplit("/", 1)[-1]


def walk(folder_id, rel_path):
    """走訪 folder_id 底下所有子資料夾／檔案，yield 符合 WANTED_SUFFIXES 的
    (相對路徑, 下載連結, 檔案大小)。"""
    for entry in list_folder(folder_id):
        attrs = entry["attributes"]
        name = attrs["name"]
        if attrs["kind"] == "folder":
            sub_href = entry["relationships"]["files"]["links"]["related"]["href"]
            sub_id = folder_id_from_href(sub_href)
            yield from walk(sub_id, f"{rel_path}/{name}")
        elif name.endswith(WANTED_SUFFIXES):
            yield f"{rel_path}/{name}", entry["links"]["download"], attrs["size"]


def download_file(url, dest: Path, size, retries=5):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == size:
        print(f"  [略過，已存在] {dest}")
        return
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=120) as r, dest.open("wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            got = dest.stat().st_size
            if got != size:
                raise IOError(f"檔案大小不符：期望 {size}，實際 {got}")
            return
        except Exception as exc:
            if attempt == retries - 1:
                raise
            print(f"    [重試 {attempt + 1}/{retries}] {dest.name}：{exc}")
            time.sleep(3 * (attempt + 1))


def main():
    parser = argparse.ArgumentParser(description="下載 VerSe'19 validation（真實資料）到本地 BIDS 版面")
    parser.add_argument("--out", default="data/verse", help="輸出資料夾（會建立 rawdata/、derivatives/）")
    args = parser.parse_args()

    out_dir = Path(args.out)

    print("正在列出 OSF 上 VerSe'19 validation 的檔案清單...")
    files = list(walk(VALIDATION_FOLDER_ID, ""))
    total_size = sum(size for _, _, size in files)
    print(f"共 {len(files)} 個檔案，總計 {total_size / 1e9:.2f} GB")

    for i, (rel_path, url, size) in enumerate(files, 1):
        dest = out_dir / rel_path.lstrip("/")
        print(f"[{i}/{len(files)}] {rel_path} ({size / 1e6:.1f} MB)")
        download_file(url, dest, size)

    print(f"\n完成，已下載到 {out_dir}")


if __name__ == "__main__":
    main()
