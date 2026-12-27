"""Owned input + interruptible waiting for gather route execution.

Every held key/mouse button is owned by an :class:`OwnedInput`.  Its
``release_all`` is called in the executor's finally block even after a stop or
an exception.  New inputs are refused once ``sc.stop`` is set; releasing
already-held inputs is the only operation allowed after a stop.
"""
from __future__ import annotations

from typing import Any, Callable

from sc import stop as _stop


def sleep_interruptible(io: Any, ms: float, *, stop_mod=_stop,
                        slice_ms: float = 100.0) -> None:
    """Sleep ``ms`` in short slices, checking stop before/after every slice."""
    import time as _time
    total = max(0.0, float(ms))
    end = float(io.now()) + total
    while True:
        stop_mod.check()
        remaining = end - float(io.now())
        if remaining <= 1e-9:
            break
        io.sleep_slice(min(float(slice_ms), remaining))
        if total and float(io.now()) <= end - total and not getattr(io, "_virtual_clock", False):
            # Non-virtual IO whose clock did not move: never spin forever in a
            # production loop; fall back to a tiny real sleep step.
            _time.sleep(min(0.02, slice_ms / 1000.0))
    stop_mod.check()


class OwnedInput:
    """Track and release every input this executor sends.

    ``io`` protocol:
      key_down(key), release_key(key), mouse_down(button), release_mouse(button),
      move_rel(dx,dy)
    ``sleep_ms`` must be interruptible (the engine passes its checked sleeper).
    ``on_event(kind, **payload)`` is called after successful dispatch/release
    so the run journal records actual inputs, not intentions.
    """

    def __init__(self, io: Any, sleep_ms: Callable[[float], None],
                 on_event: Callable[..., None] | None = None,
                 stop_mod=_stop):
        self.io = io
        self._sleep_ms = sleep_ms
        self._on_event = on_event
        self.stop_mod = stop_mod
        self.held_keys: list[str] = []
        self.held_buttons: list[str] = []
        self.release_errors: list[str] = []

    def _event(self, kind: str, **payload) -> None:
        if self._on_event is None:
            return
        try:
            self._on_event(kind, **payload)
        except Exception:  # noqa: BLE001 — logging must not prevent releasing input
            pass

    def _check_new_input(self) -> None:
        self.stop_mod.check()

    # ------------------------------------------------------------ keyboard
    def tap(self, key: str, hold_ms: float = 60.0) -> None:
        """Press and hold ``key`` for hold_ms; always release in finally."""
        self._check_new_input()
        self.io.key_down(key)
        self.held_keys.append(key)
        self._event("input_down", key=key, input="key", hold_ms=float(hold_ms))
        try:
            self._sleep_ms(max(0.0, float(hold_ms)))
        finally:
            self._release_key(key, emit=True)

    hold = tap

    def _release_key(self, key: str, *, emit: bool = True) -> None:
        try:
            self.io.release_key(key)
            if key in self.held_keys:
                self.held_keys.remove(key)
            if emit:
                self._event("input_up", key=key, input="key")
        except Exception as e:  # noqa: BLE001
            self.release_errors.append(f"release_key {key}: {type(e).__name__}: {e}")
            self._event("release_error", key=key, input="key", error=str(e))

    # ------------------------------------------------------------ mouse
    def mouse_down(self, button: str) -> None:
        """Press and retain a mouse button until a matching ``mouse_up``.

        Unlike :meth:`mouse_hold`, this lets a caller observe OCR/evidence
        while the button is still down.  The button is tracked in
        ``held_buttons`` so ``release_all`` still covers exceptions/stops.
        """
        self._check_new_input()
        self.io.mouse_down(button)
        self.held_buttons.append(button)
        self._event("input_down", key=button, input="mouse")

    def mouse_up(self, button: str) -> None:
        """Release a button retained by :meth:`mouse_down` (idempotent)."""
        if button in self.held_buttons:
            self._release_mouse(button, emit=True)

    def mouse_hold(self, button: str, hold_ms: float) -> None:
        """Hold a mouse button for hold_ms; always release in finally."""
        self._check_new_input()
        self.io.mouse_down(button)
        self.held_buttons.append(button)
        self._event("input_down", key=button, input="mouse", hold_ms=float(hold_ms))
        try:
            self._sleep_ms(max(0.0, float(hold_ms)))
        finally:
            self._release_mouse(button, emit=True)

    def _release_mouse(self, button: str, *, emit: bool = True) -> None:
        try:
            self.io.release_mouse(button)
            if button in self.held_buttons:
                self.held_buttons.remove(button)
            if emit:
                self._event("input_up", key=button, input="mouse")
        except Exception as e:  # noqa: BLE001
            self.release_errors.append(f"release_mouse {button}: {type(e).__name__}: {e}")
            self._event("release_error", key=button, input="mouse", error=str(e))

    def move_rel(self, dx: int, dy: int) -> None:
        self._check_new_input()
        self.io.move_rel(int(dx), int(dy))
        self._event("input_move_rel", dx=int(dx), dy=int(dy))

    # ------------------------------------------------------------ cleanup
    def release_all(self) -> None:
        """Release every held key/button; safe to call after StopRequested."""
        for key in reversed(list(self.held_keys)):
            self._release_key(key, emit=True)
        for button in reversed(list(self.held_buttons)):
            self._release_mouse(button, emit=True)
        # Defensive: lists are source of truth; do not attempt unreported inputs.
        self.held_keys.clear()
        self.held_buttons.clear()

    @property
    def has_held(self) -> bool:
        return bool(self.held_keys or self.held_buttons)
