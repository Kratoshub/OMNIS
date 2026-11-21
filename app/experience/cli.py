import argparse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="omnis", description="OMNIS agent interface")
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--project-id")
    parser.add_argument("command", nargs="?")
    return parser


def run_cli(agent_cli, argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command:
        for event in agent_cli.run_once(args.user_id, args.command, args.project_id):
            print(f"[{event.event_type}] {event.message}")
    else:
        agent_cli.run_interactive(args.user_id, args.project_id)
    return 0
