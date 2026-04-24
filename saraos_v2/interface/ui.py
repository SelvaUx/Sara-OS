import asyncio
import json
import logging
import math
import sys
import time
from typing import Optional

from PyQt6.QtCore import (
    QPropertyAnimation, Qt, QTimer, pyqtSignal, 
    QThread, QPoint, QSize, QEasingCurve
)
from PyQt6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, 
    QPen, QRadialGradient, QFontDatabase, QPalette
)
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGraphicsOpacityEffect, 
    QHBoxLayout, QLabel, QMainWindow, QProgressBar,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget
)

from core import SaraConfig, SaraState, event_bus

logger = logging.getLogger("sara.ui")

class AnimatedCore(QWidget):
    """Central animated AI core visualization."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        
        self.state = SaraState.IDLE
        self.pulse_radius = 50
        self.inner_radius = 40
        self.rotation_angle = 0
        self.energy_level = 0.5
        self.glow_intensity = 1.0
        
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_animation)
        self._timer.start(16)  # ~60 FPS
        
        self._time = 0
    
    def set_state(self, state: SaraState):
        self.state = state
        self.update()
    
    def set_energy(self, level: float):
        """Set energy level (0.0 - 1.0) for voice visualization."""
        self.energy_level = max(0.0, min(1.0, level))
    
    def _update_animation(self):
        self._time += 0.016
        self.rotation_angle += 2
        
        if self.state == SaraState.LISTENING:
            self.pulse_radius = 50 + math.sin(self._time * 5) * 15 + self.energy_level * 30
            self.glow_intensity = 0.8 + math.sin(self._time * 8) * 0.2
        elif self.state == SaraState.PROCESSING:
            self.pulse_radius = 50 + math.sin(self._time * 10) * 10
            self.rotation_angle += 5
            self.glow_intensity = 1.0 + math.sin(self._time * 15) * 0.3
        elif self.state == SaraState.SPEAKING:
            self.pulse_radius = 50 + self.energy_level * 25
            self.glow_intensity = 0.7 + self.energy_level * 0.5
        elif self.state == SaraState.EXECUTING:
            self.pulse_radius = 55 + math.sin(self._time * 3) * 5
            self.glow_intensity = 1.2
        else:  # IDLE
            self.pulse_radius = 50 + math.sin(self._time * 1.5) * 5
            self.glow_intensity = 0.6
        
        self.update()
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        center_x = self.width() / 2
        center_y = self.height() / 2
        
        # Background gradient
        bg_gradient = QRadialGradient(center_x, center_y, max(self.width(), self.height()))
        bg_gradient.setColorAt(0, QColor(0, 20, 40))
        bg_gradient.setColorAt(1, QColor(0, 5, 15))
        painter.fillRect(self.rect(), bg_gradient)
        
        # State colors
        colors = {
            SaraState.IDLE: (0, 212, 255),
            SaraState.LISTENING: (0, 255, 128),
            SaraState.PROCESSING: (255, 200, 0),
            SaraState.SPEAKING: (0, 200, 255),
            SaraState.EXECUTING: (255, 100, 50),
            SaraState.ERROR: (255, 50, 50)
        }
        
        r, g, b = colors.get(self.state, (0, 212, 255))
        
        # Outer glow rings
        for i in range(3, 0, -1):
            alpha = int(40 * self.glow_intensity / i)
            radius = self.pulse_radius + i * 20
            
            gradient = QRadialGradient(center_x, center_y, radius)
            gradient.setColorAt(0, QColor(r, g, b, alpha))
            gradient.setColorAt(1, QColor(r, g, b, 0))
            
            painter.setBrush(gradient)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(
                int(center_x - radius),
                int(center_y - radius),
                int(radius * 2),
                int(radius * 2)
            )
        
        # Orbiting particles
        num_particles = 8
        for i in range(num_particles):
            angle = self.rotation_angle + (i * 360 / num_particles)
            rad = math.radians(angle)
            orbit_radius = self.pulse_radius + 30
            px = center_x + math.cos(rad) * orbit_radius
            py = center_y + math.sin(rad) * orbit_radius
            
            particle_size = 3 + math.sin(self._time * 3 + i) * 2
            alpha = int(150 + math.sin(self._time * 2 + i) * 100)
            
            painter.setBrush(QColor(r, g, b, alpha))
            painter.drawEllipse(
                int(px - particle_size / 2),
                int(py - particle_size / 2),
                int(particle_size),
                int(particle_size)
            )
        
        # Inner core
        core_gradient = QRadialGradient(center_x, center_y, self.inner_radius)
        core_gradient.setColorAt(0, QColor(r, g, b, 200))
        core_gradient.setColorAt(0.7, QColor(r, g, b, 100))
        core_gradient.setColorAt(1, QColor(r, g, b, 0))
        
        painter.setBrush(core_gradient)
        painter.drawEllipse(
            int(center_x - self.inner_radius),
            int(center_y - self.inner_radius),
            int(self.inner_radius * 2),
            int(self.inner_radius * 2)
        )
        
        # Central dot
        dot_size = 8 + self.energy_level * 6
        painter.setBrush(QColor(255, 255, 255, 220))
        painter.drawEllipse(
            int(center_x - dot_size / 2),
            int(center_y - dot_size / 2),
            int(dot_size),
            int(dot_size)
        )
        
        # Decorative rings
        pen = QPen(QColor(r, g, b, 100))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        
        for i in range(2):
            ring_radius = self.pulse_radius + 50 + i * 25
            painter.drawEllipse(
                int(center_x - ring_radius),
                int(center_y - ring_radius),
                int(ring_radius * 2),
                int(ring_radius * 2)
            )
        
        painter.end()

class HUDPanel(QFrame):
    """HUD-style information panel."""
    
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.title = title
        self.setFrameStyle(QFrame.Shape.StyledPanel | QFrame.Shadow.Raised)
        
        self.setStyleSheet("""
            HUDPanel {
                background-color: rgba(0, 20, 40, 180);
                border: 1px solid rgba(0, 212, 255, 100);
                border-radius: 8px;
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        
        self.title_label = QLabel(title.upper())
        self.title_label.setStyleSheet("""
            color: #00d4ff;
            font-size: 10px;
            font-weight: bold;
            letter-spacing: 2px;
        """)
        layout.addWidget(self.title_label)
        
        self.content = QLabel("--")
        self.content.setStyleSheet("""
            color: #ffffff;
            font-size: 14px;
            font-family: 'Consolas', monospace;
        """)
        layout.addWidget(self.content)
    
    def set_content(self, text: str):
        self.content.setText(text)

class VoiceOverlay(QWidget):
    """Voice interaction overlay showing user speech and Sara responses."""
    
    user_speech = pyqtSignal(str)
    sara_response = pyqtSignal(str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("""
            VoiceOverlay {
                background-color: rgba(0, 10, 20, 200);
                border-top: 2px solid rgba(0, 212, 255, 150);
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 15, 20, 15)
        layout.setSpacing(10)
        
        # User speech label
        self.user_label = QLabel("Say 'Hey Sara' to wake me...")
        self.user_label.setStyleSheet("""
            color: #00ff80;
            font-size: 16px;
            font-style: italic;
        """)
        self.user_label.setWordWrap(True)
        layout.addWidget(self.user_label)
        
        # Divider
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("color: rgba(0, 212, 255, 100);")
        layout.addWidget(divider)
        
        # Sara response label
        self.sara_label = QLabel("Hello sir, Sara OS is now online.")
        self.sara_label.setStyleSheet("""
            color: #00d4ff;
            font-size: 16px;
            font-weight: bold;
        """)
        self.sara_label.setWordWrap(True)
        layout.addWidget(self.sara_label)
        
        self.user_speech.connect(self._on_user_speech)
        self.sara_response.connect(self._on_sara_response)
    
    def _on_user_speech(self, text: str):
        self.user_label.setText(f'"{text}"')
    
    def _on_sara_response(self, text: str):
        self.sara_label.setText(text)
    
    def show_listening(self):
        self.user_label.setText("Listening...")
        self.user_label.setStyleSheet("""
            color: #00ff80;
            font-size: 16px;
            font-style: italic;
            animation: pulse 1s infinite;
        """)
    
    def clear(self):
        self.user_label.setText("Say 'Hey Sara' to wake me...")
        self.sara_label.setText("")

class SystemStatsPanel(QWidget):
    """Panel showing system statistics."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        layout = QHBoxLayout(self)
        layout.setSpacing(10)
        
        # CPU
        self.cpu_panel = HUDPanel("CPU")
        layout.addWidget(self.cpu_panel)
        
        # RAM
        self.ram_panel = HUDPanel("RAM")
        layout.addWidget(self.ram_panel)
        
        # Time
        self.time_panel = HUDPanel("TIME")
        layout.addWidget(self.time_panel)
        
        # Update timer
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_stats)
        self._timer.start(1000)
        
        self._update_stats()
    
    def _update_stats(self):
        import psutil
        
        try:
            cpu = psutil.cpu_percent(interval=None)
            self.cpu_panel.set_content(f"{cpu:.1f}%")
            
            mem = psutil.virtual_memory()
            self.ram_panel.set_content(f"{mem.percent:.1f}%")
            
            from datetime import datetime
            now = datetime.now()
            self.time_panel.set_content(now.strftime("%H:%M:%S"))
        except:
            pass

class SaraUI(QMainWindow):
    """Main SaraOS UI window."""
    
    state_changed = pyqtSignal(SaraState)
    energy_changed = pyqtSignal(float)
    
    def __init__(self, config: SaraConfig):
        super().__init__()
        self.config = config
        self.setWindowTitle("SaraOS")
        
        if config.fullscreen:
            self.showFullScreen()
        else:
            self.setGeometry(100, 100, 1200, 800)
        
        self.setStyleSheet("""
            QMainWindow {
                background-color: #000510;
            }
            QWidget {
                font-family: 'Segoe UI', 'Roboto', sans-serif;
            }
        """)
        
        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Top HUD
        self.stats_panel = SystemStatsPanel()
        layout.addWidget(self.stats_panel)
        
        # Main area with core
        main_layout = QHBoxLayout()
        layout.addLayout(main_layout, 1)
        
        # Left panel (can be used for task list)
        self.left_panel = self._create_side_panel()
        main_layout.addWidget(self.left_panel)
        
        # Central core
        self.core = AnimatedCore()
        main_layout.addWidget(self.core, 1)
        
        # Right panel (can be used for system info)
        self.right_panel = self._create_side_panel()
        main_layout.addWidget(self.right_panel)
        
        # Voice overlay at bottom
        self.voice_overlay = VoiceOverlay()
        layout.addWidget(self.voice_overlay)
        
        # Bottom status bar
        self.statusBar().setStyleSheet("""
            QStatusBar {
                background-color: rgba(0, 20, 40, 200);
                color: #00d4ff;
                border-top: 1px solid rgba(0, 212, 255, 100);
            }
        """)
        self.statusBar().showMessage("SaraOS v1.0 | Offline Mode | Voice Active")
        
        # Connect signals
        self.state_changed.connect(self._on_state_changed)
        self.energy_changed.connect(self._on_energy_changed)
        
        # Setup event bus connections
        self._setup_event_bus()
        
        # Close button for non-kiosk mode
        if not config.fullscreen:
            self._add_close_button()
    
    def _create_side_panel(self) -> QWidget:
        panel = QWidget()
        panel.setMaximumWidth(200)
        panel.setMinimumWidth(150)
        panel.setStyleSheet("""
            QWidget {
                background-color: rgba(0, 15, 30, 150);
                border-right: 1px solid rgba(0, 212, 255, 50);
            }
        """)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)
        return panel
    
    def _add_close_button(self):
        btn = QPushButton("Exit", self)
        btn.setGeometry(self.width() - 100, 10, 80, 30)
        btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 50, 50, 150);
                color: white;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: rgba(255, 50, 50, 200);
            }
        """)
        btn.clicked.connect(self.close)
    
    def _setup_event_bus(self):
        """Connect to event bus for async events."""
        import threading
        
        def on_stt_result(data):
            self.voice_overlay.user_speech.emit(str(data))
        
        def on_tts_spoke(data):
            self.voice_overlay.sara_response.emit(str(data))
        
        def on_state_change(data):
            if isinstance(data, SaraState):
                self.state_changed.emit(data)
        
        event_bus.subscribe("stt_result", on_stt_result)
        event_bus.subscribe("tts_spoke", on_tts_spoke)
        event_bus.subscribe("state_change", on_state_change)
    
    def _on_state_changed(self, state: SaraState):
        self.core.set_state(state)
        
        state_messages = {
            SaraState.IDLE: "SaraOS v1.0 | Offline Mode | Voice Active",
            SaraState.LISTENING: "Listening...",
            SaraState.PROCESSING: "Processing...",
            SaraState.SPEAKING: "Speaking...",
            SaraState.EXECUTING: "Executing command...",
            SaraState.ERROR: "Error occurred"
        }
        self.statusBar().showMessage(state_messages.get(state, ""))
    
    def _on_energy_changed(self, level: float):
        self.core.set_energy(level)
    
    def set_listening_energy(self, level: float):
        """Update energy visualization from audio input."""
        self.energy_changed.emit(level)
    
    def show_greeting(self):
        """Show initial greeting."""
        self.voice_overlay.sara_response.emit("Hello sir, Sara OS is now online.")
    
    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.isFullScreen():
                self.showNormal()
        super().keyPressEvent(event)

class UIThread(QThread):
    """Thread for running the UI."""
    
    def __init__(self, config: SaraConfig):
        super().__init__()
        self.config = config
        self.window: Optional[SaraUI] = None
        self._app: Optional[QApplication] = None
    
    def run(self):
        self._app = QApplication(sys.argv[:1])
        
        # Set application font
        font = QFont("Segoe UI", 10)
        self._app.setFont(font)
        
        self.window = SaraUI(self.config)
        self.window.show()
        
        self._app.exec()
    
    def set_state(self, state: SaraState):
        if self.window:
            self.window.state_changed.emit(state)
    
    def set_energy(self, level: float):
        if self.window:
            self.window.energy_changed.emit(level)
    
    def show_greeting(self):
        if self.window:
            self.window.show_greeting()
    
    def stop(self):
        if self._app:
            self._app.quit()
