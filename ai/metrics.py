import numpy as np


def confusion_matrix(targets, preds, n_classes):
    matrix = np.zeros((n_classes, n_classes), dtype=int)
    for t, p in zip(targets, preds):
        matrix[t, p] += 1
    return matrix


def summarize(matrix, classes, normal_name="normal"):
    total = matrix.sum()
    rows = []
    for i, name in enumerate(classes):
        tp = matrix[i, i]
        predicted = matrix[:, i].sum()
        actual = matrix[i, :].sum()
        precision = tp / predicted if predicted else 0.0
        recall = tp / actual if actual else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        rows.append({"class": name, "precision": precision, "recall": recall, "f1": f1, "support": int(actual)})

    result = {
        "accuracy": float(np.trace(matrix) / total) if total else 0.0,
        "per_class": rows,
        "confusion_matrix": matrix.tolist(),
        "classes": list(classes),
    }

    if normal_name in classes:
        n = classes.index(normal_name)
        normal_ok = matrix[n, n]
        damaged_ok = matrix.sum() - matrix[n, :].sum() - matrix[:, n].sum() + matrix[n, n]
        result["damaged_vs_normal_accuracy"] = float((normal_ok + damaged_ok) / total) if total else 0.0
        missed = matrix[:, n].sum() - matrix[n, n]
        damaged_total = matrix.sum() - matrix[n, :].sum()
        result["missed_damage_rate"] = float(missed / damaged_total) if damaged_total else 0.0
    return result


def print_report(result):
    print(f"\naccuracy (แยกประเภท): {result['accuracy']:.3f}")
    if "damaged_vs_normal_accuracy" in result:
        print(f"accuracy (เสียหาย/ไม่เสียหาย): {result['damaged_vs_normal_accuracy']:.3f}")
        print(f"อัตราที่ถนนเสียแต่โมเดลบอกว่าปกติ: {result['missed_damage_rate']:.3f}")
    print(f"\n{'class':<12}{'precision':>10}{'recall':>10}{'f1':>10}{'n':>6}")
    for row in result["per_class"]:
        print(f"{row['class']:<12}{row['precision']:>10.3f}{row['recall']:>10.3f}{row['f1']:>10.3f}{row['support']:>6}")
    print("\nconfusion matrix (แถว = ของจริง, คอลัมน์ = ที่ทาย)")
    classes = result["classes"]
    print(" " * 12 + "".join(f"{c[:10]:>11}" for c in classes))
    for name, row in zip(classes, result["confusion_matrix"]):
        print(f"{name[:11]:<12}" + "".join(f"{v:>11}" for v in row))
