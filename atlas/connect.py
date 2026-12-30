"""Strata setup. Model discovery sends no library content."""

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
)

from .credentials import load_key, save_key
from .transport import REVIEW_TIMEOUT, address, request, tunnel
from .widgets import Stepper


def configure(parent, worker):
    old = parent.cfg
    dlg = QDialog(parent)
    dlg.setWindowTitle("Advanced · Remote model server")
    dlg.setMinimumWidth(555)
    form = QFormLayout(dlg)
    mode = QComboBox()
    mode.addItems(
        ["Managed SSH", "Direct Tailscale", "Disconnect and use standard Preferences"]
    )
    mode.setCurrentIndex(int(old.get("route") == "tailscale"))
    form.addRow("Connection", mode)
    host = QLineEdit(old.get("station", ""))
    host.setPlaceholderText("100.x.x.x")
    form.addRow("LLM Host IP", host)
    user = QLineEdit(old.get("ssh_user", ""))
    form.addRow("SSH username", user)

    def port(name, title, default):
        w = Stepper(title)
        w.setRange(1, 65535)
        w.setValue(old.get(name, default))
        form.addRow(title, w)
        return w

    ssh = port("ssh_port", "SSH port", 22)
    api = port("strata_port", "API port", 8080)
    timeout = Stepper("Review timeout in minutes")
    timeout.setRange(1, 60)
    timeout.setValue(old.get("review_timeout", REVIEW_TIMEOUT) // 60)
    timeout.setToolTip(
        "Maximum wait for data during each model request. Testing the connection uses a shorter timeout."
    )
    form.addRow("Review timeout (min)", timeout)
    bind = QCheckBox("Forward to the host IP instead of 127.0.0.1")
    bind.setChecked(old.get("station_bind", False))
    bind.setToolTip(
        "Off forwards to the remote machine’s loopback interface. Enable only if the API listens on its host IP exclusively. This has no effect on SSH authentication."
    )
    form.addRow(bind)
    forwarding = QLabel(
        "Leave off for remote localhost. Enable only if the API listens exclusively on the host IP, such as its Tailscale address. This does not affect SSH login."
    )
    forwarding.setWordWrap(True)
    form.addRow(forwarding)
    note = QLabel()
    note.setWordWrap(True)
    form.addRow(note)
    token = QLineEdit()
    token.setEchoMode(QLineEdit.Password)
    if old.get("route"):
        token.setText(parent.token)
    form.addRow("API key", token)
    remember = QCheckBox("Save key locally for this connection (unencrypted)")
    remember.setChecked(bool(old.get("route") and load_key(parent.home, old)))
    remember.setToolTip("Uncheck and save to delete the saved copy.")
    form.addRow(remember)
    test = QPushButton("Test and list models")
    form.addRow(test)
    model = QComboBox()
    model.setEditable(True)
    model.setCurrentText(old.get("model", "") if old.get("route") else "")
    form.addRow("Model ID", model)
    result = QLabel("")
    result.setWordWrap(True)
    form.addRow(result)
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    form.addRow(buttons)
    current = [None]
    verified = [None]

    def changed(*args):
        try:
            saved = load_key(parent.home, config()) if mode.currentIndex() != 2 else ""
        except ValueError:
            saved = ""
        token.setText(saved)
        remember.setChecked(bool(saved))
        verified[0] = None
        result.clear()

    def show(*args):
        i = mode.currentIndex()
        for w in (user, ssh, bind, forwarding):
            form.setRowVisible(w, i == 0)
        for w in (host, api, timeout, token, remember, test, model):
            w.setEnabled(i != 2)
        note.setText(
            [
                "SSH requires a remote account and a working key or agent.",
                "Use only a trusted Tailscale peer. HTTP relies on Tailscale encryption. PaperAtlas cannot verify tailnet membership.",
                "Stops the tunnel and clears the session key. Set your standard API in Preferences.",
            ][i]
        )

    show()
    mode.currentIndexChanged.connect(show)
    for sig in (
        mode.currentIndexChanged,
        host.textChanged,
        user.textChanged,
        ssh.valueChanged,
        api.valueChanged,
        bind.toggled,
    ):
        sig.connect(changed)
    token.textChanged.connect(lambda: verified.__setitem__(0, None))

    def config():
        cfg = dict(
            route=["ssh", "tailscale"][mode.currentIndex()],
            station=host.text().strip(),
            ssh_user=user.text().strip(),
            ssh_port=ssh.value(),
            strata_port=api.value(),
            station_bind=bind.isChecked(),
            review_timeout=timeout.value() * 60,
        )
        cfg["endpoint"] = address(cfg)
        return cfg

    if not old.get("route"):
        changed()

    def probe():
        try:
            cfg = config()
        except ValueError as e:
            result.setText(str(e))
            return
        key = token.text().strip()

        def get(progress):
            ids = [
                x["id"]
                for x in request(cfg, key)["data"]
                if isinstance(x.get("id"), str)
            ]
            if not ids:
                raise ValueError(
                    "No models returned. Load a model on the server first."
                )
            return ids

        job = worker(get)
        current[0] = job

        def done():
            current[0] = None
            dlg.setEnabled(True)
            show()
            if job.error:
                result.setText(job.error)
            else:
                previous = model.currentText()
                model.clear()
                model.addItems(job.result)
                if previous in job.result:
                    model.setCurrentText(previous)
                verified[0] = cfg["endpoint"]
                result.setText(
                    f"Connected · {len(job.result)} model(s). Select a model and save."
                )
            job.deleteLater()

        job.finished.connect(done)
        dlg.setEnabled(False)
        result.setText("Connecting…")
        job.start()

    def save():
        if mode.currentIndex() != 2 and not verified[0]:
            result.setText("Test this connection before saving.")
            return
        if mode.currentIndex() != 2:
            try:
                save_key(
                    parent.home, config(), token.text() if remember.isChecked() else ""
                )
            except OSError as exc:
                QMessageBox.warning(dlg, "Cannot update saved key", str(exc))
                return
        dlg.accept()

    test.clicked.connect(probe)
    buttons.accepted.connect(save)
    buttons.rejected.connect(dlg.reject)
    dlg.reject = lambda: None if current[0] else QDialog.reject(dlg)
    ok = dlg.exec()
    if current[0]:
        current[0].wait()
    if not ok:
        if tunnel.destination != old.get("endpoint"):
            tunnel.stop()
        return
    if mode.currentIndex() == 2:
        tunnel.stop()
        parent.token = ""
        return dict(
            route="", endpoint="http://127.0.0.1:11434/v1", model="", auto=False
        )
    cfg = config()
    if cfg["route"] != "ssh":
        tunnel.stop()
    parent.token = token.text().strip()
    return dict(cfg, model=model.currentText().strip(), auto=False)
