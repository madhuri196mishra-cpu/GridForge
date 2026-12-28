# Control Component Capability Matrix

Date: 2026-12-18  
Canonical implementation: `core/control/component_capabilities.py`  
Canonical audit issue: [#1032](https://github.com/SubhenduMishra29/GridForge/issues/1032)

The headless `control_component_capability_matrix()` API emits the authoritative input/output port names and value types directly from each Core component's `input_definition()` and `output_definition()`, plus configuration field types, required fields, execution/persistence flags, palette availability, presentation key, Inspector editor and commissioning requirement. This avoids maintaining a second hand-written port schema.

| Creation capability | Persisted Core type | Core factory | Configuration contract | Palette | Canvas projection | Inspector |
|---|---|---|---|---|---|---|
| normally_open_contact | normally_open_contact | NormallyOpenContact | contact_type (normally_open) | Yes | NOContactItem | Signal/action mapping |
| normally_closed_contact | normally_closed_contact | NormallyClosedContact | contact_type (normally_closed) | Yes | NCContactItem | Signal/action mapping |
| coil | coil | LogicCoil | None | Yes | CoilItem | Signal/action mapping |
| set_coil | set_coil | LogicSetCoil | None | Yes | SetCoilItem | Signal/action mapping |
| reset_coil | reset_coil | LogicResetCoil | None | Yes | ResetCoilItem | Signal/action mapping |
| timer | timer | LogicTONTimer / LogicTOFTimer / LogicTPTimer | mode (TON/TOF/TP), preset | Generic type: no; TON/TOF/TP aliases: yes | TimerItem | Timer preset/mode |
| ton_timer | timer | LogicTONTimer | preset | Yes | TimerItem | Timer preset/mode |
| tof_timer | timer | LogicTOFTimer | preset | Yes | TimerItem | Timer preset/mode |
| tp_timer | timer | LogicTPTimer | preset | Yes | TimerItem | Timer preset/mode |
| latch | latch | LogicLatch | mode (SR/RS) | Yes | LatchItem | Signal/action mapping |
| sr_latch | latch | LogicSRLatch | Fixed SR mode | Yes | LatchItem | Signal/action mapping |
| rs_latch | latch | LogicRSLatch | Fixed RS mode | Yes | LatchItem | Signal/action mapping |
| and_gate | and_gate | ANDGate | None | Yes | ANDGateItem | Signal/action mapping |
| or_gate | or_gate | ORGate | None | Yes | ORGateItem | Signal/action mapping |
| not_gate | not_gate | NOTGate | None | Yes | NOTGateItem | Signal/action mapping |
| xor_gate | xor_gate | XORGate | None | Yes | XORGateItem | Signal/action mapping |
| interlock | interlock | LogicInterlock | condition_count (default 1) | Yes | InterlockItem | Signal/action mapping |
| undervoltage_comparator | undervoltage_comparator | UndervoltageComparator | pickup and pickup_unit (V/kV/mV/pu) | Yes; commissioning required | UndervoltageComparatorItem | Dedicated pickup/unit editor |

## Enforcement path

- **Core persistence:** `ControlConfiguration.to_dict()` obtains configuration through the canonical capability; `from_dict()` reconstructs through the same factory and rejects unknown types or unsupported configuration fields. Validation rejects components without executable and persistable capabilities.
- **Application:** `ControlApplicationService` derives supported types and component construction from the registry. `Application.supports_control_component()` consults the same capability flags.
- **Palette:** component tools are generated from registry metadata and filtered by the Application capability check. Workflow actions (connect/disconnect, action binding, interlock, move/remove) remain separate non-component tools.
- **Canvas:** component read models must resolve to an executable/persistable capability and a dedicated presentation key. Missing capability or renderer is an explicit error; generic operational fallback is refused.
- **Inspector:** configuration affordances are selected through the capability's `inspector_editor` metadata.
- **Architecture:** the registry is headless Core metadata. It imports no Qt/UI modules and persists no graphical objects.

## Safety and commissioning notes

The undervoltage comparator is executable only after a positive pickup and explicit engineering unit are configured. Its MeasurementChannel input mapping continues to require VOLTAGE signal semantics, explicit phase/basis and exact unit agreement; implicit conversion is not introduced. Its Boolean TRIP output remains available for canonical Control action binding.

## Verification boundary

The implementation was source-inspected and fetched back from the feature branch. Per current engineering direction, no tests, imports, compile, CI/workflows, startup, runtime, GUI or numerical checks were run. Create/configure/connect/evaluate/save/reload acceptance remains pending the later test and interactive-acceptance phase.
