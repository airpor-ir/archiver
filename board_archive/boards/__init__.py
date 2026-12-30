"""The flight boards. Each module has ``read(airport, moment, timeout)`` and returns a ``Board``."""

from __future__ import annotations

from datetime import datetime

from ..airports import Airport
from ..flight import Board
from . import fids, kish, qeshm

READERS = {"fids": fids.read, "kish": kish.read, "qeshm": qeshm.read}


def read_board(airport: Airport, moment: datetime, *, timeout: float = 30.0) -> Board:
    return READERS[airport.board](airport, moment, timeout)
