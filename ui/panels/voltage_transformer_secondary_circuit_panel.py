# ============================================================
# GridForge V2 — PT/CVT Physical Secondary Circuit Editor
# ============================================================
"""Application-backed authoring and Properties projection for PT/CVT circuits."""
from __future__ import annotations

from typing import Any
from threading import get_ident

from core.application.events import InstrumentationWiringChanged, ProjectClosed, ProjectLoaded, ProjectTransitionFailed
from core.model.instrument_wiring import (
    VoltageTransformerKind,
    VoltageTransformerSecondaryCircuit,
    VoltageTransformerSecondaryState,
    WiringTerminalReference,
)
from ui.projection.projection_state import active_project_document_scope, projection_target_scope
from ui.core.qt import (
    QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout, QWidget, QPainter, QColor, QPen, Qt, Signal,
)


class PTCVTSecondarySchematic(QWidget):
    """Read-only schematic projection of one authoritative PT/CVT wiring record."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PTCVTSecondarySchematic")
        self.setMinimumHeight(245)
        self._record: dict[str, Any] = {}
        self._inventory: Any | None = None
        self._kind = "PT"
        self._hit_regions: list[tuple[tuple[int, int, int, int], str, str]] = []
        self._selected: tuple[str, str] | None = None
        self.on_selection_changed: Any | None = None

    def clear_selection(self, message: str | None = None) -> None:
        """Invalidate selected identities and hit targets before replacing the projection."""
        self._selected = None
        self._hit_regions.clear()
        self.update()
        if callable(self.on_selection_changed):
            self.on_selection_changed(
                message or "Select a winding terminal, carrier, fuse or earth symbol to inspect its physical route and references."
            )

    def set_circuit(self, record: dict[str, Any], inventory: Any, kind: str) -> None:
        self._record = dict(record)
        self._inventory = inventory
        self._kind = kind
        self.clear_selection()

    @staticmethod
    def _state_color(value: Any) -> QColor:
        state = getattr(value, "value", value)
        if str(state) == "CLOSED":
            return QColor("#23865B")
        if str(state) == "OPEN":
            return QColor("#C17A19")
        return QColor("#A64B4B")

    def _register_hit(self, x: float, y: float, width: float, height: float, kind: str, identity: str) -> None:
        self._hit_regions.append(((int(x), int(y), int(x + width), int(y + height)), kind, identity))

    def mousePressEvent(self, event: Any) -> None:
        x, y = int(event.position().x()), int(event.position().y())
        for (left, top, right, bottom), kind, identity in reversed(self._hit_regions):
            if left <= x <= right and top <= y <= bottom:
                self._selected = (kind, identity)
                if callable(self.on_selection_changed):
                    self.on_selection_changed(self.describe_selection())
                self.update()
                return
        super().mousePressEvent(event)

    @staticmethod
    def _field(value: Any, name: str, default: Any = None) -> Any:
        return value.get(name, default) if isinstance(value, dict) else getattr(value, name, default)

    def _trace_route(self, leg: str) -> str:
        """Render canonical route records; engineering findings come from Core."""
        if self._inventory is None:
            return "Trace unavailable: authoritative inventory is not loaded."
        route_key = "a_carrier_ids" if leg == "A" else "b_carrier_ids"
        destination_key = (
            "a_destination_terminal_point_id"
            if leg == "A" else "b_destination_terminal_point_id"
        )
        source_key = "secondary_a_terminal" if leg == "A" else "secondary_b_terminal"
        source = self._record.get(source_key)

        def identity(value: Any) -> tuple[str, str, str | None]:
            point = self._field(value, "terminal_point_id")
            return (
                str(self._field(value, "equipment_id", "")),
                str(self._field(value, "terminal_role", "")),
                str(point) if point is not None else None,
            )

        def label(value: Any) -> str:
            equipment_id, role, point_id = identity(value)
            return f"{equipment_id}/{role} · point {point_id or 'not assigned'}"

        carriers = {
            str(self._field(item, "id")): item
            for item in (*self._inventory.cores, *self._inventory.panel_wires)
        }
        lines = [
            f"TERMINAL TRACE — leg {leg}",
            f"Source terminal: {label(source) if source is not None else 'unavailable'}",
        ]
        for index, carrier_id in enumerate(
            tuple(str(value) for value in self._record.get(route_key, ())), 1
        ):
            carrier = carriers.get(carrier_id)
            if carrier is None:
                lines.append(f"{index}. Carrier {carrier_id}: not present in this read-model snapshot.")
                continue
            lifecycle = self._field(carrier, "lifecycle_status", "UNKNOWN")
            lines.append(f"{index}. Carrier {carrier_id} · {self._field(carrier, 'tag', carrier_id)} · {lifecycle}")
            path = tuple(self._field(carrier, "terminal_path", ()))
            for segment_index, (left, right) in enumerate(zip(path, path[1:]), 1):
                wanted = frozenset((identity(left), identity(right)))
                matching_hops = tuple(
                    hop for hop in self._inventory.connection_hops
                    if str(self._field(hop, "carrier_id")) == carrier_id
                    and frozenset((
                        identity(self._field(hop, "from_terminal")),
                        identity(self._field(hop, "to_terminal")),
                    )) == wanted
                )
                lines.append(
                    f"  {segment_index}. {label(left)} → {label(right)}"
                )
                if not matching_hops:
                    lines.append("     No physical-hop record is present in this projection.")
                else:
                    for hop in matching_hops:
                        lines.append(
                            "     Physical hop "
                            f"{self._field(hop, 'id')} · "
                            f"{self._field(hop, 'lifecycle_status', 'UNKNOWN')}"
                        )

        if leg == str(self._record.get("fused_leg") or "").upper():
            fuse_id = str(self._record.get("fuse_accessory_id") or "")
            fuse = next(
                (
                    item for item in self._inventory.terminal_accessories
                    if str(self._field(item, "id")) == fuse_id
                ),
                None,
            )
            if fuse is None:
                lines.append(f"Fuse accessory {fuse_id or 'unidentified'}: not present in this projection.")
            else:
                kind = self._field(fuse, "kind", "UNKNOWN")
                state = self._field(fuse, "state", "UNKNOWN")
                lines.append(
                    f"Fuse accessory {fuse_id}: "
                    f"{getattr(kind, 'value', kind)} · {getattr(state, 'value', state)}"
                )
                lines.append(
                    "Declared fuse points: "
                    f"{self._record.get('fuse_input_terminal_point_id')} → "
                    f"{self._record.get('fuse_output_terminal_point_id')}"
                )

        earth_id = str(self._record.get("earth_accessory_id") or "")
        earth = next(
            (
                item for item in self._inventory.terminal_accessories
                if str(self._field(item, "id")) == earth_id
            ),
            None,
        )
        if earth is None:
            lines.append(f"Protective-earth accessory {earth_id or 'unidentified'}: not present in this projection.")
        else:
            kind = self._field(earth, "kind", "UNKNOWN")
            state = self._field(earth, "state", "UNKNOWN")
            lines.append(
                f"Protective-earth accessory {earth_id}: "
                f"{getattr(kind, 'value', kind)} · {getattr(state, 'value', state)}"
            )
            lines.append(
                "Declared PE points: "
                f"{self._record.get('earth_secondary_terminal_point_id')} → "
                f"{self._record.get('earth_pe_terminal_point_id')}"
            )

        lines.append(
            "Declared destination terminal point: "
            f"{self._record.get(destination_key) or 'unavailable'}"
        )
        status, findings = self._diagnostic_summary()
        lines.append(f"Core validation: {status} · {findings}")
        lines.append("Physical connectivity and accessory validity are determined by Core diagnostics.")
        return "\n".join(lines)

    def _diagnostic_targets(self) -> tuple[tuple[str, str, str], ...]:
        """Project Core-owned diagnostic targets without reclassifying engineering state."""
        if self._inventory is None or not self._record:
            return ()
        diagnostics = getattr(self._inventory, "voltage_transformer_secondary_diagnostics", None)
        if diagnostics is None:
            return ()
        circuit_id = str(self._record.get("id") or "")
        matches = tuple(
            item for item in diagnostics
            if str(self._field(item, "circuit_id", "")) == circuit_id
        )
        if len(matches) != 1:
            return ()
        findings = tuple(self._field(matches[0], "findings", ()))
        targets: list[tuple[str, str, str]] = []
        for finding in findings:
            code = str(self._field(finding, "code", "")).strip()
            kind = str(self._field(finding, "target_kind", "")).strip()
            identity = str(self._field(finding, "target_id", "")).strip()
            if code and kind in {"accessory", "carrier", "circuit"} and identity:
                targets.append((code, kind, identity))
        return tuple(targets)

    def _diagnostic_summary(self) -> tuple[str, str]:
        """Read the Core validation projection; never classify physical wiring in the UI."""
        if self._inventory is None or not self._record:
            return "UNKNOWN", "Authoritative wiring inventory or circuit record is unavailable."
        diagnostics = getattr(self._inventory, "voltage_transformer_secondary_diagnostics", None)
        if diagnostics is None:
            return "UNKNOWN", "Core PT/CVT diagnostic projection is unavailable."
        circuit_id = str(self._record.get("id") or "")
        matches = tuple(
            item for item in diagnostics
            if str(self._field(item, "circuit_id", "")) == circuit_id
        )
        if len(matches) != 1:
            return "UNKNOWN", "Core PT/CVT diagnostic record is missing or ambiguous."
        diagnostic = matches[0]
        status = str(self._field(diagnostic, "status", "UNKNOWN"))
        findings = tuple(self._field(diagnostic, "findings", ()))
        details = ", ".join(
            str(self._field(item, "code", "UNKNOWN"))
            for item in findings
        ) or "No Core structural findings."
        return status, details

    def describe_selection(self) -> str:
        if self._selected is None or self._inventory is None:
            return "Select a carrier, fuse or earth symbol to inspect its physical references."
        kind, identity = self._selected
        if kind == "circuit":
            if str(self._record.get("id") or "") != identity:
                return f"Circuit {identity}: unavailable in the current selection."
            status, findings = self._diagnostic_summary()
            return f"Circuit: {identity}\\nDeclared state: {self._record.get('state')}\\nStructural diagnostic: {status}\\nFindings: {findings}"
        if kind == "terminal":
            matches = []
            for leg, source_key, route_key in (("A", "secondary_a_terminal", "a_carrier_ids"), ("B", "secondary_b_terminal", "b_carrier_ids")):
                source = self._record.get(source_key)
                if source is not None:
                    source_identity = (str(self._field(source, "equipment_id", "")), str(self._field(source, "terminal_role", "")), str(self._field(source, "terminal_point_id")) if self._field(source, "terminal_point_id") is not None else None)
                    if repr(source_identity) == identity:
                        matches.append(leg)
                carrier_index = {str(self._field(item, "id")): item for item in tuple(self._inventory.cores) + tuple(self._inventory.panel_wires)}
                for carrier_id in self._record.get(route_key, ()):
                    carrier = carrier_index.get(str(carrier_id))
                    if carrier is None:
                        continue
                    for terminal in self._field(carrier, "terminal_path", ()):
                        terminal_identity = (str(self._field(terminal, "equipment_id", "")), str(self._field(terminal, "terminal_role", "")), str(self._field(terminal, "terminal_point_id")) if self._field(terminal, "terminal_point_id") is not None else None)
                        if repr(terminal_identity) == identity:
                            matches.append(leg)
            if not matches:
                return "Selected terminal is not present in either declared secondary route."
            return "\n\n".join(self._trace_route(leg) for leg in dict.fromkeys(matches))
        if kind == "hop":
            hop = next(
                (item for item in self._inventory.connection_hops if str(self._field(item, "id")) == identity),
                None,
            )
            if hop is None:
                return f"Physical connection hop {identity}: unavailable in the current inventory."
            carrier_id = str(self._field(hop, "carrier_id", ""))
            carrier_index = {str(self._field(item, "id")): item for item in tuple(self._inventory.cores) + tuple(self._inventory.panel_wires)}
            carrier = carrier_index.get(carrier_id)
            route_trace = ""
            for leg, route_key in (("A", "a_carrier_ids"), ("B", "b_carrier_ids")):
                if carrier_id in tuple(str(value) for value in self._record.get(route_key, ())):
                    route_trace = self._trace_route(leg)
                    break
            left = self._field(hop, "from_terminal")
            right = self._field(hop, "to_terminal")
            return "\\n".join((
                route_trace,
                f"Physical hop: {identity}",
                f"Carrier: {carrier_id} · {self._field(carrier, 'tag', carrier_id)}",
                f"Lifecycle: {self._field(hop, 'lifecycle_status', 'UNKNOWN')}",
                f"From: {self._field(left, 'equipment_id', 'unavailable')}/{self._field(left, 'terminal_role', 'unavailable')} · point {self._field(left, 'terminal_point_id', 'unassigned')}",
                f"To: {self._field(right, 'equipment_id', 'unavailable')}/{self._field(right, 'terminal_role', 'unavailable')} · point {self._field(right, 'terminal_point_id', 'unassigned')}",
                "Identity is resolved from the canonical physical-hop record, not the rendered route position.",
            )).strip()
        if kind == "carrier":
            trace = ""
            for leg, route_key in (("A", "a_carrier_ids"), ("B", "b_carrier_ids")):
                if identity in tuple(str(item) for item in self._record.get(route_key, ())):
                    trace = self._trace_route(leg)
                    break
            carriers = tuple(self._inventory.cores) + tuple(self._inventory.panel_wires)
            carrier = next((item for item in carriers if str(self._field(item, "id")) == identity), None)
            if carrier is None:
                return f"Carrier {identity}: unavailable in the current inventory."
            path = tuple(self._field(carrier, "terminal_path", ()))
            hops = [item for item in self._inventory.connection_hops if str(self._field(item, "carrier_id")) == identity]
            lines = ([trace] if trace else []) + [
                f"Carrier: {self._field(carrier, 'tag', self._field(carrier, 'core_tag', identity))} [{identity}]",
                f"Type: {'Cable core' if carrier in self._inventory.cores else 'Panel wire'} · Lifecycle: {self._field(carrier, 'lifecycle_status', 'UNKNOWN')}",
                f"Role: {self._field(carrier, 'role', 'unavailable')} · Physical path terminals: {len(path)}",
            ]
            for index, terminal in enumerate(path, 1):
                lines.append(
                    f"{index}. {self._field(terminal, 'designation', 'designation unavailable')} — "
                    f"{self._field(terminal, 'equipment_id', 'equipment unavailable')}/"
                    f"{self._field(terminal, 'terminal_role', 'role unavailable')} · "
                    f"terminal point {self._field(terminal, 'terminal_point_id', 'not assigned')}"
                )
            lines.append(f"Physical connection hops: {len(hops)}")
            for hop in hops:
                lines.append(
                    f"• {self._field(hop, 'id')} · {self._field(hop, 'lifecycle_status')} · "
                    f"{self._field(self._field(hop, 'from_terminal'), 'designation')} → "
                    f"{self._field(self._field(hop, 'to_terminal'), 'designation')}"
                )
            return "\n".join(lines)
        accessories = tuple(self._inventory.terminal_accessories)
        accessory = next((item for item in accessories if str(self._field(item, "id")) == identity), None)
        if accessory is None:
            return f"Accessory {identity}: unavailable in the current inventory."
        points = {str(self._field(item, "id")): item for item in self._inventory.terminal_points}
        blocks = {str(self._field(item, "id")): item for item in self._inventory.terminal_blocks}
        block = blocks.get(str(self._field(accessory, "terminal_block_id")))
        lines = [
            f"Accessory: {self._field(accessory, 'tag', identity)} [{identity}]",
            f"Kind: {self._field(accessory, 'kind')} · State: {self._field(accessory, 'state')}",
            f"Terminal block: {self._field(block, 'tag', 'unavailable')} · Panel: {self._field(block, 'panel_id', 'unavailable')} · Location: {self._field(block, 'location', 'unavailable')}",
            "Terminal points:",
        ]
        for point_id in self._field(accessory, "terminal_point_ids", ()):
            point = points.get(str(point_id))
            lines.append(
                f"• {self._field(point, 'terminal_number', 'missing')} / "
                f"{self._field(point, 'designation', 'terminal point unavailable')} [{point_id}]"
            )
        pairs = self._field(accessory, "conductive_pairs", ())
        active = self._field(accessory, "active_conductive_pairs", ())
        lines.append(f"Declared conductive pairs: {pairs}")
        lines.append(f"Active conductive pairs: {active}")
        return "\n".join(lines)

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._hit_regions.clear()
        painter.setPen(QPen(QColor("#8793A1"), 1))
        painter.drawRect(0, 0, max(1, self.width() - 1), max(1, self.height() - 1))
        if not self._record or self._inventory is None:
            painter.setPen(QColor("#A64B4B"))
            painter.drawText(16, 30, "Circuit schematic unavailable — authoritative inventory not loaded.")
            painter.end()
            return

        record = self._record
        points = {str(item.get("id")): item for item in self._inventory.terminal_points if item.get("id")}
        blocks = {str(item.get("id")): item for item in self._inventory.terminal_blocks if item.get("id")}
        accessories = {str(item.get("id")): item for item in self._inventory.terminal_accessories if item.get("id")}

        def point_label(point_id: str) -> str:
            point = points.get(point_id)
            if point is None:
                return f"{point_id} [missing]"
            block = blocks.get(str(point.get("terminal_block_id")))
            prefix = str(block.get("tag") or block.get("id")) if block else "Block unavailable"
            return f"{prefix}:{point.get('terminal_number')}"

        def draw_box(x: float, y: float, box_width: float, height: float, label: str, color: QColor) -> None:
            painter.setPen(QPen(color, 1.6))
            painter.drawRect(int(x), int(y), int(box_width), int(height))
            painter.setPen(QColor("#263442"))
            painter.drawText(int(x + 4), int(y + height / 2 + 4), label)

        width = max(360, self.width())
        fuse_record = accessories.get(str(record.get("fuse_accessory_id") or ""))
        earth_record = accessories.get(str(record.get("earth_accessory_id") or ""))
        fuse_state = getattr(fuse_record.get("state"), "value", fuse_record.get("state")) if fuse_record else "UNAVAILABLE"
        earth_state = getattr(earth_record.get("state"), "value", earth_record.get("state")) if earth_record else "UNAVAILABLE"
        circuit_state = str(getattr(record.get("state"), "value", record.get("state") or "UNKNOWN"))
        fused_leg = str(record.get("fused_leg") or "").upper()
        diagnostic_status, diagnostic_findings = self._diagnostic_summary()
        if diagnostic_status == "HEALTHY":
            route_color = QColor("#23865B")
        elif diagnostic_status in {"ISOLATED", "OPEN_FUSE"}:
            route_color = QColor("#C17A19")
        else:
            route_color = QColor("#A64B4B")
        painter.setPen(QColor("#263442"))
        painter.drawText(12, 20, f"{self._kind} {record.get('transformer_id')}  ·  Phase {record.get('phase')}  ·  Declared {circuit_state}")
        painter.setPen(self._state_color("CLOSED" if diagnostic_status == "HEALTHY" else "OPEN" if diagnostic_status in {"ISOLATED", "OPEN_FUSE"} else "UNKNOWN"))
        painter.drawText(12, 38, f"Structural diagnostic: {diagnostic_status} — {diagnostic_findings}")
        for leg, route_key, dest_key, y in (
            ("A", "a_carrier_ids", "a_destination_terminal_point_id", 55),
            ("B", "b_carrier_ids", "b_destination_terminal_point_id", 112),
        ):
            carriers = tuple(str(item) for item in record.get(route_key, ()))
            role = (f"secondary_{'a' if leg == 'A' else 'b'}" if self._kind == "PT" else ("X1" if leg == "A" else "X2"))
            painter.setPen(QColor("#263442"))
            painter.drawText(12, y - 8, f"{leg}  {record.get('transformer_id')}:{role}")
            source_reference = record.get("secondary_a_terminal" if leg == "A" else "secondary_b_terminal")
            if source_reference is not None:
                source_identity = (str(self._field(source_reference, "equipment_id", "")), str(self._field(source_reference, "terminal_role", "")), str(self._field(source_reference, "terminal_point_id")) if self._field(source_reference, "terminal_point_id") is not None else None)
                self._register_hit(8, y - 23, 170, 18, "terminal", repr(source_identity))
                if self._selected == ("terminal", repr(source_identity)):
                    painter.setPen(QPen(QColor("#2457C5"), 2.0))
                    painter.drawRect(8, y - 23, 170, 18)
            painter.drawText(int(width - 132), y - 8, point_label(str(record.get(dest_key) or "")))
            route_ids = tuple(str(item) for item in record.get(route_key, ()))
            if route_ids:
                carrier_index = {str(self._field(item, "id")): item for item in tuple(self._inventory.cores) + tuple(self._inventory.panel_wires)}
                final_carrier = carrier_index.get(route_ids[-1])
                final_path = tuple(self._field(final_carrier, "terminal_path", ())) if final_carrier is not None else ()
                if final_path:
                    terminal = final_path[-1]
                    terminal_identity = (str(self._field(terminal, "equipment_id", "")), str(self._field(terminal, "terminal_role", "")), str(self._field(terminal, "terminal_point_id")) if self._field(terminal, "terminal_point_id") is not None else None)
                    if terminal_identity[2] == str(record.get(dest_key) or ""):
                        self._register_hit(width - 138, y - 23, 136, 18, "terminal", repr(terminal_identity))
                        if self._selected == ("terminal", repr(terminal_identity)):
                            painter.setPen(QPen(QColor("#2457C5"), 2.0))
                            painter.drawRect(int(width - 138), y - 23, 136, 18)
            start_x, end_x = 14.0, float(width - 140)
            available = max(100.0, end_x - start_x)
            box_width = min(104.0, max(58.0, available / max(1, len(carriers)) - 8.0))
            gap = max(5.0, (available - len(carriers) * box_width) / max(1, len(carriers) + 1))
            cursor = start_x
            fuse_input_id = str(record.get("fuse_input_terminal_point_id") or "") if leg == fused_leg else ""
            fuse_output_id = str(record.get("fuse_output_terminal_point_id") or "") if leg == fused_leg else ""
            carrier_lookup = {str(self._field(item, "id")): item for item in tuple(self._inventory.cores) + tuple(self._inventory.panel_wires)}
            for carrier_id in carriers:
                painter.setPen(QPen(route_color, 2))
                painter.drawLine(int(cursor), y + 12, int(cursor + gap), y + 12)
                cursor += gap
                carrier_record = carrier_lookup.get(carrier_id)
                terminal_path = tuple(self._field(carrier_record, "terminal_path", ())) if carrier_record is not None else ()
                endpoint_points = {str(self._field(terminal, "terminal_point_id")) for terminal in ((terminal_path[0], terminal_path[-1]) if terminal_path else ())}
                endpoint_mark = " · ".join(mark for point_id, mark in ((fuse_input_id, "FUSE IN"), (fuse_output_id, "FUSE OUT")) if point_id and point_id in endpoint_points)
                draw_box(cursor, y, box_width, 25, (carrier_id[:12] + ((" [" + endpoint_mark + "]") if endpoint_mark else ""))[:25], QColor("#9A6A32") if endpoint_mark else QColor("#4E718F"))
                self._register_hit(cursor, y, box_width, 25, "carrier", carrier_id)
                if self._selected == ("carrier", carrier_id):
                    painter.setPen(QPen(QColor("#2457C5"), 2.5))
                    painter.drawRect(int(cursor), y, int(box_width), 25)
                cursor += box_width
            painter.setPen(QPen(route_color, 2))
            painter.drawLine(int(cursor), y + 12, int(end_x), y + 12)
            if not carriers:
                painter.setPen(QColor("#A64B4B"))
                painter.drawText(160, y + 17, "No carrier route recorded")

        fuse = accessories.get(str(record.get("fuse_accessory_id") or ""))
        fuse_state = getattr(fuse.get("state"), "value", fuse.get("state")) if fuse else "UNAVAILABLE"
        fuse_label = str(fuse.get("tag") or record.get("fuse_accessory_id") or "Fuse unavailable") if fuse else "Fuse unavailable"
        draw_box(14, 151, 190, 28, f"Fuse {fused_leg}: {fuse_label} [{fuse_state}]", self._state_color(fuse_state))
        fuse_id = str(record.get("fuse_accessory_id") or "")
        self._register_hit(14, 151, 190, 28, "accessory", fuse_id)
        if self._selected == ("accessory", fuse_id):
            painter.setPen(QPen(QColor("#2457C5"), 2.5))
            painter.drawRect(14, 151, 190, 28)
        fused_y = 55 if fused_leg == "A" else 112
        painter.setPen(QPen(self._state_color(fuse_state), 1.5))
        painter.drawLine(int(width / 2), fused_y + 25, int(width / 2), 151)
        painter.setPen(QColor("#263442"))
        fuse_in = str(record.get("fuse_input_terminal_point_id") or "")
        fuse_out = str(record.get("fuse_output_terminal_point_id") or "")
        painter.drawText(214, 169, f"{point_label(fuse_in)}  →  {point_label(fuse_out)}")

        earth = accessories.get(str(record.get("earth_accessory_id") or ""))
        earth_state = getattr(earth.get("state"), "value", earth.get("state")) if earth else "UNAVAILABLE"
        earth_label = str(earth.get("tag") or record.get("earth_accessory_id") or "Earth link unavailable") if earth else "Earth link unavailable"
        draw_box(14, 193, 190, 28, f"Earth link [{earth_state}]", self._state_color(earth_state))
        earth_id = str(record.get("earth_accessory_id") or "")
        self._register_hit(14, 193, 190, 28, "accessory", earth_id)
        if self._selected == ("accessory", earth_id):
            painter.setPen(QPen(QColor("#2457C5"), 2.5))
            painter.drawRect(14, 193, 190, 28)
        painter.setPen(QColor("#263442"))
        earth_secondary = str(record.get("earth_secondary_terminal_point_id") or "")
        earth_pe = str(record.get("earth_pe_terminal_point_id") or "")
        painter.drawText(214, 211, f"{earth_label}  {point_label(earth_secondary)}  →  PE {point_label(earth_pe)}")

        # Physical-hop hit targets make individual connection records directly inspectable.
        hop_rows = []
        seen_hop_ids: set[str] = set()
        for leg, route_key in (("A", "a_carrier_ids"), ("B", "b_carrier_ids")):
            for carrier_id in tuple(str(value) for value in record.get(route_key, ())):
                for hop in self._inventory.connection_hops:
                    hop_id = str(self._field(hop, "id"))
                    if str(self._field(hop, "carrier_id")) == carrier_id and hop_id not in seen_hop_ids:
                        hop_rows.append((leg, carrier_id, hop))
                        seen_hop_ids.add(hop_id)
        diagnostic_targets = self._diagnostic_targets()
        required_height = 310 + len(hop_rows) * 20 + len(diagnostic_targets) * 20
        if self.minimumHeight() != required_height:
            self.setMinimumHeight(required_height)
        painter.setPen(QColor("#263442"))
        painter.drawText(14, 257, "Inspectable physical connection hops — select a row for exact terminal identities")
        for index, (leg, carrier_id, hop) in enumerate(hop_rows):
            hop_id = str(self._field(hop, "id"))
            lifecycle = str(self._field(hop, "lifecycle_status", "UNKNOWN"))
            y = 264 + index * 20
            selected = self._selected == ("hop", hop_id)
            painter.setPen(QPen(QColor("#2457C5") if selected else self._state_color(lifecycle), 1.4))
            painter.drawRect(14, y, max(120, width - 28), 18)
            painter.setPen(QColor("#263442"))
            painter.drawText(20, y + 13, f"{leg} · {carrier_id} · {hop_id} · {lifecycle}")
            self._register_hit(14, y, max(120, width - 28), 18, "hop", hop_id)

        finding_y = 264 + len(hop_rows) * 20
        if diagnostic_targets:
            painter.setPen(QColor("#263442"))
            painter.drawText(14, finding_y, "Diagnostic findings — select a finding to inspect its source record")
        for index, (finding, target_kind, target_id) in enumerate(diagnostic_targets):
            y = finding_y + 7 + index * 20
            selected = self._selected == (target_kind, target_id)
            painter.setPen(QPen(QColor("#2457C5") if selected else QColor("#A64B4B"), 1.4))
            painter.drawRect(14, y, max(120, width - 28), 18)
            painter.setPen(QColor("#263442"))
            painter.drawText(20, y + 13, f"{finding}  →  {target_kind} {target_id}")
            self._register_hit(14, y, max(120, width - 28), 18, target_kind, target_id)
        painter.end()


class VoltageTransformerSecondaryCircuitPanel(QGroupBox):
    """Create and update canonical PT/CVT secondary circuits for one selected unit."""

    _queued_application_event = Signal(object)

    _FIELDS = (
        ("a_route", "A physical carrier route (ordered)"),
        ("b_route", "B physical carrier route (ordered)"),
        ("a_destination", "A destination terminal-point ID"),
        ("b_destination", "B destination terminal-point ID"),
        ("fuse_accessory", "Fuse-link accessory ID"),
        ("fuse_input", "Fuse input terminal-point ID"),
        ("fuse_output", "Fuse output terminal-point ID"),
        ("earth_accessory", "Earth-link accessory ID"),
        ("earth_secondary", "Earthed secondary terminal-point ID"),
        ("earth_pe", "Protective-earth terminal-point ID"),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("PT/CVT Physical Secondary Circuits", parent)
        self.setObjectName("VoltageTransformerSecondaryCircuitPanel")
        self.setAccessibleName("PT CVT physical secondary circuit inspector and editor")
        self.setAccessibleDescription(
            "Inspect and author physical PT/CVT secondary circuits, ordered carrier routes, fuse and protective-earth links. "
            "Circuit validation and physical connectivity remain authoritative in Core."
        )
        self._owner_thread_id = get_ident()
        self._queued_application_event.connect(
            self._apply_queued_application_event,
            Qt.ConnectionType.QueuedConnection,
        )
        self._application: Any | None = None
        self._target_id: str | None = None
        self._target_kind: str | None = None
        self._target_scope: tuple[str, int, str] | None = None
        self._event_callback: Any | None = None
        self._project_event_callback: Any | None = None
        self._event_bus: Any | None = None
        self._event_subscriptions: list[tuple[type, Any]] = []
        self._disposing = False
        self._disposed = False
        self._records: dict[str, dict[str, Any]] = {}
        self._inventory: Any | None = None
        self._editing_id: str | None = None
        self._pending_record_identity: tuple[str, int, str, str, str, str] | None = None

        self._content = QVBoxLayout(self)
        self._status = QLabel("Select a committed PT or CVT to inspect its physical secondary circuits.", self)
        self._status.setWordWrap(True)
        self._status.setAccessibleName("PT CVT secondary circuit status and diagnostics")
        self._status.setAccessibleDescription(
            "Reports active project availability, selected circuit state, Core validation findings and Application command feedback."
        )
        self._content.addWidget(self._status)

        self._selector = QComboBox(self)
        self._selector.setObjectName("VoltageTransformerSecondaryCircuitSelector")
        self._selector.currentIndexChanged.connect(self._load_selected)
        self._circuit_id = QLineEdit(self)
        self._circuit_id.setObjectName("VoltageTransformerSecondaryCircuitId")
        self._phase = QLineEdit(self)
        self._phase.setObjectName("VoltageTransformerSecondaryCircuitPhase")
        self._phase.setPlaceholderText("Phase designation, e.g. A")
        self._state = QComboBox(self)
        self._state.setObjectName("VoltageTransformerSecondaryCircuitState")
        self._state.addItem("IN_SERVICE", "IN_SERVICE")
        self._state.addItem("ISOLATED", "ISOLATED")
        self._fused_leg = QComboBox(self)
        self._fused_leg.setObjectName("VoltageTransformerSecondaryFusedLeg")
        self._fused_leg.addItem("A", "A")
        self._fused_leg.addItem("B", "B")
        accessible_controls = (
            (self._selector, "Existing PT CVT secondary circuit", "Select an existing circuit in the active project's authoritative wiring inventory."),
            (self._circuit_id, "Secondary circuit identity", "Enter the stable identity for this PT/CVT secondary circuit."),
            (self._phase, "Secondary circuit phase", "Enter the phase designation represented by this secondary circuit."),
            (self._state, "Declared secondary circuit service state", "Select IN_SERVICE or ISOLATED; Core diagnostics determine physical validity."),
            (self._fused_leg, "Fused secondary leg", "Select which secondary leg contains the declared fuse accessory."),
        )
        for widget, name, description in accessible_controls:
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._inputs: dict[str, Any] = {}
        self._route_inputs: dict[str, QLineEdit] = {}
        self._carrier_selectors: dict[str, QComboBox] = {}
        self._route_member_selectors: dict[str, QComboBox] = {}
        self._route_feedback: dict[str, QLabel] = {}
        route_focus_controls: list[QWidget] = []
        form = QFormLayout()
        form.addRow("Existing circuit", self._selector)
        form.addRow("Circuit ID", self._circuit_id)
        form.addRow("Phase", self._phase)
        form.addRow("Declared state", self._state)
        for key, label in self._FIELDS[:2]:
            route = QLineEdit(self)
            route.setObjectName("VoltageTransformerSecondary" + key.title())
            route.setReadOnly(True)
            route.setPlaceholderText("Add registered carriers in physical order")
            carrier_selector = QComboBox(self)
            carrier_selector.setObjectName("VoltageTransformerSecondary" + key.title() + "CarrierSelector")
            add_carrier = QPushButton("Add", self)
            member_selector = QComboBox(self)
            member_selector.setObjectName("VoltageTransformerSecondary" + key.title() + "RouteMember")
            move_up = QPushButton("Move up", self)
            move_down = QPushButton("Move down", self)
            remove_carrier = QPushButton("Remove selected", self)
            for widget, name, description in (
                (route, f"{label} ordered physical carrier route", "Read-only ordered carrier identity list. Use the carrier selector and route actions to change the staged route."),
                (carrier_selector, f"{label} available physical carrier", "Select a registered cable core or panel wire to append to this secondary leg."),
                (add_carrier, f"Add carrier to {label}", "Append the selected registered carrier to the end of this route."),
                (member_selector, f"{label} route member", "Select an existing carrier in this route before moving or removing it."),
                (move_up, f"Move {label} carrier earlier", "Move the selected carrier one position toward the source terminal."),
                (move_down, f"Move {label} carrier later", "Move the selected carrier one position toward the destination terminal."),
                (remove_carrier, f"Remove {label} route carrier", "Remove the selected carrier from this staged route; this does not retire the physical carrier."),
            ):
                widget.setAccessibleName(name)
                widget.setAccessibleDescription(description)
                widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            route_focus_controls.extend(
                (carrier_selector, add_carrier, member_selector, move_up, move_down, remove_carrier, route)
            )
            add_carrier.clicked.connect(
                lambda _=False, route_key=key: self._append_route_carrier(route_key)
            )
            move_up.clicked.connect(
                lambda _=False, route_key=key: self._move_route_carrier(route_key, -1)
            )
            move_down.clicked.connect(
                lambda _=False, route_key=key: self._move_route_carrier(route_key, 1)
            )
            remove_carrier.clicked.connect(
                lambda _=False, route_key=key: self._remove_route_carrier(route_key)
            )
            route_row = QWidget(self)
            route_layout = QVBoxLayout(route_row)
            route_layout.setContentsMargins(0, 0, 0, 0)
            controls = QHBoxLayout()
            controls.addWidget(carrier_selector)
            controls.addWidget(add_carrier)
            controls.addWidget(member_selector)
            controls.addWidget(move_up)
            controls.addWidget(move_down)
            controls.addWidget(remove_carrier)
            route_layout.addLayout(controls)
            route_layout.addWidget(route)
            feedback = QLabel("Route continuity will be checked against the active wiring inventory.", route_row)
            feedback.setObjectName("VoltageTransformerSecondary" + key.title() + "Continuity")
            feedback.setAccessibleName(f"{label} route continuity status")
            feedback.setAccessibleDescription(
                "Displays route continuity feedback derived from the active authoritative wiring inventory."
            )
            feedback.setWordWrap(True)
            route_layout.addWidget(feedback)
            self._route_feedback[key] = feedback
            self._inputs[key] = route
            self._route_inputs[key] = route
            self._carrier_selectors[key] = carrier_selector
            self._route_member_selectors[key] = member_selector
            form.addRow(label, route_row)
        form.addRow("Fused leg", self._fused_leg)
        for key, label in self._FIELDS[2:]:
            selector = QComboBox(self)
            selector.setObjectName("VoltageTransformerSecondary" + key.title())
            selector.setAccessibleName(label)
            selector.setAccessibleDescription(
                f"Select the authoritative terminal-point or accessory identity for {label.lower()}; choices come from the active wiring inventory."
            )
            selector.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self._inputs[key] = selector
            form.addRow(label, selector)
        self._inputs["fuse_accessory"].currentIndexChanged.connect(
            self._refresh_accessory_terminal_choices
        )
        self._inputs["earth_accessory"].currentIndexChanged.connect(
            self._refresh_accessory_terminal_choices
        )
        self._inputs["a_destination"].currentIndexChanged.connect(self._update_route_feedback)
        self._inputs["b_destination"].currentIndexChanged.connect(self._update_route_feedback)
        editor = QWidget(self)
        editor.setLayout(form)
        self._content.addWidget(editor)

        actions = QHBoxLayout()
        self._new_button = QPushButton("New circuit", self)
        self._save_button = QPushButton("Create circuit", self)
        self._delete_button = QPushButton("Delete circuit", self)
        self._new_button.clicked.connect(self._new_record)
        self._save_button.clicked.connect(self._save_record)
        self._delete_button.clicked.connect(self._delete_record)
        self._delete_button.setEnabled(False)
        for widget, description in (
            (self._new_button, "Start a new staged PT/CVT secondary circuit draft."),
            (self._save_button, "Create or update the selected circuit through the Application instrumentation-wiring command boundary."),
            (self._delete_button, "Delete the selected circuit through the Application boundary after the existing lifecycle checks."),
        ):
            widget.setAccessibleName(widget.text())
            widget.setAccessibleDescription(description)
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        actions.addWidget(self._new_button)
        actions.addWidget(self._save_button)
        actions.addWidget(self._delete_button)
        self._content.addLayout(actions)

        self._records_widget = QWidget(self)
        self._records_layout = QVBoxLayout(self._records_widget)
        self._records_layout.setContentsMargins(0, 0, 0, 0)
        self._content.addWidget(self._records_widget)
        self._schematic = PTCVTSecondarySchematic(self)
        self._schematic.setAccessibleName("PT CVT physical secondary wiring schematic")
        self._schematic.setAccessibleDescription(
            "Read-only schematic projection of the selected circuit. Pointer selection exposes physical terminal, carrier, fuse and earth references in the adjacent detail text; Core diagnostics remain authoritative."
        )
        self._schematic_detail = QLabel("Select a carrier, fuse or earth symbol to inspect its physical references.", self)
        self._schematic_detail.setAccessibleName("PT CVT schematic selection details")
        self._schematic_detail.setAccessibleDescription("Displays the canonical physical identity and route evidence for the currently selected schematic item.")
        self._schematic_detail.setObjectName("PTCVTSecondarySchematicSelectionDetail")
        self._schematic_detail.setWordWrap(True)
        self._schematic.on_selection_changed = self._schematic_detail.setText
        self._content.addWidget(self._schematic)
        self._content.addWidget(self._schematic_detail)

        focus_order = (
            self._selector, self._circuit_id, self._phase, self._state,
            *route_focus_controls,
            self._fused_leg,
            *(self._inputs[key] for key, _label in self._FIELDS[2:]),
            self._new_button, self._save_button, self._delete_button,
        )
        for previous, current in zip(focus_order, focus_order[1:]):
            QWidget.setTabOrder(previous, current)
        self.hide()

    def bind_application(self, application: Any) -> None:
        if application is None or not callable(getattr(application, "read_instrumentation_wiring", None)):
            raise TypeError("PT/CVT circuit editor requires Application.read_instrumentation_wiring().")
        if not callable(getattr(application, "add_instrumentation_wiring_record", None)) or not callable(
            getattr(application, "update_instrumentation_wiring_record", None)
        ):
            raise TypeError("Application must expose canonical instrumentation-wiring add/update operations.")
        self.dispose()
        event_bus = getattr(application, "event_bus", None)
        subscribe = getattr(event_bus, "subscribe", None)
        unsubscribe = getattr(event_bus, "unsubscribe", None)
        if not callable(subscribe) or not callable(unsubscribe):
            raise TypeError("Application event bus must expose subscribe() and unsubscribe().")
        self._application = application
        self._event_bus = event_bus
        self._event_callback = self._handle_wiring_changed
        self._project_event_callback = self._handle_project_lifecycle_changed
        self._disposed = False
        self._disposing = False
        subscriptions = (
            (InstrumentationWiringChanged, self._event_callback),
            (ProjectLoaded, self._project_event_callback),
            (ProjectClosed, self._project_event_callback),
            (ProjectTransitionFailed, self._project_event_callback),
        )
        try:
            for event_type, callback in subscriptions:
                # Retain attempted ownership before acquisition: a bus may
                # register the callback and then raise from subscribe().
                self._event_subscriptions.append((event_type, callback))
                subscribe(event_type, callback)
        except BaseException as subscribe_error:
            try:
                self.dispose()
            except BaseException as cleanup_error:
                raise BaseExceptionGroup(
                    "PT/CVT event subscription failed and rollback remains pending.",
                    [subscribe_error, cleanup_error],
                ) from subscribe_error
            raise
        self._refresh()

    def dispose(self) -> None:
        """Stop event ingress and retry only failed Application unsubscriptions."""
        self._disposing = True
        event_bus = self._event_bus
        if self._event_subscriptions and event_bus is None:
            raise RuntimeError("PT/CVT event subscriptions have no retained owning event bus.")
        failures: list[BaseException] = []
        remaining: list[tuple[type, Any]] = []
        for event_type, callback in reversed(self._event_subscriptions):
            try:
                event_bus.unsubscribe(event_type, callback)
            except BaseException as exc:
                failures.append(exc)
                remaining.append((event_type, callback))
        self._event_subscriptions = list(reversed(remaining))
        if failures:
            raise BaseExceptionGroup(
                "PT/CVT event subscription teardown failed; cleanup remains retryable.",
                failures,
            )
        self._event_bus = None
        self._event_callback = None
        self._project_event_callback = None
        self._application = None
        self._records = {}
        self._inventory = None
        self._editing_id = None
        self._pending_record_identity = None
        self._schematic.set_circuit({}, None, self._target_kind or "PT")
        self._disposed = True
        self._disposing = False

    def _active_wiring_scope(self) -> tuple[str, int] | None:
        """Read the currently committed Application project/generation identity."""
        lifecycle = getattr(self._application, "project_lifecycle", None)
        if lifecycle is None or getattr(lifecycle, "state", None) != "ACTIVE":
            return None
        context = getattr(lifecycle, "context", None)
        project_id = getattr(context, "project_id", None)
        generation = getattr(lifecycle, "activation_generation", None)
        if (
            not isinstance(project_id, str) or not project_id.strip()
            or isinstance(generation, bool) or not isinstance(generation, int)
            or generation < 1
        ):
            return None
        return project_id.strip(), generation

    def _capture_pending_record_identity(self) -> None:
        """Retain a stable selected circuit identity across same-generation undo/redo refreshes."""
        scope = self._active_wiring_scope()
        record_id = self._editing_id or self._selector.currentData()
        record = self._records.get(str(record_id)) if record_id else None
        if scope is None or record is None:
            return
        self._pending_record_identity = (
            scope[0],
            scope[1],
            str(self._target_kind or ""),
            str(self._target_id or ""),
            str(record.get("id") or ""),
            str(record.get("phase") or ""),
        )

    def _handle_wiring_changed(self, event: InstrumentationWiringChanged) -> None:
        """Queue worker notifications and refresh only the active project projection."""
        if self._disposed or self._disposing:
            return
        if get_ident() != self._owner_thread_id:
            self._queued_application_event.emit(event)
            return
        scope = self._active_wiring_scope()
        event_scope = (
            event.payload.get("project_id"),
            event.payload.get("activation_generation"),
        )
        if scope is None or event_scope != scope:
            return
        self._capture_pending_record_identity()
        self._schematic.clear_selection(
            "Physical wiring changed — refreshing the selected circuit and its Inspector references."
        )
        self._refresh()

    def _apply_queued_application_event(self, event: object) -> None:
        if self._disposed or self._disposing:
            return
        if isinstance(event, InstrumentationWiringChanged):
            self._handle_wiring_changed(event)
        elif isinstance(event, (ProjectLoaded, ProjectClosed, ProjectTransitionFailed)):
            self._handle_project_lifecycle_changed(event)

    def _handle_project_lifecycle_changed(self, event: Any) -> None:
        """Queue lifecycle notifications and reject superseded project transitions."""
        if self._disposed or self._disposing:
            return
        if get_ident() != self._owner_thread_id:
            self._queued_application_event.emit(event)
            return
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None) if lifecycle is not None else None
        current_project_id = getattr(context, "project_id", None)
        current_generation = getattr(lifecycle, "activation_generation", None)
        payload = getattr(event, "payload", {}) or {}
        if isinstance(event, ProjectLoaded):
            scope = self._active_wiring_scope()
            if (
                scope is None
                or payload.get("project_id") != scope[0]
                or payload.get("activation_generation") != scope[1]
            ):
                return
        elif isinstance(event, ProjectClosed):
            if self._active_wiring_scope() is not None:
                return
        elif isinstance(event, ProjectTransitionFailed):
            if (
                payload.get("project_id") != current_project_id
                or payload.get("activation_generation") != current_generation
            ):
                return
        if isinstance(event, ProjectTransitionFailed):
            self._capture_pending_record_identity()
        else:
            self._pending_record_identity = None
        self._schematic.clear_selection(
            "Project changed — discarding prior physical-wiring Inspector references."
        )
        self._records = {}
        self._inventory = None
        self._editing_id = None
        if isinstance(event, ProjectClosed):
            self.set_target(None)
            return
        if isinstance(event, ProjectLoaded):
            # A matching equipment ID in another project is not the same
            # engineering object. Wait for the new project's canonical
            # SelectionProjection before binding an Inspector target.
            self.set_target(None)
            self._status.setText(
                "Project activated. Select a PT or CVT in the new project to inspect its secondary wiring."
            )
            return
        if isinstance(event, ProjectTransitionFailed):
            lifecycle = getattr(self._application, "project_lifecycle", None)
            if lifecycle is None or getattr(lifecycle, "state", None) != "ACTIVE":
                self.set_target(None)
                self._status.setText(
                    "Project activation failed and rollback is incomplete. "
                    "PT/CVT inspection is disabled until Application project recovery completes."
                )
                return
            context = getattr(lifecycle, "context", None)
            project_id = getattr(context, "project_id", None)
            generation = getattr(lifecycle, "activation_generation", None)
            metadata = event.payload
            if (
                not metadata.get("rollback_complete")
                or metadata.get("project_id") != project_id
                or metadata.get("activation_generation") != generation
            ):
                self.set_target(None)
                self._status.setText(
                    "Project transition failed; active project identity could not be verified. "
                    "PT/CVT inspection is disabled."
                )
                return
            self._status.setText(
                "Project activation failed; previous project restored. "
                "Reloading PT/CVT physical wiring from its authoritative inventory."
            )
        self._refresh()

    def unbind_application(self) -> None:
        """Release every exact Application event subscription owned by this editor."""
        self.dispose()

    def set_target(self, projection: Any | None) -> None:
        target_id = None
        target_kind = None
        if projection is not None and getattr(projection, "identity_kind", None) == "element":
            display_type = str(getattr(projection, "display_type", "")).strip().lower()
            attributes = getattr(projection, "attributes", {}) or {}
            equipment_type = str(attributes.get("equipment_type", "")).strip().lower()
            normalized = display_type.replace(" ", "_").replace("-", "_")
            aliases = {
                "potential_transformer": "PT", "potentialtransformer": "PT",
                "voltage_transformer": "PT", "voltagetransformer": "PT", "pt": "PT",
                "capacitive_voltage_transformer": "CVT",
                "capacitivevoltagetransformer": "CVT", "cvt": "CVT",
            }
            target_kind = aliases.get(normalized) or aliases.get(equipment_type)
            if target_kind in {"PT", "CVT"}:
                target_id = str(getattr(projection, "object_id", "")).strip() or None
        next_kind = target_kind if target_id else None
        next_scope = projection_target_scope(projection) if target_id is not None else None
        if (target_id, next_kind, next_scope) != (self._target_id, self._target_kind, self._target_scope):
            self._pending_record_identity = None
            self._records = {}
            self._new_record()
        self._target_id = target_id
        self._target_kind = next_kind
        self._target_scope = next_scope
        self.setVisible(target_id is not None)
        self.setTitle(f"{self._target_kind} Physical Secondary Circuits" if target_id else "PT/CVT Physical Secondary Circuits")
        self._refresh()

    def _target_scope_is_current(self) -> bool:
        return self._application is not None and self._target_scope is not None and active_project_document_scope(self._application) == self._target_scope

    def _new_record(self) -> None:
        self._schematic.set_circuit({}, self._inventory, self._target_kind or "PT")
        self._editing_id = None
        self._selector.setCurrentIndex(0)
        self._circuit_id.clear()
        self._phase.clear()
        self._state.setCurrentIndex(0)
        self._fused_leg.setCurrentIndex(0)
        for key, field in self._inputs.items():
            if key in self._route_inputs:
                self._sync_route_editor(key, ())
            else:
                field.setCurrentIndex(0)
        self._save_button.setText("Create circuit")
        self._status.setText("Enter exact registered carrier, terminal-point and accessory IDs. Core validates the complete topology.")

    def _load_selected(self, _index: int = -1) -> None:
        record_id = self._selector.currentData()
        record = self._records.get(str(record_id)) if record_id else None
        if record is None:
            self._editing_id = None
            self._save_button.setText("Create circuit")
            self._delete_button.setEnabled(False)
            self._schematic.set_circuit({}, self._inventory, self._target_kind or "PT")
            return
        self._editing_id = str(record.get("id", ""))
        self._circuit_id.setText(str(record.get("id", "")))
        self._phase.setText(str(record.get("phase", "")))
        self._state.setCurrentIndex(max(0, self._state.findData(record.get("state"))))
        self._fused_leg.setCurrentIndex(max(0, self._fused_leg.findData(record.get("fused_leg"))))
        mapping = {
            "a_route": "a_carrier_ids", "b_route": "b_carrier_ids",
            "a_destination": "a_destination_terminal_point_id",
            "b_destination": "b_destination_terminal_point_id",
            "fuse_accessory": "fuse_accessory_id",
            "fuse_input": "fuse_input_terminal_point_id",
            "fuse_output": "fuse_output_terminal_point_id",
            "earth_accessory": "earth_accessory_id",
            "earth_secondary": "earth_secondary_terminal_point_id",
            "earth_pe": "earth_pe_terminal_point_id",
        }
        for key, source in mapping.items():
            value = record.get(source, ())
            if key in self._route_inputs:
                route_ids = tuple(str(item) for item in value) if isinstance(value, (tuple, list)) else ()
                self._sync_route_editor(key, route_ids)
            else:
                selected_id = str(value or "")
                selector = self._inputs[key]
                index = selector.findData(selected_id)
                if index < 0 and selected_id:
                    selector.addItem(f"Unavailable reference: {selected_id}", selected_id)
                    index = selector.count() - 1
                selector.setCurrentIndex(max(0, index))
        self._save_button.setText("Update circuit")
        self._delete_button.setEnabled(True)
        if self._inventory is not None and self._target_kind:
            self._schematic.set_circuit(record, self._inventory, self._target_kind)

    def _delete_record(self) -> None:
        record_id = self._editing_id
        if self._application is None or not record_id or record_id not in self._records:
            self._status.setText("Select an existing PT/CVT secondary circuit before deleting.")
            return
        target_identity = (self._target_id, self._target_kind, self._target_scope)
        if not self._target_scope_is_current():
            self._status.setText("PT/CVT circuit deletion blocked: selected equipment belongs to a stale project activation or SLD document.")
            return
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle("Delete PT/CVT secondary circuit")
        dialog.setAccessibleName("Confirm PT/CVT secondary circuit deletion")
        dialog.setAccessibleDescription(
            f"Confirm removal of circuit {record_id}. The circuit record is removed only; "
            "its carrier, terminal and accessory records are retained. Application validation "
            "must accept the remaining wiring inventory."
        )
        dialog.setText(
            f"Delete circuit {record_id}? The circuit record will be removed. "
            "Its carrier, terminal and accessory records will not be deleted."
        )
        dialog.setInformativeText(
            "The Application will reject removal if the remaining wiring inventory is invalid."
        )
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        delete_button = dialog.button(QMessageBox.StandardButton.Yes)
        keep_button = dialog.button(QMessageBox.StandardButton.No)
        delete_button.setAccessibleName("Delete selected PT/CVT secondary circuit")
        delete_button.setAccessibleDescription("Confirm removal of this circuit record only; retain carrier, terminal and accessory records.")
        keep_button.setAccessibleName("Keep selected PT/CVT secondary circuit")
        keep_button.setAccessibleDescription("Cancel deletion and retain the selected PT/CVT secondary circuit unchanged.")
        delete_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        keep_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        QWidget.setTabOrder(delete_button, keep_button)
        if dialog.exec() != QMessageBox.StandardButton.Yes:
            return
        try:
            if (self._target_id, self._target_kind, self._target_scope) != target_identity or not self._target_scope_is_current():
                raise RuntimeError("PT/CVT target changed before circuit deletion.")
            result = self._application.remove_instrumentation_wiring_record(
                VoltageTransformerSecondaryCircuit, record_id
            )
            if not getattr(result, "success", False):
                raise ValueError(getattr(result, "message", None) or "Application rejected circuit removal.")
        except (KeyError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
            self._status.setText(f"PT/CVT circuit removal rejected: {exc}")
            return
        self._editing_id = None
        self._status.setText(f"Removed PT/CVT secondary circuit {record_id}. Physical carrier and accessory records were retained.")
        self._new_record()
        self._refresh()

    @staticmethod
    def _ids(value: str, label: str) -> tuple[str, ...]:
        result = tuple(part.strip() for part in value.split(",") if part.strip())
        if not result:
            raise ValueError(f"{label} must contain at least one registered ID.")
        if len(result) != len(set(result)):
            raise ValueError(f"{label} cannot repeat an ID.")
        return result

    def _source_terminal(self, carrier_ids: tuple[str, ...], role: str) -> WiringTerminalReference:
        if self._inventory is None or not self._target_id:
            raise RuntimeError("No active wiring inventory or selected transformer.")
        carriers = {
            item["id"]: item for item in (*self._inventory.cores, *self._inventory.panel_wires)
            if item.get("lifecycle_status") in {"PLANNED", "INSTALLED"}
        }
        first_id = carrier_ids[0]
        carrier = carriers.get(first_id)
        if carrier is None:
            raise ValueError(f"Carrier '{first_id}' is not a registered active cable core or panel wire.")
        expected_role = role
        matches = [
            item for item in carrier.get("terminal_path", ())
            if item.get("equipment_id") == self._target_id
            and item.get("terminal_role") == expected_role
        ]
        if len(matches) != 1:
            raise ValueError(
                f"First carrier '{first_id}' must contain exactly one {self._target_kind} winding terminal "
                f"{self._target_id}:{expected_role}; no terminal is inferred."
            )
        item = matches[0]
        return WiringTerminalReference(
            equipment_id=item["equipment_id"],
            terminal_role=item["terminal_role"],
            designation=item["designation"],
            terminal_point_id=item.get("terminal_point_id"),
        )

    def _clear_inventory_selectors(self) -> None:
        for selector in self._carrier_selectors.values():
            selector.clear()
            selector.addItem("No active carrier inventory", None)
        for key, selector in self._inputs.items():
            if key in self._route_inputs:
                selector.clear()
                continue
            selector.clear()
            selector.addItem("No active wiring inventory", None)

    def _populate_inventory_selectors(self) -> None:
        """Populate authoring choices only from the current canonical inventory."""
        if self._inventory is None:
            return
        raw_carriers = (
            [(item, "CABLE CORE") for item in self._inventory.cores]
            + [(item, "PANEL WIRE") for item in self._inventory.panel_wires]
        )
        carrier_counts: dict[str, int] = {}
        for item, _kind in raw_carriers:
            carrier_id = str(item.get("id", "")).strip()
            if carrier_id:
                carrier_counts[carrier_id] = carrier_counts.get(carrier_id, 0) + 1
        active_carriers = []
        for item, kind in raw_carriers:
            carrier_id = str(item.get("id", "")).strip()
            if (
                carrier_id
                and carrier_counts.get(carrier_id) == 1
                and item.get("lifecycle_status", "PLANNED") in {"PLANNED", "INSTALLED"}
            ):
                tag = item.get("tag") or item.get("core_tag") or carrier_id
                active_carriers.append((carrier_id, f"{kind} · {tag} · {carrier_id}"))
        for selector in self._carrier_selectors.values():
            selector.clear()
            selector.addItem("Select registered active carrier", None)
            for carrier_id, label in sorted(active_carriers, key=lambda item: (item[1], item[0])):
                selector.addItem(label, carrier_id)

        active_points = [
            item for item in self._inventory.terminal_points
            if item.get("lifecycle_status", "PLANNED") in {"PLANNED", "INSTALLED"}
        ]
        active_points.sort(key=lambda item: (
            str(item.get("terminal_block_id", "")),
            str(item.get("terminal_number", "")),
            str(item.get("id", "")),
        ))
        point_labels = {
            str(item.get("id")): (
                f"{item.get('terminal_block_id')} / {item.get('terminal_number')} · "
                f"{item.get('designation')} · {item.get('id')}"
            )
            for item in active_points if item.get("id")
        }
        active_accessories = [
            item for item in self._inventory.terminal_accessories
            if item.get("state") != "REMOVED"
        ]
        accessory_by_id = {
            str(item.get("id", "")): item
            for item in active_accessories if item.get("id")
        }
        selector_contract = {
            "a_destination": ("point", None),
            "b_destination": ("point", None),
            "fuse_accessory": ("accessory", "FUSE_LINK"),
            "fuse_input": ("point", None),
            "fuse_output": ("point", None),
            "earth_accessory": ("accessory", "EARTH_LINK"),
            "earth_secondary": ("point", None),
            "earth_pe": ("point", None),
        }
        point_accessory_scope = {
            "fuse_input": "fuse_accessory",
            "fuse_output": "fuse_accessory",
            "earth_secondary": "earth_accessory",
            "earth_pe": "earth_accessory",
        }
        for key, (kind, accessory_kind) in selector_contract.items():
            selector = self._inputs[key]
            selected = selector.currentData()
            previous_signals_blocked = selector.blockSignals(True)
            selector.clear()
            selector.addItem(
                "Select registered terminal point" if kind == "point"
                else f"Select registered {accessory_kind.lower().replace('_', ' ')}",
                None,
            )
            if kind == "point":
                scoped_accessory_key = point_accessory_scope.get(key)
                scoped_accessory_id = (
                    self._inputs[scoped_accessory_key].currentData()
                    if scoped_accessory_key else None
                )
                scoped_accessory = accessory_by_id.get(str(scoped_accessory_id)) if scoped_accessory_id else None
                allowed_point_ids = (
                    set(str(value) for value in scoped_accessory.get("terminal_point_ids", ()))
                    if scoped_accessory_key and scoped_accessory is not None
                    else set() if scoped_accessory_key else None
                )
                for point_id, label in point_labels.items():
                    if allowed_point_ids is None or point_id in allowed_point_ids:
                        selector.addItem(label, point_id)
            else:
                for accessory_id, item in sorted(accessory_by_id.items()):
                    if str(item.get("kind", "")).upper() != accessory_kind:
                        continue
                    selector.addItem(
                        f"{item.get('tag', accessory_id)} · {accessory_id}",
                        accessory_id,
                    )
            index = selector.findData(selected)
            if index >= 0:
                selector.setCurrentIndex(index)
            selector.blockSignals(previous_signals_blocked)

    def _refresh_accessory_terminal_choices(self, _index: int = -1) -> None:
        """Restrict accessory pole selectors to the selected accessory's declared terminals."""
        if self._inventory is not None:
            self._populate_inventory_selectors()

    def _append_route_carrier(self, route_key: str) -> None:
        route = self._route_inputs.get(route_key)
        selector = self._carrier_selectors.get(route_key)
        carrier_id = selector.currentData() if selector is not None else None
        if route is None or not isinstance(carrier_id, str) or not carrier_id.strip():
            self._status.setText("Select a registered active carrier before adding it to the route.")
            return
        current = tuple(part.strip() for part in route.text().split(",") if part.strip())
        if carrier_id in current:
            self._status.setText(f"Carrier {carrier_id} is already present in this route.")
            return
        other_key = "b_route" if route_key == "a_route" else "a_route"
        other_route = self._route_inputs.get(other_key)
        other_ids = (
            tuple(part.strip() for part in other_route.text().split(",") if part.strip())
            if other_route is not None else ()
        )
        if carrier_id in other_ids:
            self._status.setText(
                f"Carrier {carrier_id} is already assigned to the {other_key} conductor; "
                "A and B routes must use separate physical carriers."
            )
            return
        self._sync_route_editor(route_key, (*current, carrier_id))
        self._status.setText(f"Added carrier {carrier_id} to the ordered {route_key} route.")

    def _sync_route_editor(self, route_key: str, carrier_ids: tuple[str, ...] | list[str]) -> None:
        route = self._route_inputs.get(route_key)
        selector = self._route_member_selectors.get(route_key)
        if route is None or selector is None:
            return
        ordered_ids = tuple(str(item) for item in carrier_ids)
        route.setText(", ".join(ordered_ids))
        selected = selector.currentData()
        blocked = selector.blockSignals(True)
        selector.clear()
        for index, carrier_id in enumerate(ordered_ids, start=1):
            selector.addItem(f"{index}. {carrier_id}", carrier_id)
        selected_index = selector.findData(selected)
        if selected_index < 0 and selector.count():
            selected_index = selector.count() - 1
        selector.setCurrentIndex(selected_index)
        selector.blockSignals(blocked)
        self._update_route_feedback()

    def _update_route_feedback(self, _index: int = -1) -> None:
        for label in self._route_feedback.values():
            label.setText(
                "Route validation is performed by Core/Application when the circuit is saved."
            )
            label.setToolTip(
                "This editor presents the ordered carrier selection. It does not infer physical continuity; "
                "the Core instrumentation inventory validates terminal paths, fuse bridging, earth bonding "
                "and physical-hop evidence."
            )

    def _move_route_carrier(self, route_key: str, offset: int) -> None:
        route = self._route_inputs.get(route_key)
        selector = self._route_member_selectors.get(route_key)
        if route is None or selector is None:
            return
        current = tuple(part.strip() for part in route.text().split(",") if part.strip())
        selected_id = selector.currentData()
        if not isinstance(selected_id, str) or selected_id not in current:
            self._status.setText("Select a carrier in the route before changing its position.")
            return
        index = current.index(selected_id)
        target = index + offset
        if target < 0 or target >= len(current):
            self._status.setText("The selected carrier is already at that end of the route.")
            return
        reordered = list(current)
        reordered[index], reordered[target] = reordered[target], reordered[index]
        self._sync_route_editor(route_key, tuple(reordered))
        selector.setCurrentIndex(selector.findData(selected_id))
        self._status.setText(
            f"Moved {selected_id} to position {target + 1} in the ordered {route_key} route."
        )

    def _remove_route_carrier(self, route_key: str) -> None:
        route = self._route_inputs.get(route_key)
        selector = self._route_member_selectors.get(route_key)
        if route is None or selector is None:
            return
        current = tuple(part.strip() for part in route.text().split(",") if part.strip())
        selected_id = selector.currentData()
        if not isinstance(selected_id, str) or selected_id not in current:
            self._status.setText("Select a carrier in the route before removing it.")
            return
        remaining = tuple(item for item in current if item != selected_id)
        self._sync_route_editor(route_key, remaining)
        self._status.setText(f"Removed carrier {selected_id} from the ordered {route_key} route.")

    @staticmethod
    def _selected_reference(selector: QComboBox, label: str) -> str:
        value = selector.currentData()
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Select a registered {label}.")
        return value.strip()

    def _save_record(self) -> None:
        if self._application is None or not self._target_id or self._target_kind not in {"PT", "CVT"}:
            self._status.setText("Select a committed PT or CVT in an active project first.")
            return
        target_identity = (self._target_id, self._target_kind, self._target_scope)
        if not self._target_scope_is_current():
            self._status.setText("PT/CVT circuit edit blocked: selected equipment belongs to a stale project activation or SLD document.")
            return
        try:
            circuit_id = self._circuit_id.text().strip()
            phase = self._phase.text().strip()
            if not circuit_id or not phase:
                raise ValueError("Circuit ID and phase are mandatory.")
            a_ids = self._ids(self._inputs["a_route"].text(), "A carrier route")
            b_ids = self._ids(self._inputs["b_route"].text(), "B carrier route")
            role_a, role_b = (("secondary_a", "secondary_b") if self._target_kind == "PT" else ("X1", "X2"))
            record = VoltageTransformerSecondaryCircuit(
                id=circuit_id,
                transformer_kind=VoltageTransformerKind(self._target_kind),
                transformer_id=self._target_id,
                phase=phase,
                secondary_a_terminal=self._source_terminal(a_ids, role_a),
                secondary_b_terminal=self._source_terminal(b_ids, role_b),
                a_carrier_ids=a_ids,
                b_carrier_ids=b_ids,
                a_destination_terminal_point_id=self._selected_reference(self._inputs["a_destination"], "A destination terminal point"),
                b_destination_terminal_point_id=self._selected_reference(self._inputs["b_destination"], "B destination terminal point"),
                fused_leg=str(self._fused_leg.currentData()),
                fuse_accessory_id=self._selected_reference(self._inputs["fuse_accessory"], "fuse-link accessory"),
                fuse_input_terminal_point_id=self._selected_reference(self._inputs["fuse_input"], "fuse input terminal point"),
                fuse_output_terminal_point_id=self._selected_reference(self._inputs["fuse_output"], "fuse output terminal point"),
                earth_accessory_id=self._selected_reference(self._inputs["earth_accessory"], "earth-link accessory"),
                earth_secondary_terminal_point_id=self._selected_reference(self._inputs["earth_secondary"], "earthed secondary terminal point"),
                earth_pe_terminal_point_id=self._selected_reference(self._inputs["earth_pe"], "protective-earth terminal point"),
                state=VoltageTransformerSecondaryState(str(self._state.currentData())),
            )
            if self._editing_id is not None and circuit_id != self._editing_id:
                raise ValueError("Circuit ID is a stable identity and cannot be changed during update.")
            existing = self._records.get(self._editing_id) if self._editing_id is not None else None
            if (self._target_id, self._target_kind, self._target_scope) != target_identity or not self._target_scope_is_current():
                raise RuntimeError("PT/CVT target changed before the circuit could be submitted.")
            result = (
                self._application.update_instrumentation_wiring_record(record)
                if existing is not None
                else self._application.add_instrumentation_wiring_record(record)
            )
            if not getattr(result, "success", False):
                raise ValueError(getattr(result, "message", None) or "Application rejected the circuit.")
        except (KeyError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
            self._status.setText(f"PT/CVT circuit change rejected: {exc}")
            return
        self._status.setText(f"Saved PT/CVT secondary circuit {circuit_id} through the Application boundary.")
        self._refresh()

    def _describe_route(self, carrier_ids: tuple[str, ...] | list[str]) -> str:
        """Render an ordered route as carrier-by-carrier physical terminal paths."""
        if self._inventory is None:
            return " → ".join(str(item) for item in carrier_ids)
        carriers = {
            str(item.get("id")): item
            for item in (*self._inventory.cores, *self._inventory.panel_wires)
            if item.get("id")
        }
        segments: list[str] = []
        for carrier_id in carrier_ids:
            carrier = carriers.get(str(carrier_id))
            if carrier is None:
                segments.append(f"{carrier_id} [unavailable]")
                continue
            path = tuple(carrier.get("terminal_path", ()))
            endpoints = []
            for terminal in path:
                designation = str(terminal.get("designation") or "").strip()
                if not designation:
                    equipment_id = str(terminal.get("equipment_id") or "").strip()
                    terminal_role = str(terminal.get("terminal_role") or "").strip()
                    designation = f"{equipment_id}:{terminal_role}".strip(":")
                point_id = str(terminal.get("terminal_point_id") or "").strip()
                endpoints.append(f"{designation} [{point_id}]" if point_id else designation)
            if endpoints:
                segments.append(f"{carrier_id}: " + " ↔ ".join(endpoints))
            else:
                segments.append(f"{carrier_id} [no terminal path]")
        return "  |  ".join(segments)

    def _describe_circuit_accessories(self, record: dict[str, Any]) -> str:
        """Resolve fuse, earth and terminal-block identities from this inventory snapshot."""
        if self._inventory is None:
            return "Accessory topology: inventory unavailable."
        points = {str(item.get("id")): item for item in self._inventory.terminal_points if item.get("id")}
        blocks = {str(item.get("id")): item for item in self._inventory.terminal_blocks if item.get("id")}
        accessories = {str(item.get("id")): item for item in self._inventory.terminal_accessories if item.get("id")}

        def describe_point(point_id: str) -> str:
            point = points.get(point_id)
            if point is None:
                return f"{point_id} [terminal point unavailable]"
            block = blocks.get(str(point.get("terminal_block_id")))
            if block is None:
                return f"{point.get('designation') or point.get('terminal_number')} [{point_id}; terminal block unavailable]"
            return f"{block.get('tag') or block.get('id')} / {point.get('terminal_number')} ({point.get('designation') or point_id})"

        def describe_accessory(accessory_id: str, expected_kind: str, terminal_ids: tuple[str, str]) -> str:
            accessory = accessories.get(accessory_id)
            if accessory is None:
                return f"{accessory_id} [accessory unavailable]"
            kind_value = accessory.get("kind")
            state_value = accessory.get("state")
            kind = getattr(kind_value, "value", kind_value)
            state = getattr(state_value, "value", state_value)
            block = blocks.get(str(accessory.get("terminal_block_id")))
            block_label = f"{block.get('tag') or block.get('id')} ({block.get('panel_id')}, {block.get('location')})" if block else f"{accessory.get('terminal_block_id')} [terminal block unavailable]"
            declared = set(str(item) for item in accessory.get("terminal_point_ids", ()))
            pairs = {frozenset(str(value) for value in pair) for pair in accessory.get("conductive_pairs", ()) if isinstance(pair, (tuple, list)) and len(pair) == 2}
            if not set(terminal_ids).issubset(declared):
                relation = "selected terminals are not both declared by this accessory"
            elif frozenset(terminal_ids) in pairs:
                relation = "declared conductive bridge"
            else:
                relation = "selected pair is not declared as a conductive bridge"
            warning = f"; expected {expected_kind}, found {kind}" if str(kind) != expected_kind else ""
            return f"{accessory.get('tag') or accessory_id} · {kind} · state {state} · {block_label}; {relation}{warning}"

        fuse_points = (str(record.get("fuse_input_terminal_point_id") or ""), str(record.get("fuse_output_terminal_point_id") or ""))
        earth_points = (str(record.get("earth_secondary_terminal_point_id") or ""), str(record.get("earth_pe_terminal_point_id") or ""))
        return (
            "Fuse link: " + describe_accessory(str(record.get("fuse_accessory_id") or ""), "FUSE_LINK", fuse_points)
            + f"\n  Input: {describe_point(fuse_points[0])} → Output: {describe_point(fuse_points[1])}"
            + "\nSingle-point earth: " + describe_accessory(str(record.get("earth_accessory_id") or ""), "EARTH_LINK", earth_points)
            + f"\n  Secondary: {describe_point(earth_points[0])} → PE: {describe_point(earth_points[1])}"
        )

    def _refresh(self) -> None:
        while self._records_layout.count():
            item = self._records_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if self._application is None or self._target_id is None or self._target_kind is None:
            self._status.setText("Select a committed PT or CVT to inspect its physical secondary circuits.")
            self._inventory = None
            self._schematic.set_circuit({}, None, self._target_kind or "PT")
            self._clear_inventory_selectors()
            self._records = {}
            self._editing_id = None
            self._delete_button.setEnabled(False)
            self._save_button.setEnabled(False)
            self._selector.blockSignals(True)
            self._selector.clear()
            self._selector.addItem("New circuit", None)
            self._selector.blockSignals(False)
            return
        if not self._target_scope_is_current():
            self._status.setText("Physical wiring view blocked: selected PT/CVT belongs to a stale project activation or SLD document.")
            self._inventory = None
            self._schematic.set_circuit({}, None, self._target_kind or "PT")
            self._clear_inventory_selectors()
            self._records = {}
            self._editing_id = None
            self._delete_button.setEnabled(False)
            self._save_button.setEnabled(False)
            self._selector.blockSignals(True)
            self._selector.clear()
            self._selector.addItem("Stale equipment target", None)
            self._selector.blockSignals(False)
            return
        try:
            inventory = self._application.read_instrumentation_wiring()
            self._inventory = inventory
            self._populate_inventory_selectors()
            records = tuple(
                item for item in inventory.voltage_transformer_secondary_circuits
                if item.get("transformer_id") == self._target_id
                and item.get("transformer_kind") == self._target_kind
            )
        except (RuntimeError, TypeError, ValueError, AttributeError) as exc:
            self._status.setText(f"Physical wiring inventory unavailable: {exc}")
            self._inventory = None
            self._schematic.set_circuit({}, None, self._target_kind or "PT")
            self._clear_inventory_selectors()
            self._records = {}
            self._editing_id = None
            self._delete_button.setEnabled(False)
            self._save_button.setEnabled(False)
            # Do not leave records from a previous target/inventory snapshot
            # selectable after the authoritative read has failed.
            self._selector.blockSignals(True)
            self._selector.clear()
            self._selector.addItem("Inventory unavailable", None)
            self._selector.blockSignals(False)
            self._save_button.setText("Create circuit")
            return
        self._save_button.setEnabled(True)
        self._records = {item["id"]: item for item in records}
        self._update_route_feedback()
        selected = self._selector.currentData()
        pending = self._pending_record_identity
        if selected and str(selected) in self._records:
            self._pending_record_identity = None
        elif pending is not None:
            scope = self._active_wiring_scope()
            pending_project, pending_generation, pending_kind, pending_target, pending_id, pending_phase = pending
            if (
                scope == (pending_project, pending_generation)
                and pending_kind == self._target_kind
                and pending_target == self._target_id
            ):
                restored = self._records.get(pending_id)
                if restored is not None and str(restored.get("phase") or "") == pending_phase:
                    selected = pending_id
                    self._pending_record_identity = None
            else:
                self._pending_record_identity = None
        self._selector.blockSignals(True)
        self._selector.clear()
        self._selector.addItem("New circuit", None)
        for record in records:
            self._selector.addItem(f"{record['id']} · {record.get('phase')} · {record.get('state')}", record["id"])
        index = self._selector.findData(selected)
        self._selector.setCurrentIndex(index if index >= 0 else 0)
        self._selector.blockSignals(False)
        if selected and str(selected) in self._records:
            self._load_selected(self._selector.currentIndex())
        else:
            self._load_selected(0)
        self._status.setText(
            f"{self._target_kind} {self._target_id}: {len(records)} physical secondary circuit(s). "
            "Create/update uses registered records; Core inventory validation rejects incomplete or unsafe topology."
        )
        for record in records:
            a_route = self._describe_route(record.get("a_carrier_ids", ()))
            b_route = self._describe_route(record.get("b_carrier_ids", ()))
            details = (
                f"{record.get('id')} · Phase {record.get('phase')} · {record.get('state')}\n"
                f"A route: {a_route}\nB route: {b_route}\n"
                f"Fused leg: {record.get('fused_leg')}\n"
                f"{self._describe_circuit_accessories(record)}"
            )
            label = QLabel(details, self._records_widget)
            label.setObjectName("VoltageTransformerSecondaryCircuitRecord")
            label.setWordWrap(True)
            self._records_layout.addWidget(label)


__all__ = ["VoltageTransformerSecondaryCircuitPanel"]
