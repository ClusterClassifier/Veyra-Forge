"""Veyra Forge backend application entry point, thread supervisor, and controlled shutdown."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from pathlib import Path
from typing import Any, Optional

# Allow running directly as `python3 main.py` from inside veyra_forge/
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from veyra_forge.appliances.registry import AppliancePluginRegistry
from veyra_forge.communication.mqtt_client import MQTTClientAdapter
from veyra_forge.communication.subscriber import MQTTSubscriber
from veyra_forge.configuration.loader import load_config
from veyra_forge.core.interfaces import ConfigurationError, PersistenceError
from veyra_forge.core.orchestrator import (
    SimulationOrchestrator,
    build_world_from_config,
)
from veyra_forge.logs.logging_setup import LoggingController, log_event
from veyra_forge.persistence.checkpoint import CheckpointManager, PersistenceWorker
from veyra_forge.persistence.journal import EventJournal
from veyra_forge.persistence.restore import stage_restore_from_archive
from veyra_forge.persistence.snapshot import capture_immutable_snapshot
from veyra_forge.terminal.dispatcher import CommandDispatcher
from veyra_forge.terminal.formatter import OutputFormatter
from veyra_forge.terminal.parser import CommandParser
from veyra_forge.terminal.session import (
    SocketTransport,
    StdioTransport,
    TerminalSession,
)


def parse_cli_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="veyra_forge",
        description="Veyra Forge — Deterministic Electrical & Appliance Simulation Backend",
    )
    parser.add_argument("--config", type=str, default=None, help="Path to config file or directory")
    parser.add_argument("--restore", type=str, default=None, help="Path to .fhr archive to restore on startup")
    parser.add_argument("--auto-start", action="store_true", help="Start simulation automatically on launch")
    parser.add_argument(
        "--terminal-mode",
        choices=["human", "json"],
        default=None,
        help="Initial terminal output mode",
    )
    parser.add_argument(
        "--terminal-endpoint",
        type=str,
        default=None,
        help="Terminal transport ('stdio' or 'tcp://host:port')",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default=None,
        help="Override logging verbosity",
    )
    parser.add_argument("--seed", type=int, default=None, help="Override master RNG seed")
    return parser.parse_args(argv)


class VeyraForgeApp:
    """Supervises backend threads, terminal session, and lossless controlled shutdown."""

    def __init__(
        self,
        *,
        config_path: Optional[Path] = None,
        restore_path: Optional[Path] = None,
        cli_overrides: Optional[dict[str, Any]] = None,
        auto_start: bool = False,
        terminal_mode: Optional[str] = None,
        terminal_endpoint: Optional[str] = None,
        in_stream: Any = None,
        out_stream: Any = None,
    ) -> None:
        self.config = load_config(config_path, cli_overrides=cli_overrides)
        self.logging_controller = LoggingController(
            log_dir=Path(self.config.logging.log_dir),
            level=self.config.logging.level,
            max_file_bytes=self.config.logging.max_file_bytes,
            backup_count=self.config.logging.backup_count,
            fmt=self.config.logging.format,
            simulation_id=self.config.simulation.simulation_id,
        )
        self.logger = logging.getLogger("veyra_forge.main")

        # Discover built-in appliance plugins
        self.plugin_registry = AppliancePluginRegistry()
        self.plugin_registry.discover_builtin_plugins()

        # Build fresh world or restore validated .fhr archive
        if restore_path is not None:
            world = stage_restore_from_archive(Path(restore_path), self.plugin_registry)
            self.config = world.config
        else:
            world = build_world_from_config(self.config, self.plugin_registry)

        self.logging_controller.update_context(world.simulation_id, world.run_id)

        # Persistence worker
        self.journal = EventJournal(
            Path(self.config.persistence.journal_dir),
            max_bytes=self.config.persistence.journal_max_bytes,
        )
        self.checkpoint_manager = CheckpointManager(
            Path(self.config.persistence.checkpoint_dir),
            max_retained=self.config.persistence.max_retained_checkpoints,
        )
        self.persistence_worker = PersistenceWorker(
            config=self.config.persistence,
            outbound_queue=world.event_bus.outbound_persistence_queue,
            journal=self.journal,
            checkpoint_manager=self.checkpoint_manager,
        )

        # MQTT adapter
        self.mqtt_subscriber = MQTTSubscriber(
            simulation_id=world.simulation_id,
            event_bus=world.event_bus,
            reject_retained_commands=self.config.mqtt.reject_retained_commands,
        )
        self.mqtt_client = MQTTClientAdapter(
            config=self.config.mqtt,
            simulation_id=world.simulation_id,
            outbound_queue=world.event_bus.outbound_mqtt_queue,
            on_message_callback=self.mqtt_subscriber.handle_raw_message,
        )

        # Orchestrator
        self.orchestrator = SimulationOrchestrator(
            world=world,
            plugin_registry=self.plugin_registry,
            persistence_worker=self.persistence_worker,
            mqtt_client=self.mqtt_client,
        )

        # Terminal stack
        mode = terminal_mode or self.config.terminal.default_mode
        endpoint = terminal_endpoint or self.config.terminal.endpoint
        self.parser = CommandParser()
        self.formatter = OutputFormatter(mode=mode)
        self._shutdown_lock = threading.Lock()
        self._is_shut_down = False
        self._checkpoint_on_shutdown = self.config.persistence.checkpoint_on_shutdown

        if endpoint.startswith("tcp://"):
            host_port = endpoint[len("tcp://") :]
            host, port_str = host_port.split(":")
            self.transport: Any = SocketTransport(host=host, port=int(port_str))
        else:
            self.transport = StdioTransport(in_stream=in_stream, out_stream=out_stream)

        self.dispatcher = CommandDispatcher(
            orchestrator=self.orchestrator,
            logging_controller=self.logging_controller,
            on_shutdown=self._request_shutdown_from_terminal,
            on_mode_change=self.formatter.set_mode,
            on_watch_change=self._set_watch,
            command_timeout_s=self.config.terminal.command_timeout_s,
        )
        self.terminal_session = TerminalSession(
            parser=self.parser,
            dispatcher=self.dispatcher,
            formatter=self.formatter,
            transport=self.transport,
            watch_events=self.config.terminal.watch_events_default,
        )
        self._auto_start = auto_start

    def _set_watch(self, enabled: bool, flt: Optional[str]) -> None:
        self.terminal_session.set_watch(enabled, flt)

    def _request_shutdown_from_terminal(self, do_checkpoint: bool) -> None:
        self._checkpoint_on_shutdown = do_checkpoint
        self.terminal_session.stop()

    def start_background_workers(self) -> None:
        self.persistence_worker.start()
        self.mqtt_client.start()
        self.orchestrator.start_thread()
        if self._auto_start:
            self.terminal_session.process_line("start")

    def shutdown(self) -> None:
        with self._shutdown_lock:
            if self._is_shut_down:
                return
            self._is_shut_down = True

        log_event(
            self.logger,
            logging.INFO,
            "Initiating controlled Veyra Forge shutdown",
            component_id="main",
            tick=self.orchestrator.clock.tick,
        )
        self.terminal_session.stop()
        # Stop orchestrator cleanly (completes active tick, refuses new ticks)
        self.orchestrator.stop_thread(timeout_s=5.0)

        # Optional final checkpoint on shutdown
        if self._checkpoint_on_shutdown:
            try:
                snap = capture_immutable_snapshot(self.orchestrator)
                self.checkpoint_manager.create_checkpoint(
                    snap, self.journal, reason="shutdown"
                )
            except Exception as exc:
                log_event(
                    self.logger,
                    logging.WARNING,
                    f"Shutdown checkpoint skipped due to error: {exc}",
                    component_id="main",
                )

        # Drain persistence queue and join
        self.persistence_worker.stop(timeout_s=5.0)
        # Disconnect MQTT cleanly and join
        self.mqtt_client.stop(timeout_s=3.0)
        # Flush and close logs
        self.logging_controller.close()

    def run(self) -> int:
        def _signal_handler(_signum: int, _frame: Any) -> None:
            self.terminal_session.stop()

        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGINT, _signal_handler)
            signal.signal(signal.SIGTERM, _signal_handler)

        self.start_background_workers()
        try:
            self.terminal_session.run()
        finally:
            self.shutdown()
        return 0


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_cli_args(argv)
    overrides: dict[str, Any] = {}
    if args.log_level:
        overrides.setdefault("logging", {})["level"] = args.log_level
    if args.seed is not None:
        overrides.setdefault("simulation", {})["master_seed"] = args.seed

    try:
        app = VeyraForgeApp(
            config_path=Path(args.config) if args.config else None,
            restore_path=Path(args.restore) if args.restore else None,
            cli_overrides=overrides,
            auto_start=args.auto_start,
            terminal_mode=args.terminal_mode,
            terminal_endpoint=args.terminal_endpoint,
        )
        return app.run()
    except (ConfigurationError, PersistenceError) as exc:
        print(f"[FATAL] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[FATAL] Unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
