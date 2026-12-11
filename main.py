"""Interactive and batch entry point for Agentic Painter."""

import argparse
import asyncio
import logging
from pathlib import Path
from time import perf_counter

from src.config import MAX_ROUNDS, Config, load_config

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "outputs" / "runs"


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive integer") from None
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


async def draw_request(config: Config, subject: str, args: argparse.Namespace) -> int:
    from src.canvas import Canvas
    from src.conversation_logger import ConversationLogger, redact_text
    from src.execution import AgentExecutionError
    from src.model import create_model
    from src.run_artifacts import RunArtifacts, utc_now
    from src.terminal_renderer import display_png
    from src.workflow import (
        CRITIC_FEEDBACK, TURN_STARTED, WorkflowResult,
        create_workflow, run_workflow, validate_feedback,
    )

    canvas = Canvas()
    secrets = (config.api_key, config.api_base)
    artifacts = RunArtifacts(args.output_dir, redact_text(subject, secrets))
    log = ConversationLogger(artifacts.directory, secrets=secrets)
    start = perf_counter()
    pending_png = None
    print(f"Starting drawing · {artifacts.directory}", flush=True)

    def evaluated_image(callback_context, llm_request) -> None:
        nonlocal pending_png
        pending_png = llm_request.contents[-1].parts[-1].inline_data.data

    def observe(event) -> None:
        nonlocal pending_png
        if event.id in log.seen or event.partial:
            return
        try:
            delta = event.actions.state_delta
            image = None
            if TURN_STARTED in delta:
                if event.author == "Critic":
                    pending_png = None
                round_number = log.round + (event.author == "Painter")
                print(f"Round {round_number} · {event.author}", flush=True)
            if CRITIC_FEEDBACK in delta:
                if pending_png is None or pending_png != canvas.to_png_bytes():
                    log.record_event(event)
                    raise AgentExecutionError("Could not verify the Critic's evaluated canvas.")
                try:
                    image = artifacts.save_round(pending_png)
                except OSError:
                    log.record_event(event)
                    raise
            log.record_event(event, image=image.name if image else None)
            if image:
                feedback = validate_feedback(delta[CRITIC_FEEDBACK])
                print(f"Critic: {feedback.score}/10 · {feedback.decision}")
                for suggestion in feedback.suggestions:
                    print(f"  - {log.safe(suggestion)}")
                display_png(image, width=args.terminal_width, enabled=not args.no_terminal_image)
        except OSError:
            raise AgentExecutionError("Could not write or display a run artifact.") from None

    try:
        log.write("run_started", run_id=artifacts.directory.name)
        log.write("user_request", author="user", messages=[subject])
        workflow = create_workflow(
            canvas, args.max_rounds, painter_model=create_model(config), critic_model=create_model(config)
        )
        critic = workflow.sub_agents[1]
        critic.before_model_callback = [*critic.canonical_before_model_callbacks, evaluated_image]
        result = await run_workflow(workflow, subject, max_model_calls=args.max_model_calls, on_event=observe)
    except Exception:
        result = WorkflowResult(
            max_rounds=args.max_rounds, max_model_calls=args.max_model_calls, error="Could not start the drawing workflow."
        )

    artifact_errors = []
    if result.partial_round:
        try:
            artifacts.save_partial(canvas.to_png_bytes())
        except OSError:
            artifact_errors.append("Could not save partial.png.")
    try:
        log.finish_calls()
        log.write(
            "run_finished", termination_reason=result.termination_reason, error=result.error,
            completed_rounds=result.completed_rounds, partial_round=result.partial_round,
        )
        log.write_markdown()
    except OSError:
        artifact_errors.append("Could not finish the conversation logs.")

    summary = {
        "run_id": artifacts.directory.name, "subject": subject, "model": config.model_id,
        "canvas": {"width": config.canvas_width, "height": config.canvas_height},
        "started_at": artifacts.started_at.isoformat(), "ended_at": utc_now().isoformat(),
        "duration_seconds": round(perf_counter() - start, 3),
        "max_rounds": result.max_rounds, "max_model_calls": result.max_model_calls,
        "completed_painter_turns": result.completed_painter_turns,
        "completed_critic_turns": result.completed_critic_turns,
        "completed_rounds": result.completed_rounds, "partial_round": result.partial_round,
        "started_turns": result.started_turns, "interrupted": result.interrupted,
        "critic_rounds": [
            {"round": index, "score": feedback["score"], "decision": feedback["decision"]}
            for index, feedback in enumerate(
                (event.actions.state_delta[CRITIC_FEEDBACK] for event in result.events
                 if CRITIC_FEEDBACK in event.actions.state_delta), start=1,
            )
        ],
        "tool_calls": {
            "total": sum(log.tool_counts.values()), "by_type": dict(log.tool_counts),
            **{name: log.outcomes[name] for name in ("successful", "failed", "unconfirmed")},
        },
        "termination_reason": result.termination_reason, "error": result.error,
        "artifact_errors": artifact_errors,
        "round_images": [path.name for path in artifacts.round_images],
        "final_image": artifacts.final_image.name if artifacts.final_image else None,
        "partial_image": artifacts.partial_image.name if artifacts.partial_image else None,
    }
    try:
        artifacts.save_summary(log.safe(summary))
    except OSError:
        artifact_errors.append("Could not save run_summary.json.")
    print(f"{result.termination_reason} · {result.completed_rounds} completed rounds · "
          f"{summary['duration_seconds']:.1f} s")
    if result.error:
        print(log.safe(result.error))
    for error in artifact_errors:
        print(error)
    if artifacts.final_image:
        print("Final evaluated artwork")
        display_png(artifacts.final_image, width=args.terminal_width, enabled=not args.no_terminal_image)
    if artifacts.partial_image:
        print(f"Incomplete artwork saved separately to {artifacts.partial_image}")
    print(f"Run directory: {artifacts.directory}")
    return 130 if result.interrupted else 0 if result.succeeded and not artifact_errors else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject")
    parser.add_argument("--max-rounds", type=positive_int, default=MAX_ROUNDS)
    parser.add_argument(
        "--max-model-calls", type=positive_int,
        help="Optional invocation-wide model-call limit (disabled by default).",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--terminal-width", type=positive_int, default=60)
    parser.add_argument("--no-terminal-image", action="store_true")
    args = parser.parse_args()
    if args.max_rounds > MAX_ROUNDS:
        parser.error(f"--max-rounds must be at most {MAX_ROUNDS}")
    if args.subject is not None and not args.subject.strip():
        parser.error("--subject must contain a drawing description")

    logging.disable(logging.CRITICAL)
    try:
        config = load_config()
    except ValueError as error:
        print(error)
        return 1
    import litellm

    litellm.suppress_debug_info = True
    print(f"Agentic Painter · {config.model_id} · {config.canvas_width} × {config.canvas_height} pixels")

    def submit(subject: str) -> int:
        try:
            return asyncio.run(draw_request(config, subject, args))
        except OSError:
            print("Could not create or access the output directory.")
            return 1

    try:
        if args.subject is not None:
            return submit(args.subject)
        while True:
            try:
                subject = input("What would you like me to draw? ").strip()
            except EOFError:
                print()
                return 0
            if subject.lower() in {"exit", "quit"}:
                return 0
            if subject and submit(subject) == 130:
                return 130
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
