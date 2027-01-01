"""The bundled Windows and Android invoice must match the isolated compiler output."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

import calculator
import invoice


class OfflineInvoice(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("wasmtime"), "Install requirements-calculator.txt")
    def test_compiled_assets(self):
        assets = Path(__file__).parent / "app/src/main/assets"
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "invoice.zip"
            calculator.build(invoice.propose("فواتير باسم متجر الورد")[1], target)
            with zipfile.ZipFile(target) as project:
                for name in ("index.html", "calculator.wat", "tests.csv"):
                    template = (assets / name).read_text(encoding="utf-8")
                    self.assertEqual(template.replace("اسم المنشأة", "متجر الورد"),
                                     project.read(name).decode("utf-8"))
                self.assertNotIn("https://", project.read("index.html").decode())
