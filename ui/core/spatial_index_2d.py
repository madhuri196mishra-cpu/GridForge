from __future__ import annotations

from math import floor, isfinite


class UniformGridSpatialIndex2D:
    """Small mutable broad-phase index for scene-space axis-aligned bounds.

    The index stores presentation identities only. Callers remain responsible
    for resolving exact geometry and semantic candidates. Large rectangles are
    kept in an overflow set so one item cannot allocate an unbounded number
    of grid cells.
    """

    DEFAULT_CELL_SIZE = 256.0
    MAX_CELLS_PER_ITEM = 4096

    def __init__(self, *, cell_size: float = DEFAULT_CELL_SIZE) -> None:
        if isinstance(cell_size, bool) or not isinstance(cell_size, (int, float)):
            raise TypeError("cell_size must be numeric")
        if not isfinite(float(cell_size)) or float(cell_size) <= 0.0:
            raise ValueError("cell_size must be finite and greater than zero")
        self._cell_size = float(cell_size)
        self._cells: dict[tuple[int, int], set[int]] = {}
        self._item_cells: dict[int, frozenset[tuple[int, int]]] = {}
        self._overflow: set[int] = set()
        self._bounds: dict[int, tuple[float, float, float, float]] = {}

    @property
    def item_count(self) -> int:
        return len(self._bounds)

    def insert(self, key: int, bounds: tuple[float, float, float, float]) -> None:
        if isinstance(key, bool) or not isinstance(key, int):
            raise TypeError("key must be an integer identity")
        if len(bounds) != 4:
            raise ValueError("bounds must contain x, y, width, and height")
        x, y, width, height = (float(value) for value in bounds)
        if not all(isfinite(value) for value in (x, y, width, height)):
            raise ValueError("bounds must be finite")
        if width < 0.0 or height < 0.0:
            raise ValueError("bounds width and height must not be negative")
        self.remove(key)
        right, bottom = x + width, y + height
        left_cell = floor(x / self._cell_size)
        right_cell = floor(right / self._cell_size)
        top_cell = floor(y / self._cell_size)
        bottom_cell = floor(bottom / self._cell_size)
        cell_count = (right_cell - left_cell + 1) * (bottom_cell - top_cell + 1)
        self._bounds[key] = (x, y, width, height)
        if cell_count > self.MAX_CELLS_PER_ITEM:
            self._overflow.add(key)
            self._item_cells[key] = frozenset()
            return
        cells = frozenset(
            (cell_x, cell_y)
            for cell_x in range(left_cell, right_cell + 1)
            for cell_y in range(top_cell, bottom_cell + 1)
        )
        self._item_cells[key] = cells
        for cell in cells:
            self._cells.setdefault(cell, set()).add(key)

    def remove(self, key: int) -> None:
        self._bounds.pop(key, None)
        self._overflow.discard(key)
        for cell in self._item_cells.pop(key, ()):
            occupants = self._cells.get(cell)
            if occupants is None:
                continue
            occupants.discard(key)
            if not occupants:
                self._cells.pop(cell, None)

    def query(self, bounds: tuple[float, float, float, float]) -> set[int]:
        if len(bounds) != 4:
            raise ValueError("bounds must contain x, y, width, and height")
        x, y, width, height = (float(value) for value in bounds)
        if not all(isfinite(value) for value in (x, y, width, height)):
            raise ValueError("query bounds must be finite")
        if width < 0.0 or height < 0.0:
            raise ValueError("query bounds width and height must not be negative")
        right, bottom = x + width, y + height
        left_cell = floor(x / self._cell_size)
        right_cell = floor(right / self._cell_size)
        top_cell = floor(y / self._cell_size)
        bottom_cell = floor(bottom / self._cell_size)
        cell_count = (right_cell - left_cell + 1) * (bottom_cell - top_cell + 1)
        if cell_count > self.MAX_CELLS_PER_ITEM:
            candidates = set(self._bounds)
        else:
            candidates = set(self._overflow)
            for cell_x in range(left_cell, right_cell + 1):
                for cell_y in range(top_cell, bottom_cell + 1):
                    candidates.update(self._cells.get((cell_x, cell_y), ()))
        return {
            key for key in candidates
            if self._intersects(self._bounds[key], (x, y, width, height))
        }

    @staticmethod
    def _intersects(
        first: tuple[float, float, float, float],
        second: tuple[float, float, float, float],
    ) -> bool:
        ax, ay, aw, ah = first
        bx, by, bw, bh = second
        return (
            ax <= bx + bw
            and ax + aw >= bx
            and ay <= by + bh
            and ay + ah >= by
        )


__all__ = ["UniformGridSpatialIndex2D"]
