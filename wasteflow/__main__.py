"""CLI for the same application operations exposed over HTTP."""
from argparse import ArgumentParser
from dataclasses import asdict
from datetime import date
import json
from pathlib import Path
import sys

from .models import WasteFlowError
from .service import RunOptions, WasteFlowService


class _Parser(ArgumentParser):
    def error(self, message):
        raise WasteFlowError("invalid_arguments", message)


def main(argv=None) -> int:
    parser = _Parser(prog="python -m wasteflow")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("health")
    for name in ("dataset", "fleet"):
        command = commands.add_parser(name)
        command.add_argument("--mode", choices=("reference", "fixture"), default="reference")
    predict = commands.add_parser("predict")
    predict.add_argument("--day-type", choices=("Weekday", "Weekend"), required=True)
    run = commands.add_parser("run")
    run.add_argument("--mode", choices=("ann", "reference", "fixture"), default="ann")
    run.add_argument("--day-type", choices=("Weekday", "Weekend"))
    run.add_argument("--reference-date", type=date.fromisoformat)
    run.add_argument("--seed", type=int, default=42)
    experiment = commands.add_parser("experiment")
    experiment.add_argument("--kind", choices=("baselines", "prediction", "robustness", "sensitivity"), default="baselines")
    experiment.add_argument("--mode", choices=("fixture", "ann_fixture", "ann", "reference"), default="fixture")
    experiment.add_argument("--day-type", choices=("Weekday", "Weekend"))
    experiment.add_argument("--reference-date", type=date.fromisoformat)
    experiment.add_argument("--seed", action="append", type=int)
    experiment.add_argument("--parameter")
    experiment.add_argument("--level", action="append", type=json.loads, default=[])
    experiment.add_argument("--output", type=Path)
    service = WasteFlowService.from_env()
    exit_code = 0
    try:
        args = parser.parse_args(argv)
        match args.command:
            case "health":
                result = service.health()
            case "dataset":
                result = service.metadata(args.mode)
            case "fleet":
                result = service.fleet(args.mode)
            case "predict":
                result = service.predict(args.day_type)
            case "run":
                result = service.run(RunOptions(args.mode, args.seed, args.day_type, args.reference_date)).result
                exit_code = {"completed": 0, "partial": 3, "unserved": 3, "invalid": 4}[result.state]
            case "experiment":
                from .analytics import Scenario
                from .experiments import ExperimentSpec, report_csv, report_html, report_json, run_experiment

                scenario = Scenario(args.mode, args.day_type, args.reference_date)
                result = run_experiment(service, ExperimentSpec(scenario, args.kind, tuple(args.seed or (42, 43, 44)),
                                                                args.parameter, tuple(args.level)))
                if args.output is not None:
                    args.output.mkdir(parents=True, exist_ok=True)
                    for suffix, writer in (("json", report_json), ("csv", report_csv), ("html", report_html)):
                        (args.output / f"{args.kind}.{suffix}").write_text(writer(result), encoding="utf-8")
                    print(json.dumps({"experiment_id": result.experiment_id, "trials": len(result.trials),
                                      "state": result.state, "output_directory": str(args.output)}))
                    return 0
    except WasteFlowError as exc:
        print(json.dumps({"error": {"code": exc.code, "message": str(exc), "fields": []}}), file=sys.stderr)
        return 2
    print(json.dumps(asdict(result), allow_nan=False, default=date.isoformat, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
