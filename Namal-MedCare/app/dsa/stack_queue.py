from typing import Any, List, Optional


class Stack:
    """Custom LIFO Stack."""

    def __init__(self, max_size: int = 0):
        self._items: List[Any] = []
        self._max_size = max_size

    def push(self, item: Any) -> None:
        self._items.append(item)
        if self._max_size > 0 and len(self._items) > self._max_size:
            self._items.pop(0)

    def pop(self) -> Optional[Any]:
        return self._items.pop() if self._items else None

    def peek(self) -> Optional[Any]:
        return self._items[-1] if self._items else None

    def to_list_newest_first(self) -> List[Any]:
        return list(reversed(self._items))

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


class Queue:
    """Custom FIFO Queue using circular buffer indexing."""

    def __init__(self):
        self._items: List[Any] = []
        self._head: int = 0

    def enqueue(self, item: Any) -> None:
        self._items.append(item)

    def dequeue(self) -> Optional[Any]:
        if self._head >= len(self._items):
            return None
        item = self._items[self._head]
        self._head += 1
        if self._head > 64 and self._head * 2 >= len(self._items):
            self._items = self._items[self._head:]
            self._head = 0
        return item

    def peek(self) -> Optional[Any]:
        return self._items[self._head] if self._head < len(self._items) else None

    def to_list(self) -> List[Any]:
        return self._items[self._head:]

    def clear(self) -> None:
        self._items.clear()
        self._head = 0

    def __len__(self) -> int:
        return len(self._items) - self._head
