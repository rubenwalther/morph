"""What the parts of the main program share, for the type checker only.

Every file in this folder is one part of the class Dirigent (orchestrator.py), so each part uses
fields and methods that another part defines. The type checker cannot see that. A part that is
fully typed therefore inherits from Shared, and whatever it uses of the others is declared here.
At run time Shared is an empty class: nothing here can hide a real method or a missing one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import threading

    from ..audio.hearing import Ear
    from ..audio.voice import Voice
    from ..chats.chat_connection import ChatConnection
    from ..common.configuration import Config
    from ..common.event_log import EventLog
    from ..overlay.figure import Figure
    from ..safety.approval_card import ApprovalCard
    from ..safety.routine_permission import Plan
    from ..tasks.everyday import Everyday

    class Shared:
        config: Config
        log: EventLog
        ear: Ear | None
        voice: Voice
        figure: Figure
        approval_card: ApprovalCard
        plan: Plan | None

        _ended: bool
        _open_question: tuple[str, float]
        _sentence_lock: threading.Lock
        _sentence_number: int | None
        _sentence_end_now: float | None
        _sentence_overheard: bool
        _with_key_now: bool
        _last_seen: float
        _awake_from: float
        _awake_until: float

        @property
        def chat(self) -> ChatConnection: ...
        @property
        def everyday(self) -> Everyday: ...
        def reply(self, sentence: str) -> None: ...
        def bubble(self, text: str, red: bool = False, readable: bool = False) -> None: ...
        def fall_silent(self) -> None: ...
        def user_is_talking(self) -> bool: ...
        def is_busy(self) -> bool: ...
        def always_listens(self) -> bool: ...
        def only_important(self) -> bool: ...
        def _ear_should_listen(self) -> bool: ...
        def _surely_the_user(self, sentence: str, own: bool) -> tuple[str, str]: ...
        def _in_a_call(self) -> tuple[str, str]: ...
        def _show_plan_button(self) -> None: ...
        def _could_be_its_own_voice(self, rest: str, since: float, own: bool) -> bool: ...
        def _plan_begins(self, plan: Plan, text: str, stops_before: int | None = None) -> None: ...
else:

    class Shared:
        """Empty on purpose, see above."""
