"""Representative incident evidence selection."""

from collections import defaultdict, deque
from typing import ClassVar

from ai_log_analyzer.log_generator.models import LogEvent, SourcedLogEvent


class EvidenceSelector:
    """Select representative events across incident groups."""

    SEVERITY: ClassVar[dict[str, int]] = {
        "CRITICAL": 0,
        "ERROR": 1,
        "WARN": 2,
        "INFO": 3,
        "DEBUG": 4,
    }

    def select(
        self,
        events: list[LogEvent],
        max_evidence: int = 20,
    ) -> list[LogEvent]:

        if not 1 <= max_evidence <= 200:
            raise ValueError("Invalid evidence limit.")

        groups = defaultdict(list)

        for event in events:
            key = (
                event.level,
                event.service,
                event.error_code or "",
                event.source if isinstance(event, SourcedLogEvent) else None,
            )

            groups[key].append(event)

        keys = sorted(
            groups,
            key=lambda key: (
                self.SEVERITY[key[0]],
                min(e.timestamp for e in groups[key]),
                key[1],
                key[2],
            ),
        )

        queues = deque()

        for key in keys:
            ordered = sorted(
                groups[key],
                key=lambda event: event.timestamp,
            )

            # Alternate earliest and latest evidence.
            pending = deque(ordered)
            representative = deque()

            while pending:
                representative.append(pending.popleft())

                if pending:
                    representative.append(pending.pop())

            queues.append(representative)

        selected = []

        while queues and len(selected) < max_evidence:
            group = queues.popleft()

            selected.append(group.popleft())

            if group:
                queues.append(group)

        return sorted(
            selected,
            key=lambda event: event.timestamp,
        )
