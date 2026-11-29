import argparse
import json

from src.pipeline import run_case


def main():
    parser = argparse.ArgumentParser(description="VerSe 椎體分割與螺釘規劃練習流程（單一案例）")
    parser.add_argument("--ct", required=True, help="CT NIfTI 路徑")
    parser.add_argument("--seg", required=True, help="VerSe 標註 NIfTI 路徑")
    parser.add_argument("--label", type=int, default=20, help="目標椎體的標籤值")
    parser.add_argument("--out", default="outputs", help="輸出資料夾")
    parser.add_argument(
        "--backend",
        choices=["totalsegmentator", "own"],
        default="totalsegmentator",
        help="分割 backbone，跟 batch_run.py 同一套選項（預設 totalsegmentator，v8；"
             "own 是 v1-v6 原本的 HU+橢球近似）。",
    )
    args = parser.parse_args()

    result = run_case(args.ct, args.seg, args.label, out_dir=args.out, backend=args.backend)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
