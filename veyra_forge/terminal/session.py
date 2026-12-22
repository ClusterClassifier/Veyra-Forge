"""Live interactive TerminalSession supporting StdioTransport, SocketTransport, and async events."""

from __future__ import annotations

import queue
import socket
import sys
import threading
from typing import Any, Optional, TextIO

from veyra_forge.terminal.dispatcher import CommandDispatcher
from veyra_forge.terminal.formatter import OutputFormatter
from veyra_forge.terminal.parser import CommandParser, ParseError


class StdioTransport:
    """Line-oriented stdin/stdout transport for interactive REPL and scripted stdin piping."""

    def __init__(
        self,
        in_stream: Optional[TextIO] = None,
        out_stream: Optional[TextIO] = None,
    ) -> None:
        self._in = in_stream or sys.stdin
        self._out = out_stream or sys.stdout
        self._lock = threading.Lock()
        self.is_tty = bool(getattr(self._in, "isatty", lambda: False)())

    def write(self, text: str, end: str = "\n") -> None:
        with self._lock:
            self._out.write(text + end)
            self._out.flush()

    def readline(self, prompt: str = "") -> Optional[str]:
        if prompt and self.is_tty:
            self.write(prompt, end="")
        line = self._in.readline()
        if line == "":
            return None
        return line


class SocketTransport:
    """Optional local line-oriented TCP socket transport for future external frontend attachment."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.host = host
        self.port = port
        self._server_sock: Optional[socket.socket] = None
        self._conn: Optional[socket.socket] = None
        self._rfile: Optional[TextIO] = None
        self._wfile: Optional[TextIO] = None
        self._lock = threading.Lock()
        self.is_tty = False

    def open(self) -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))
        srv.listen(1)
        srv.settimeout(1.0)
        self._server_sock = srv

    def accept_client(self, stop_event: threading.Event) -> bool:
        if self._server_sock is None:
            self.open()
        assert self._server_sock is not None
        while not stop_event.is_set():
            try:
                conn, _addr = self._server_sock.accept()
                self._conn = conn
                self._rfile = conn.makefile("r", encoding="utf-8")
                self._wfile = conn.makefile("w", encoding="utf-8")
                return True
            except socket.timeout:
                continue
            except OSError:
                return False
        return False

    def write(self, text: str, end: str = "\n") -> None:
        with self._lock:
            if self._wfile is not None:
                try:
                    self._wfile.write(text + end)
                    self._wfile.flush()
                except OSError:
                    pass

    def readline(self, prompt: str = "") -> Optional[str]:
        if self._rfile is None:
            return None
        try:
            line = self._rfile.readline()
            return None if line == "" else line
        except OSError:
            return None

    def close(self) -> None:
        for obj in (self._rfile, self._wfile, self._conn, self._server_sock):
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass


class TerminalSession:
    """Hosts the live interactive terminal command loop and async event listener."""

    def __init__(
        self,
        *,
        parser: CommandParser,
        dispatcher: CommandDispatcher,
        formatter: OutputFormatter,
        transport: Any,
        watch_events: bool = False,
    ) -> None:
        self.parser = parser
        self.dispatcher = dispatcher
        self.formatter = formatter
        self.transport = transport
        self._watch_events = watch_events
        self._watch_filter: Optional[str] = None
        self._stop_event = threading.Event()
        self._event_thread: Optional[threading.Thread] = None

    def set_mode(self, mode: str) -> None:
        self.formatter.set_mode(mode)

    def set_watch(self, enabled: bool, category_filter: Optional[str] = None) -> None:
        self._watch_events = enabled
        self._watch_filter = category_filter.upper() if category_filter else None

    def stop(self) -> None:
        self._stop_event.set()

    def _event_listener_loop(self) -> None:
        q = self.dispatcher.orchestrator.event_bus.outbound_terminal_queue
        while not self._stop_event.is_set():
            try:
                item = q.get(timeout=0.1)
            except queue.Empty:
                continue
            if item.get("type") != "event":
                continue
            ev_dict = item.get("event", {})
            if self.formatter.mode == "json" or self._watch_events:
                if (
                    self._watch_filter
                    and str(ev_dict.get("category", "")).upper() != self._watch_filter
                ):
                    continue
                self.transport.write(self.formatter.format_async_event(ev_dict))

    def process_line(self, line: str) -> Optional[str]:
        """Parse, dispatch, and format a single command line (useful for batch/test scripts)."""
        parsed = self.parser.parse(line)
        if parsed is None:
            return None
        if isinstance(parsed, ParseError):
            return self.formatter.format_parse_error(parsed)
        res = self.dispatcher.dispatch(parsed)
        return self.formatter.format_result(res)

    def run(self) -> None:
        self._stop_event.clear()
        self._event_thread = threading.Thread(
            target=self._event_listener_loop,
            name="TerminalEventListener",
            daemon=True,
        )
        self._event_thread.start()

        if isinstance(self.transport, SocketTransport):
            if not self.transport.accept_client(self._stop_event):
                return

        try:
            while not self._stop_event.is_set():
                view = self.dispatcher.orchestrator.get_read_view()
                prompt = self.formatter.format_prompt(view)
                try:
                    line = self.transport.readline(prompt)
                except KeyboardInterrupt:
                    self.stop()
                    break
                if line is None:
                    break
                output = self.process_line(line)
                if output:
                    self.transport.write(output)
        finally:
            self._stop_event.set()
            if self._event_thread is not None and self._event_thread.is_alive():
                self._event_thread.join(timeout=1.0)
            if isinstance(self.transport, SocketTransport):
                self.transport.close()
