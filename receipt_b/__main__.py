import argparse
import json
import os
import sys
from pathlib import Path

from .io import read_json, write_json, write_jsonl

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".cache" / "ultralytics"))
os.environ.setdefault("YOLO_AUTOINSTALL", "False")
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")


def parser():
    main = argparse.ArgumentParser(description="Member B: receipt detection/OCR controlled experiments")
    commands = main.add_subparsers(dest="command", required=True)
    env = commands.add_parser("envcheck", help="Inspect versions and optionally import both ML runtimes")
    env.add_argument("--out")
    env.add_argument("--probe", action="store_true")
    validate = commands.add_parser("validate", help="Accept a reviewed A -> B snapshot")
    validate.add_argument("--snapshot", required=True)
    sample = commands.add_parser("validate-sample", help="Check A's first reviewed image/annotation pair, without a dataset freeze")
    sample.add_argument("--image", required=True)
    sample.add_argument("--annotation", required=True)
    sample.add_argument("--out")
    label_studio = commands.add_parser("label-studio", help="Convert a saved B prediction to A's Label Studio prediction format")
    label_studio.add_argument("--prediction", required=True)
    label_studio.add_argument("--task-id", required=True, type=int)
    label_studio.add_argument("--out", required=True)
    freeze = commands.add_parser("freeze", help="Freeze agreed settings, splits and initial weights")
    freeze.add_argument("--config", default="configs/experiment.json")
    freeze.add_argument("--snapshot", required=True)
    freeze.add_argument("--out", required=True)
    select = commands.add_parser("select", help="Freeze 20 sample IDs before A reveals their truth")
    select.add_argument("--protocol", required=True)
    select.add_argument("--branch", choices=["FB", "RD", "UC"], required=True)
    select.add_argument("--round", type=int, required=True)
    select.add_argument("--previous", nargs="*", default=[])
    select.add_argument("--events")
    select.add_argument("--predictions")
    select.add_argument("--model-version")
    select.add_argument("--out", required=True)
    train = commands.add_parser("train", help="Prepare formats, then fine-tune BOTH models from common initial weights")
    train.add_argument("--snapshot", required=True)
    train.add_argument("--protocol", required=True)
    train.add_argument("--branch", choices=["R0", "FB", "RD", "UC"], required=True)
    train.add_argument("--round", type=int, required=True)
    train.add_argument("--selections", nargs="*", default=[])
    train.add_argument("--out", required=True)
    train.add_argument("--device", help="YOLO: cpu or 0; default is the frozen training_runtime")
    train.add_argument("--ocr-device", help="Paddle: cpu or gpu:0; default is the frozen training_runtime")
    train.add_argument("--dry-run", action="store_true", help="Prepare/check only; do not claim trained models")
    bundle = commands.add_parser("bundle", help="Package actual trained models for C")
    bundle.add_argument("--run", required=True)
    bundle.add_argument("--out", required=True)
    bundle.add_argument("--with-onnx", action="store_true")
    final = commands.add_parser("finalize-test", help="Freeze all seven actual model bundles before opening test truth")
    final.add_argument("--protocol", required=True)
    final.add_argument("--bundles", nargs="+", required=True)
    final.add_argument("--out", required=True)
    for name in ("predict", "predict-pool", "evaluate", "benchmark"):
        command = commands.add_parser(name)
        command.add_argument("--bundle", required=True)
        command.add_argument("--backend", choices=["torch", "onnx"], default="torch")
        command.add_argument("--device", default="cpu")
        command.add_argument("--ocr-device", default="cpu")
        command.add_argument("--threads", type=int, default=4)
        command.add_argument("--out", required=True)
        if name == "predict":
            command.add_argument("--image", required=True)
            command.add_argument("--sample-id")
        else:
            command.add_argument("--snapshot", required=True)
        if name in {"evaluate", "benchmark"}:
            command.add_argument("--protocol", required=True)
            command.add_argument("--split", choices=["val", "test"], default="val")
            command.add_argument("--final-lock")
    gate = commands.add_parser("gate", help="Check C's deployment admission using fixed validation only")
    gate.add_argument("--metrics", required=True)
    gate.add_argument("--benchmark", required=True)
    gate.add_argument("--protocol", required=True)
    gate.add_argument("--out", required=True)
    record = commands.add_parser("record", help="Append real measurements to a split-specific CSV ledger")
    record.add_argument("--run", required=True)
    record.add_argument("--metrics", required=True)
    record.add_argument("--benchmark", required=True)
    record.add_argument("--annotation-minutes", type=float)
    record.add_argument("--out", required=True)
    report = commands.add_parser("report", help="Plot only actual measurements and same-budget differences")
    report.add_argument("--ledger", required=True)
    report.add_argument("--out", required=True)
    return main


def dispatch(args):
    if args.command == "envcheck":
        from .environment import environment_report
        return environment_report(args.out, args.probe)
    if args.command == "validate":
        from .dataset import snapshot_summary
        return snapshot_summary(args.snapshot)
    if args.command == "validate-sample":
        from .dataset import validate_reviewed_sample
        result = validate_reviewed_sample(args.image, args.annotation)
        if args.out:
            write_json(args.out, result)
        return result
    if args.command == "label-studio":
        from .label_studio import to_label_studio_prediction
        result = to_label_studio_prediction(read_json(args.prediction), args.task_id)
        write_json(args.out, result)
        return {"output": args.out, "task": result["task"], "model_version": result["model_version"],
                "predicted_regions": len(result["result"]) // 2}
    if args.command == "freeze":
        from .protocol import freeze
        return freeze(args.config, args.snapshot, args.out, ROOT)
    if args.command == "select":
        from .selection import freeze_selection
        return freeze_selection(read_json(args.protocol), args.branch, args.round, args.previous, args.out,
                                args.events, args.predictions, args.model_version)
    if args.command == "train":
        from .training import execute_training, prepare_run
        run = prepare_run(args.snapshot, read_json(args.protocol), args.branch, args.round, args.selections,
                          args.out, ROOT, args.device, args.ocr_device)
        return run if args.dry_run else execute_training(args.out, ROOT)
    if args.command == "bundle":
        from .bundle import build_bundle
        return build_bundle(args.run, args.out, args.with_onnx)
    if args.command == "finalize-test":
        from .bundle import freeze_final_test
        return freeze_final_test(read_json(args.protocol), args.bundles, args.out)
    if args.command == "gate":
        from .evaluation import admission_check
        result = admission_check(read_json(args.metrics), read_json(args.benchmark), read_json(args.protocol))
        write_json(args.out, result)
        return result
    if args.command == "record":
        from .reporting import record_result
        return record_result(args.run, args.metrics, args.benchmark, args.out, args.annotation_minutes)
    if args.command == "report":
        from .reporting import make_report
        return make_report(args.ledger, args.out)
    from .pipeline import ReceiptModel
    model = ReceiptModel(backend=args.backend, detector_device=args.device, ocr_device=args.ocr_device, threads=args.threads)
    model.load_directory(args.bundle)
    if args.command == "predict":
        result = model.predict(args.image, sample_id=args.sample_id)
        write_json(args.out, result)
        # Receipt text is saved locally, not printed into the task/terminal log.
        return {"output": args.out, "prediction_id": result["prediction_id"], "model_version": result["model_version"]}
    if args.command == "predict-pool":
        from .dataset import validate_snapshot
        from .io import local_file
        _, rows = validate_snapshot(args.snapshot)
        predictions = [model.predict(local_file(Path(args.snapshot).resolve().parent, row["image_path"]), sample_id=row["sample_id"])
                       for row in rows if row["usage"] == "pool"]
        write_jsonl(args.out, predictions)
        return {"output": args.out, "candidate_count": len(predictions), "model_version": model.metadata["model_version"]}
    from .evaluation import benchmark_model, evaluate_model
    final = read_json(args.final_lock) if args.final_lock else None
    if args.command == "evaluate":
        return evaluate_model(model, args.snapshot, read_json(args.protocol), args.out, args.split, final)
    return benchmark_model(model, args.snapshot, read_json(args.protocol), args.out, args.split, final)


def main():
    args = parser().parse_args()
    try:
        result = dispatch(args)
    except (ValueError, RuntimeError, FileNotFoundError, FileExistsError, ImportError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    if args.command == "envcheck" and args.probe and not result["training_runtime_ready"]:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
