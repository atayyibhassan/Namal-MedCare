from typing import Any, List, Optional, Tuple


class MinHeap:
    """Custom Binary Min-Heap priority queue for alert prioritization."""

    def __init__(self):
        self._heap: List[Tuple[Any, Any]] = []

    def push(self, priority: Any, item: Any) -> None:
        self._heap.append((priority, item))
        self._sift_up(len(self._heap) - 1)

    def pop(self) -> Optional[Tuple[Any, Any]]:
        if not self._heap:
            return None
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top

    def peek(self) -> Optional[Tuple[Any, Any]]:
        return self._heap[0] if self._heap else None

    def _sift_up(self, idx: int) -> None:
        while idx > 0:
            parent = (idx - 1) // 2
            if self._heap[idx][0] < self._heap[parent][0]:
                self._heap[idx], self._heap[parent] = self._heap[parent], self._heap[idx]
                idx = parent
            else:
                break

    def _sift_down(self, idx: int) -> None:
        n = len(self._heap)
        while True:
            smallest = idx
            left = 2 * idx + 1
            right = 2 * idx + 2
            if left < n and self._heap[left][0] < self._heap[smallest][0]:
                smallest = left
            if right < n and self._heap[right][0] < self._heap[smallest][0]:
                smallest = right
            if smallest != idx:
                self._heap[idx], self._heap[smallest] = self._heap[smallest], self._heap[idx]
                idx = smallest
            else:
                break

    def clear(self) -> None:
        self._heap.clear()

    def __len__(self) -> int:
        return len(self._heap)
