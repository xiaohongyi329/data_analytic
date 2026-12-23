"""只读核查已保存的输入、分组和预测。仅用 Python 标准库，不训练模型。

在项目根目录运行 python code/09_verify_results.py
加 --save 可更新 reports/09_verification_summary.json。检查失败时不写结果。
"""
from collections import defaultdict
import csv
import hashlib
import json
from math import isclose, sqrt
from pathlib import Path
from statistics import mean, median, quantiles
import sys

ROOT = Path(__file__).resolve().parents[1]
D, R = ROOT / "data", ROOT / "reports"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def index(path, key="record_id"):
    records = rows(path)
    mapped = {r[key]: r for r in records}
    check(len(mapped) == len(records), f"{path.name} 有重复的 {key}")
    return mapped


def check(ok, message):
    if not ok:
        raise ValueError(message)


def same(a, b, label):
    check(isclose(float(a), float(b), abs_tol=1e-8, rel_tol=1e-10), f"{label} 不符，复算 {a}，记录 {b}")


def interval(values):
    # inclusive 在有序数列上做线性插值，取第 2.5% 和 97.5% 分位点。
    cuts = quantiles(values, n=40, method="inclusive")
    return cuts[0], cuts[-1]


def verify():
    for name, digest in json.loads((R / "04_frozen_manifest.json").read_text(encoding="utf-8")).items():
        file = D / name if (D / name).is_file() else R / name
        check(hashlib.sha256(file.read_bytes()).hexdigest() == digest, f"冻结后文件发生变化 {name}")

    raw = rows(D / "Dataset_Cyanine_original.csv")
    data = index(D / "04_modeling_records.csv")
    initial = index(D / "03_split_assignments.csv")
    final = index(D / "04_split_assignments.csv")
    check(len(raw) == 1496 and len(data) == 1096 and data.keys() == final.keys() == initial.keys(),
          "原表、正式数据或划分有记录缺失")
    before, after, folds = defaultdict(set), defaultdict(set), defaultdict(set)
    for key, row in data.items():
        source = raw[int(row["source_csv_line"]) - 2]  # 第 1 行是表头
        same(source["Em (nm)"], row["emission_nm"], key)
        check(all(row[k] == source[k] for k in ("SMILES", "Solvent", "Reference")), f"{key} 原始字段")
        group = row["connectivity_group"]
        check(final[key]["connectivity_group"] == group, f"{key} 组号")
        before[group].add(initial[key]["partition"])
        after[group].add(final[key]["partition"])
        if final[key]["partition"] == "development":
            folds[group].add(int(final[key]["validation_fold"]))
    crossed = [g for g in before if len(before[g]) > 1]
    fixed = [k for k in data if data[k]["connectivity_group"] in crossed]
    check(len(crossed) == 1 and set(fixed) == {"CY-0422", "CY-0429"}, "初版跨集合记录")
    check(len(after) == 535 and all(len(s) == 1 for s in after.values()), "最终分组重叠或组数有误")
    check(len(folds) == 428 and all(len(s) == 1 and s <= set(range(5)) for s in folds.values()), "验证折分组有误")

    test = index(R / "06_test_predictions.csv")
    dev = index(R / "05_development_oof_predictions.csv")
    for part, saved, n in [("development", dev, 905), ("test", test, 191)]:
        check(len(saved) == n and saved.keys() == {k for k in final if final[k]["partition"] == part}, part)
        for k, row in saved.items():
            same(row["emission_nm"], data[k]["emission_nm"], k)
            check(row["connectivity_group"] == final[k]["connectivity_group"], f"{k} 的分组")
            if part == "development":
                check(row["validation_fold"] == final[k]["validation_fold"], f"{k} 的验证折")

    cv = {}
    for config, entry in index(R / "05_selected_cv_summary.csv", "configuration").items():
        errors = defaultdict(list)
        for row in dev.values():
            diff = float(row[config + "_prediction_nm"]) - float(row["emission_nm"])
            errors[int(row["validation_fold"])].append(abs(diff))
        cv[config] = mean(mean(errors[i]) for i in range(5))
        same(cv[config], entry["mean_fold_mae_nm"], config)

    # 从每条观测和预测重新计算，不读取现成误差列作为计算输入。
    metrics = index(R / "06_test_metrics.csv", "model")
    boot = rows(R / "06_bootstrap_mae.csv")
    check(len(boot) == 1000 and set(metrics) == {"forest", "forest_no_solvent", "ridge", "baseline"}, "评价缺失")
    base = median(float(r["emission_nm"]) for r in dev.values())
    y = [float(row["emission_nm"]) for row in test.values()]
    centre = mean(y)
    total_ss = sum((v - centre) ** 2 for v in y)
    scores = {}
    for model, stored in metrics.items():
        pred = [float(r[model + "_prediction_nm"]) for r in test.values()]
        if model == "baseline":
            check(all(v == base for v in pred), "基线与开发集中位数不符")
        ae = [abs(v - p) for v, p in zip(y, pred)]
        ss = sum(e * e for e in ae)
        lo, hi = interval(float(b[model]) for b in boot)
        scores[model] = dict(mae_nm=mean(ae), rmse_nm=sqrt(ss / len(y)), r2=1 - ss / total_ss,
                             bootstrap_mae_95_low=lo, bootstrap_mae_95_high=hi)
        for field, value in scores[model].items():
            same(value, stored[field], f"{model} {field}")

    # 每一行使用同一批重抽样组。先逐行相减，再取分位数。
    pairs = {}
    comparisons = index(R / "06_paired_differences.csv", "comparison")
    check(len(comparisons) == 3, "成对比较数不符")
    for label, record in comparisons.items():
        a, b = label.split(" minus ")
        delta = scores[a]["mae_nm"] - scores[b]["mae_nm"]
        lo, hi = interval(float(s[a]) - float(s[b]) for s in boot)
        same(delta, record["mae_reduction_nm"], label)
        same(lo, record["paired_group_bootstrap_95_low"], label)
        same(hi, record["paired_group_bootstrap_95_high"], label)
        pairs[label] = dict(mae_reduction_nm=delta, lower_nm=lo, upper_nm=hi)


    # 附录 A 中的两条记录，使用未舍入预测值。对照由森林模型给出的数值。
    sample = [test["CY-0006"], test["CY-0007"]]
    check(sample[0]["SMILES"] == sample[1]["SMILES"] and
          [r["nominal_solvent_smiles"] for r in sample] == ["O", "CO"], "附录示例结构或标签有误")
    obs = [float(r["emission_nm"]) for r in sample]
    preds = [float(r["forest_prediction_nm"]) for r in sample]
    sample_errors = [abs(o - p) for o, p in zip(obs, preds)]
    exercise = dict(record_ids=[r["record_id"] for r in sample], same_structure=True,
                    nominal_solvent_smiles=["O", "CO"], observed_nm=obs, predicted_nm=preds,
                    absolute_errors_nm=sample_errors, two_record_mae_nm=mean(sample_errors),
                    observed_difference_nm=abs(obs[0] - obs[1]))
    check([round(p, 2) for p in preds] == [791.46, 788.86] and obs == [795, 808]
          and round(mean(sample_errors), 2) == 11.34, "附录中的观测、预测或误差有误")

    # 仅对比项目所存的原文表格摘录，不把自动对表当作学生独立阅读原文。
    reference = rows(R / "04_paper_table1_peak_extract.csv")
    audit = index(R / "04_source_value_checks.csv")
    check(len(audit) == 8, "抽查记录数有误")
    for key, r in audit.items():
        same(data[key]["emission_nm"], r["paper_emission_nm"], key)
        check(any(x["compound"] == r["paper_compound"] and x["emission_nm"] == r["paper_emission_nm"]
                  and x["absorption_nm"] == r["paper_absorption_nm"] for x in reference), key)
    pbs = [k for k, r in audit.items() if r["reported_medium"].startswith("PBS")]
    check(set(pbs) == {"CY-0195", "CY-1495"} and all(data[k]["solvent_canonical"] == "O" for k in pbs),
          "已核验的 PBS 记录与标签不符")

    example = {}
    for k in fixed:
        check(final[k]["partition"] == "test", k)
        example[k] = dict(before=initial[k]["partition"], after=final[k]["partition"],
                          observed_nm=float(test[k]["emission_nm"]))
    return dict(scope="复核保存的记录、预测和抽样结果。未重新拟合、重新抽样或核查全库原文。",
                groups_before_overlap=len(crossed), groups_after_overlap=0, example=example,
                appendix_sample=exercise, saved_source_checks=len(audit), pbs_records=pbs,
                development_records=len(dev), test_records=len(test), cv_five_fold_mae_nm=cv,
                test_metrics=scores, paired_mae_nm=pairs)


if __name__ == "__main__":
    result = verify()
    if "--save" in sys.argv:
        (R / "09_verification_summary.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("核对通过。分组调整前有 1 组跨集合，调整后 0 组。已检查 905 条折外预测和 191 条测试预测。")
    for key, item in result["test_metrics"].items():
        print(f"{key:20} MAE {item['mae_nm']:.2f} nm    RMSE {item['rmse_nm']:.2f} nm    R² {item['r2']:.3f}")
    pair = result["paired_mae_nm"]["forest_no_solvent minus forest"]
    print(f"仅结构减含标签 MAE 为 {pair['mae_reduction_nm']:.2f} nm，"
          f"成对 95% 区间为 [{pair['lower_nm']:.2f}, {pair['upper_nm']:.2f}] nm。")
    case = result["appendix_sample"]
    print(f"附录中两条记录的 MAE 为 {case['two_record_mae_nm']:.2f} nm，"
          f"两次观测之差为 {case['observed_difference_nm']:.0f} nm。")
    print(result["scope"])
