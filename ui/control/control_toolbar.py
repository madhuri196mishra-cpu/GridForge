"""Professional Control engineering toolbar.
Author: Subhendu Mishra
"""
from __future__ import annotations
from typing import Any,Callable
from ui.core.qt import QDoubleSpinBox,QHBoxLayout,QLabel,QPushButton,QVBoxLayout,QWidget

class ControlToolbar(QWidget):
    """Contextual Control action groups using the existing Application boundary."""
    def __init__(self,*,application:Any,on_add_rung:Callable[[],None],on_remove_rung:Callable[[],None],on_remove_component:Callable[[],None],on_toggle_rung:Callable[[],None],on_move_rung_up:Callable[[],None],on_cancel_tool:Callable[[],None],on_execute_cycle:Callable[[float],None],parent:QWidget|None=None):
        super().__init__(parent); self.setObjectName("ControlToolbar"); self._application=application; self._editing_widgets=[]
        root=QHBoxLayout(self); root.setContentsMargins(4,2,4,2); root.setSpacing(8)
        groups=(("Rung",(("Add Rung",on_add_rung,"Create a new ladder rung."),("Remove Rung",on_remove_rung,"Remove the selected ladder rung."),("Remove Component",on_remove_component,"Remove the selected Ladder component."),("Move Up",on_move_rung_up,"Move the selected rung upward."),("Enable / Disable",on_toggle_rung,"Toggle the selected rung state."))),("Tool",(("Cancel",on_cancel_tool,"Cancel only transient Control tool state."),)))
        for title,actions in groups:
            group=QVBoxLayout(); label=QLabel(title,self); label.setObjectName("ControlToolbarGroup"); group.addWidget(label)
            for text,callback,tooltip in actions:
                button=QPushButton(text,self); button.setObjectName("ControlToolbarAction"); button.setToolTip(tooltip); button.clicked.connect(lambda _checked=False,callback=callback:callback()); group.addWidget(button); self._editing_widgets.append(button)
            root.addLayout(group)
        study=QVBoxLayout()
        study_label=QLabel("Study",self); study_label.setObjectName("ControlToolbarGroup")
        study.addWidget(study_label)
        time_label=QLabel("Simulation time",self); time_label.setObjectName("ControlSimulationTimeLabel")
        self._simulation_time=QDoubleSpinBox(self)
        self._simulation_time.setObjectName("ControlSimulationTime")
        self._simulation_time.setDecimals(6)
        self._simulation_time.setRange(-1.0e12,1.0e12)
        self._simulation_time.setSingleStep(1.0)
        self._simulation_time.setValue(0.0)
        self._simulation_time.setKeyboardTracking(False)
        self._simulation_time.setToolTip("Explicit simulation time for this single Control step; no wall-clock time is inferred.")
        study.addWidget(time_label)
        study.addWidget(self._simulation_time)
        step=QPushButton("Step",self)
        step.setObjectName("ControlToolbarAction")
        step.setToolTip("Evaluate and execute exactly one Control cycle at the supplied simulation time.")
        step.clicked.connect(lambda _checked=False:on_execute_cycle(float(self._simulation_time.value())))
        study.addWidget(step)
        self._editing_widgets.extend((self._simulation_time,step))
        root.addLayout(study)
        root.addStretch(1)
    @property
    def simulation_time(self)->float:
        return float(self._simulation_time.value())
    def set_editing_enabled(self,enabled:bool):
        for widget in self._editing_widgets: widget.setEnabled(bool(enabled))
__all__=["ControlToolbar"]
