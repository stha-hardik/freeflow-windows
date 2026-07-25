"""SettingsWindow — QDialog replicating the original freeflow settings UI."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QEvent, QObject
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from freeflow.app import FreeFlowApp
    from freeflow.settings import Settings

_ACCENT = "#007AFF"
_ASSETS_DIR = Path(__file__).parent / "assets"

# Known Groq model IDs, for the editable model dropdowns in Settings > Models.
# These are suggestions, not a hard whitelist — the fields stay editable so any
# model id (including on other OpenAI-compatible providers) can be typed in.
_TRANSCRIPTION_MODELS = [
    "whisper-large-v3",
    "whisper-large-v3-turbo",
]
_LLM_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "openai/gpt-oss-safeguard-20b",
    "qwen/qwen3.6-27b",
    "groq/compound",
    "groq/compound-mini",
    "allam-2-7b",
]

# Aurora brand palette (lavender → periwinkle → sky)
_AURORA_BTN      = "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #8B6EB8,stop:0.55 #7487C8,stop:1 #5E8DB5)"
_AURORA_BTN_HOVER= "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #7a5faa,stop:0.55 #6578b8,stop:1 #4d7ea6)"
_AURORA_SEL      = "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(194,164,224,0.26),stop:1 rgba(168,178,239,0.22))"
# Solid periwinkle for checkbox — qlineargradient is unsupported on ::indicator in Qt's renderer
_AURORA_CHK_BG   = "#7487C8"
_CHECK_IMG       = str(_ASSETS_DIR / "checkmark.png").replace("\\", "/")

_QSS = f"""
QDialog {{ background: #1e1e1e; color: #f0f0f0; font-family: 'Segoe UI'; font-size: 13px; }}
QListWidget {{ background: #252525; border: none; color: #e0e0e0; font-size: 13px; outline: 0; }}
QListWidget::item {{ padding: 8px 12px; border-radius: 6px; }}
QListWidget::item:selected {{
    background: {_AURORA_SEL};
    color: #ffffff;
    border-left: 2px solid rgba(168,178,239,0.70);
}}
QListWidget::item:hover:!selected {{ background: rgba(255,255,255,0.07); }}
QStackedWidget {{ background: #1e1e1e; }}
QScrollArea {{ border: none; background: #1e1e1e; }}
QScrollArea > QWidget > QWidget {{ background: #1e1e1e; }}
QLineEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: #2d2d2d; border: 1px solid #3a3a3a; border-radius: 6px;
    color: #f0f0f0; padding: 4px 8px; font-size: 13px; selection-background-color: #007AFF; }}
QLineEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: rgba(168,178,239,0.75);
    background: #2d2d2d;
}}
QCheckBox {{ color: #e0e0e0; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid #555; border-radius: 4px; background: #2d2d2d; }}
QCheckBox::indicator:checked {{ background: {_AURORA_CHK_BG}; border-color: transparent; image: url("{_CHECK_IMG}"); }}
QPushButton {{ background: #333; border: 1px solid #444; border-radius: 6px;
    color: #e0e0e0; padding: 5px 14px; font-size: 13px; }}
QPushButton:hover {{ background: #3a3a3a; }}
QPushButton:pressed {{ background: #007AFF; color: white; border-color: #007AFF; }}
QPushButton#primary {{ background: {_AURORA_BTN}; color: white; border-color: transparent; }}
QPushButton#primary:hover {{ background: {_AURORA_BTN_HOVER}; border-color: transparent; }}
QLabel {{ color: #e0e0e0; }}
QLabel#caption {{ color: #888; font-size: 11px; }}
QGroupBox {{ color: rgba(180,170,210,0.90); font-weight: bold; border: 1px solid #333;
    border-radius: 8px; margin-top: 8px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; }}
QSlider::groove:horizontal {{ background: #333; height: 4px; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: #007AFF; width: 14px; height: 14px;
    border-radius: 7px; margin: -5px 0; }}
QDialogButtonBox QPushButton {{ min-width: 80px; }}
"""

_OUTPUT_LANGUAGES = [
    ("Same as spoken", ""),
    ("English", "English"),
    ("Chinese (Simplified)", "Chinese (Simplified)"),
    ("Chinese (Traditional)", "Chinese (Traditional)"),
    ("Spanish", "Spanish"),
    ("French", "French"),
    ("Japanese", "Japanese"),
    ("Korean", "Korean"),
    ("German", "German"),
    ("Portuguese", "Portuguese"),
]


class _WheelGuard(QObject):
    """Event filter: ignore wheel events on a widget unless it already has keyboard focus.

    Prevents accidental value changes when the user scrolls the settings page
    and the pointer happens to pass over a combo box or spinbox.
    """

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return super().eventFilter(obj, event)


class SettingsWindow(QDialog):
    """Settings dialog with sidebar navigation (General / Models / Prompts / Macros)."""

    def __init__(self, app: "FreeFlowApp") -> None:
        super().__init__(None, Qt.WindowType.Window)
        self._app = app
        self.setWindowTitle("FreeFlow Settings")
        self.setMinimumSize(820, 540)
        self.resize(880, 600)
        self.setStyleSheet(_QSS)
        self._wheel_guard = _WheelGuard(self)

        self._init_ui()
        self._load_from_settings()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _init_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sidebar
        self._sidebar = QListWidget()
        self._sidebar.setFixedWidth(170)
        for tab_name in ("General", "Models", "Prompts"):
            item = QListWidgetItem(tab_name)
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter)
            self._sidebar.addItem(item)
        self._sidebar.setCurrentRow(0)
        self._sidebar.currentRowChanged.connect(self._on_tab_changed)
        root.addWidget(self._sidebar)

        # Vertical divider
        div = QWidget()
        div.setFixedWidth(1)
        div.setStyleSheet("background:#333;")
        root.addWidget(div)

        # Page stack
        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_general_page())
        self._stack.addWidget(self._build_models_page())
        self._stack.addWidget(self._build_prompts_page())
        root.addWidget(self._stack, 1)

    def _scrollable(self, inner: QWidget) -> QWidget:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(inner)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return area

    # ------------------------------------------------------------------
    # General page
    # ------------------------------------------------------------------

    def _build_general_page(self) -> QWidget:
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        # API Key
        api_grp = QGroupBox("API Key")
        api_lay = QFormLayout(api_grp)
        api_lay.setSpacing(10)
        self._api_key_edit = QLineEdit()
        self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_edit.setPlaceholderText("Enter your Groq API key")
        api_lay.addRow("Groq API Key", self._api_key_edit)
        get_key_btn = QPushButton("Get free key at groq.com")
        get_key_btn.clicked.connect(lambda: self._open_url("https://console.groq.com/keys"))
        api_lay.addRow("", get_key_btn)
        layout.addWidget(api_grp)

        # Shortcuts
        sc_grp = QGroupBox("Dictation Shortcuts")
        sc_lay = QFormLayout(sc_grp)
        sc_lay.setSpacing(10)
        self._hold_shortcut_edit = QLineEdit()
        self._hold_shortcut_edit.setPlaceholderText("e.g. right ctrl  or  right ctrl + shift")
        sc_lay.addRow("Hold-to-talk", self._hold_shortcut_edit)
        self._toggle_shortcut_edit = QLineEdit()
        self._toggle_shortcut_edit.setPlaceholderText("e.g. f9  or  ctrl + f9  (empty = disabled)")
        sc_lay.addRow("Toggle-to-talk", self._toggle_shortcut_edit)
        self._copy_again_shortcut_edit = QLineEdit()
        self._copy_again_shortcut_edit.setPlaceholderText("empty = disabled")
        sc_lay.addRow("Paste Again", self._copy_again_shortcut_edit)
        self._ai_shortcut_edit = QLineEdit()
        self._ai_shortcut_edit.setPlaceholderText("e.g. right alt  or  right ctrl + alt  (empty = disabled)")
        sc_lay.addRow("AI Mode", self._ai_shortcut_edit)
        delay_lay = QHBoxLayout()
        self._start_delay_spin = QSpinBox()
        self._start_delay_spin.setRange(0, 500)
        self._start_delay_spin.setSuffix(" ms")
        self._start_delay_spin.installEventFilter(self._wheel_guard)
        delay_lay.addWidget(self._start_delay_spin)
        delay_lay.addStretch()
        sc_lay.addRow("Start Delay", delay_lay)
        layout.addWidget(sc_grp)

        # Output language
        lang_grp = QGroupBox("Output Language")
        lang_lay = QFormLayout(lang_grp)
        self._output_lang_combo = QComboBox()
        self._output_lang_combo.installEventFilter(self._wheel_guard)
        for label, code in _OUTPUT_LANGUAGES:
            self._output_lang_combo.addItem(label, code)
        lang_lay.addRow("Language", self._output_lang_combo)
        caption = QLabel("When set, FreeFlow translates your speech into the selected language.")
        caption.setObjectName("caption")
        caption.setWordWrap(True)
        lang_lay.addRow("", caption)
        layout.addWidget(lang_grp)

        # Edit Mode
        edit_grp = QGroupBox("Edit Mode")
        edit_lay = QVBoxLayout(edit_grp)
        self._edit_mode_chk = QCheckBox("Enable Edit Mode")
        edit_lay.addWidget(self._edit_mode_chk)
        edit_caption = QLabel("Transform highlighted text with a spoken instruction instead of dictating over it.")
        edit_caption.setObjectName("caption")
        edit_caption.setWordWrap(True)
        edit_lay.addWidget(edit_caption)
        style_lay = QHBoxLayout()
        style_lay.addWidget(QLabel("Style:"))
        self._edit_style_combo = QComboBox()
        self._edit_style_combo.installEventFilter(self._wheel_guard)
        self._edit_style_combo.addItem("Automatic", "automatic")
        self._edit_style_combo.addItem("Manual", "manual")
        style_lay.addWidget(self._edit_style_combo)
        style_lay.addStretch()
        edit_lay.addLayout(style_lay)
        layout.addWidget(edit_grp)

        # Clipboard
        clip_grp = QGroupBox("Clipboard")
        clip_lay = QVBoxLayout(clip_grp)
        self._preserve_clipboard_chk = QCheckBox("Preserve clipboard after paste")
        clip_lay.addWidget(self._preserve_clipboard_chk)
        self._press_enter_chk = QCheckBox('Say "press enter" to submit after paste')
        clip_lay.addWidget(self._press_enter_chk)
        layout.addWidget(clip_grp)

        # Microphone
        mic_grp = QGroupBox("Microphone")
        mic_lay = QFormLayout(mic_grp)
        self._mic_combo = QComboBox()
        self._mic_combo.installEventFilter(self._wheel_guard)
        self._mic_combo.addItem("System Default", "default")
        from freeflow.audio_service import AudioService
        for dev in AudioService.available_devices():
            self._mic_combo.addItem(dev["name"], dev["name"])
        mic_lay.addRow("Input Device", self._mic_combo)
        layout.addWidget(mic_grp)

        # Vocabulary
        vocab_grp = QGroupBox("Custom Vocabulary")
        vocab_lay = QVBoxLayout(vocab_grp)
        vocab_caption = QLabel("Words and phrases to preserve during post-processing. Separate with commas or new lines.")
        vocab_caption.setObjectName("caption")
        vocab_caption.setWordWrap(True)
        vocab_lay.addWidget(vocab_caption)
        self._vocab_edit = QTextEdit()
        self._vocab_edit.setFixedHeight(80)
        self._vocab_edit.setPlaceholderText("PyQt6, FreeFlow, SendInput…")
        vocab_lay.addWidget(self._vocab_edit)
        layout.addWidget(vocab_grp)

        # Launch at login
        startup_grp = QGroupBox("Startup")
        startup_lay = QVBoxLayout(startup_grp)
        self._launch_at_login_chk = QCheckBox("Launch FreeFlow at login")
        startup_lay.addWidget(self._launch_at_login_chk)
        layout.addWidget(startup_grp)

        layout.addStretch()

        # Save / Cancel
        layout.addWidget(self._build_button_box())
        return self._scrollable(inner)

    # ------------------------------------------------------------------
    # Models page
    # ------------------------------------------------------------------

    @staticmethod
    def _set_combo_value(combo: QComboBox, value: str) -> None:
        """Select value in a pick-only combo, inserting it first if unknown."""
        if value and combo.findText(value) < 0:
            combo.insertItem(0, value)
        combo.setCurrentText(value)

    def _make_model_combo(self, models: list[str]) -> QComboBox:
        """Pick-only dropdown of known model ids."""
        combo = QComboBox()
        combo.setEditable(False)
        combo.addItems(models)
        combo.installEventFilter(self._wheel_guard)
        return combo

    def _build_models_page(self) -> QWidget:
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        grp = QGroupBox("API Provider")
        form = QFormLayout(grp)
        form.setSpacing(10)
        self._base_url_edit = QLineEdit()
        self._base_url_edit.setPlaceholderText("https://api.groq.com/openai/v1")
        form.addRow("API Base URL", self._base_url_edit)
        self._transcription_url_edit = QLineEdit()
        self._transcription_url_edit.setPlaceholderText("Uses API Base URL when empty")
        form.addRow("Transcription API URL", self._transcription_url_edit)
        self._transcription_key_edit = QLineEdit()
        self._transcription_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._transcription_key_edit.setPlaceholderText("Uses API Key when empty")
        form.addRow("Transcription API Key", self._transcription_key_edit)
        layout.addWidget(grp)

        model_grp = QGroupBox("Models")
        model_form = QFormLayout(model_grp)
        model_form.setSpacing(10)
        self._transcription_model_edit = self._make_model_combo(_TRANSCRIPTION_MODELS)
        model_form.addRow("Transcription Model", self._transcription_model_edit)
        self._pp_model_edit = self._make_model_combo(_LLM_MODELS)
        model_form.addRow("Post-Processing Model", self._pp_model_edit)
        self._pp_fallback_model_edit = self._make_model_combo(_LLM_MODELS)
        model_form.addRow("Post-Processing Fallback", self._pp_fallback_model_edit)
        self._context_model_edit = self._make_model_combo(_LLM_MODELS)
        model_form.addRow("Context Model", self._context_model_edit)
        layout.addWidget(model_grp)

        timeout_grp = QGroupBox("Timeouts")
        timeout_form = QFormLayout(timeout_grp)
        timeout_form.setSpacing(10)
        self._transcription_timeout_spin = QDoubleSpinBox()
        self._transcription_timeout_spin.setRange(0.1, 9999.0)
        self._transcription_timeout_spin.setSuffix(" s")
        self._transcription_timeout_spin.installEventFilter(self._wheel_guard)
        timeout_form.addRow("Transcription", self._transcription_timeout_spin)
        self._pp_timeout_spin = QDoubleSpinBox()
        self._pp_timeout_spin.setRange(0.1, 9999.0)
        self._pp_timeout_spin.setSuffix(" s")
        self._pp_timeout_spin.installEventFilter(self._wheel_guard)
        timeout_form.addRow("Post-Processing", self._pp_timeout_spin)
        self._context_timeout_spin = QDoubleSpinBox()
        self._context_timeout_spin.setRange(0.1, 9999.0)
        self._context_timeout_spin.setSuffix(" s")
        self._context_timeout_spin.installEventFilter(self._wheel_guard)
        timeout_form.addRow("Context", self._context_timeout_spin)
        layout.addWidget(timeout_grp)

        ctx_grp = QGroupBox("Context")
        ctx_lay = QVBoxLayout(ctx_grp)
        self._context_enabled_chk = QCheckBox("Enable context-aware cleanup")
        ctx_lay.addWidget(self._context_enabled_chk)
        layout.addWidget(ctx_grp)

        layout.addStretch()
        layout.addWidget(self._build_button_box())
        return self._scrollable(inner)

    # ------------------------------------------------------------------
    # Prompts page
    # ------------------------------------------------------------------

    def _build_prompts_page(self) -> QWidget:
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        sys_grp = QGroupBox("System Prompt")
        sys_lay = QVBoxLayout(sys_grp)
        sys_cap = QLabel("Controls how raw transcriptions are cleaned up. Leave blank to use the default.")
        sys_cap.setObjectName("caption")
        sys_cap.setWordWrap(True)
        sys_lay.addWidget(sys_cap)
        self._system_prompt_edit = QTextEdit()
        self._system_prompt_edit.setMinimumHeight(140)
        sys_lay.addWidget(self._system_prompt_edit)
        reset_sys_btn = QPushButton("Reset to Default")
        reset_sys_btn.clicked.connect(self._reset_system_prompt)
        sys_lay.addWidget(reset_sys_btn)
        layout.addWidget(sys_grp)

        ctx_grp = QGroupBox("Context Prompt")
        ctx_lay = QVBoxLayout(ctx_grp)
        ctx_cap = QLabel("Controls how FreeFlow infers your current activity from app metadata.")
        ctx_cap.setObjectName("caption")
        ctx_cap.setWordWrap(True)
        ctx_lay.addWidget(ctx_cap)
        self._context_prompt_edit = QTextEdit()
        self._context_prompt_edit.setMinimumHeight(100)
        ctx_lay.addWidget(self._context_prompt_edit)
        reset_ctx_btn = QPushButton("Reset to Default")
        reset_ctx_btn.clicked.connect(self._reset_context_prompt)
        ctx_lay.addWidget(reset_ctx_btn)
        layout.addWidget(ctx_grp)

        layout.addStretch()
        layout.addWidget(self._build_button_box())
        return self._scrollable(inner)

    def _build_button_box(self) -> QDialogButtonBox:
        box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        save_btn = box.button(QDialogButtonBox.StandardButton.Save)
        save_btn.setObjectName("primary")
        box.accepted.connect(self._on_save)
        box.rejected.connect(self.hide)
        return box

    # ------------------------------------------------------------------
    # Load / Save
    # ------------------------------------------------------------------

    def _load_from_settings(self) -> None:
        s = self._app.settings

        self._api_key_edit.setText(s.api_key)
        self._hold_shortcut_edit.setText(s.hold_shortcut)
        self._toggle_shortcut_edit.setText(s.toggle_shortcut)
        self._copy_again_shortcut_edit.setText(s.copy_again_shortcut)
        self._ai_shortcut_edit.setText(s.ai_shortcut)
        self._start_delay_spin.setValue(s.shortcut_start_delay_ms)

        idx = self._output_lang_combo.findData(s.output_language)
        self._output_lang_combo.setCurrentIndex(max(0, idx))

        self._edit_mode_chk.setChecked(s.command_mode_enabled)
        idx2 = self._edit_style_combo.findData(s.command_mode_style)
        self._edit_style_combo.setCurrentIndex(max(0, idx2))

        self._preserve_clipboard_chk.setChecked(s.preserve_clipboard)
        self._press_enter_chk.setChecked(s.press_enter_voice_command)

        mic_idx = self._mic_combo.findData(s.selected_microphone)
        self._mic_combo.setCurrentIndex(max(0, mic_idx))

        self._vocab_edit.setPlainText(s.custom_vocabulary)
        self._launch_at_login_chk.setChecked(s.launch_at_login)

        self._base_url_edit.setText(s.api_base_url)
        self._transcription_url_edit.setText(s.transcription_api_url)
        self._transcription_key_edit.setText(s.transcription_api_key)
        self._set_combo_value(self._transcription_model_edit, s.transcription_model)
        self._set_combo_value(self._pp_model_edit, s.post_processing_model)
        self._set_combo_value(self._pp_fallback_model_edit, s.post_processing_fallback_model)
        self._set_combo_value(self._context_model_edit, s.context_model)
        self._transcription_timeout_spin.setValue(s.transcription_timeout)
        self._pp_timeout_spin.setValue(s.post_processing_timeout)
        self._context_timeout_spin.setValue(s.context_timeout)
        self._context_enabled_chk.setChecked(s.context_enabled)

        from freeflow.groq_client import DEFAULT_SYSTEM_PROMPT
        self._system_prompt_edit.setPlainText(
            s.custom_system_prompt or DEFAULT_SYSTEM_PROMPT
        )
        self._context_prompt_edit.setPlainText(s.custom_context_prompt)

    def _validate_shortcuts(self) -> bool:
        """Validate shortcut fields. Returns False and shows an error if invalid."""
        from freeflow.hotkey_service import HotkeyService

        fields = [
            ("Hold-to-talk", self._hold_shortcut_edit),
            ("Toggle-to-talk", self._toggle_shortcut_edit),
            ("Paste Again", self._copy_again_shortcut_edit),
            ("AI Mode", self._ai_shortcut_edit),
        ]
        for label, widget in fields:
            raw = widget.text().strip()
            if not raw:
                continue   # empty = disabled, always valid
            if not HotkeyService.is_valid_key(raw):
                QMessageBox.warning(
                    self,
                    "Invalid Shortcut",
                    f"<b>{label}</b>: <b>\"{raw}\"</b> contains an unrecognised key name.<br><br>"
                    "Use key names separated by <code>+</code> for combinations. Examples:<br>"
                    "&nbsp;&nbsp;• <code>right ctrl</code><br>"
                    "&nbsp;&nbsp;• <code>right ctrl + shift</code><br>"
                    "&nbsp;&nbsp;• <code>f9</code><br>"
                    "&nbsp;&nbsp;• <code>caps lock</code><br>"
                    "&nbsp;&nbsp;• <code>right alt + f9</code>",
                )
                self._sidebar.setCurrentRow(0)    # jump back to General tab
                widget.setFocus()
                return False
        return True

    def _on_save(self) -> None:
        if not self._validate_shortcuts():
            return   # error already shown — do not save

        s = self._app.settings

        s.api_key = self._api_key_edit.text().strip()
        s.hold_shortcut = self._hold_shortcut_edit.text().strip()
        s.toggle_shortcut = self._toggle_shortcut_edit.text().strip()
        s.copy_again_shortcut = self._copy_again_shortcut_edit.text().strip()
        s.ai_shortcut = self._ai_shortcut_edit.text().strip()
        s.shortcut_start_delay_ms = self._start_delay_spin.value()
        s.output_language = self._output_lang_combo.currentData() or ""

        s.command_mode_enabled = self._edit_mode_chk.isChecked()
        s.command_mode_style = self._edit_style_combo.currentData() or "automatic"

        s.preserve_clipboard = self._preserve_clipboard_chk.isChecked()
        s.press_enter_voice_command = self._press_enter_chk.isChecked()
        s.selected_microphone = self._mic_combo.currentData() or "default"
        s.custom_vocabulary = self._vocab_edit.toPlainText().strip()
        s.launch_at_login = self._launch_at_login_chk.isChecked()

        s.api_base_url = self._base_url_edit.text().strip() or "https://api.groq.com/openai/v1"
        s.transcription_api_url = self._transcription_url_edit.text().strip()
        s.transcription_api_key = self._transcription_key_edit.text().strip()
        s.transcription_model = self._transcription_model_edit.currentText().strip()
        s.post_processing_model = self._pp_model_edit.currentText().strip()
        s.post_processing_fallback_model = self._pp_fallback_model_edit.currentText().strip()
        s.context_model = self._context_model_edit.currentText().strip()
        s.transcription_timeout = self._transcription_timeout_spin.value()
        s.post_processing_timeout = self._pp_timeout_spin.value()
        s.context_timeout = self._context_timeout_spin.value()
        s.context_enabled = self._context_enabled_chk.isChecked()

        from freeflow.groq_client import DEFAULT_SYSTEM_PROMPT
        typed_prompt = self._system_prompt_edit.toPlainText().strip()
        s.custom_system_prompt = "" if typed_prompt == DEFAULT_SYSTEM_PROMPT.strip() else typed_prompt
        s.custom_context_prompt = self._context_prompt_edit.toPlainText().strip()

        s.save()
        self._app.on_settings_saved()
        self.hide()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _on_tab_changed(self, row: int) -> None:
        self._stack.setCurrentIndex(row)

    def _reset_system_prompt(self) -> None:
        from freeflow.groq_client import DEFAULT_SYSTEM_PROMPT
        self._system_prompt_edit.setPlainText(DEFAULT_SYSTEM_PROMPT)

    def _reset_context_prompt(self) -> None:
        self._context_prompt_edit.setPlainText("")

    def _open_url(self, url: str) -> None:
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl(url))
